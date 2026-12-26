"""Semester close: adds the fortnight-7 (end-semester) records. Nothing else is changed.
   python scripts/close_semester.py --data-dir <folder with the original CSVs> [--dry-run] [--force]
   python scripts/close_semester.py --undo        (reopen the semester)
"""
import argparse
import sys
from pathlib import Path

import pandas as pd
from boto3.dynamodb.conditions import Attr

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from app import config, db  # noqa: E402

KEYS = ["student_id", "record_key"]
COLS = {
    "attendance": ["student_id", "semester_id", "fortnight", "scheduled_hours", "attended_hours", "attendance_percentage"],
    "assessments": ["record_id", "student_id", "semester_id", "subject_id", "subject_type", "assessment_type",
                    "fortnight", "marks_obtained", "maximum_marks", "percentage", "submission_status"],
    "engagement": ["activity_id", "student_id", "semester_id", "fortnight", "activity_title",
                   "category", "outcome", "engagement_points"]}


def record_key(name, r):
    if name == "attendance":
        return f"ATT#{r['fortnight']:02d}"
    if name == "assessments":
        return f"ASS#{r['subject_id']}#{r['assessment_type']}"
    return f"ENG#{r['fortnight']:02d}#{r['activity_id']}"


def set_closed(value):
    db.table("state").update_item(
        Key={"pk": f"SEMESTER#{config.SEMESTER_ID}", "sk": "STATE"},
        UpdateExpression="SET closed = :v", ExpressionAttributeValues={":v": value})


def failed_students(records):
    """Students who failed or were ineligible in at least one subject."""
    marks = {}
    for r in records:
        if r["record_key"].startswith("ASS#"):
            marks.setdefault((r["student_id"], r["subject_id"], r["subject_type"]), {})[
                r["assessment_type"]] = r["marks_obtained"]
    failed = set()
    for (sid, _, kind), m in marks.items():
        try:
            if kind == "Theory":
                internal = ((m["Mid-1"] + m["Mid-2"]) / 2 + (m["Assignment-1"] + m["Assignment-2"]) / 2
                            + m["Presentation"])
            else:
                internal = m["Lab-Internal"]
            external = m["End-Semester"] if "End-Semester" in m else m["Lab-External"]
            passed = internal >= 14 and external >= 26
        except KeyError:            # a missing mark counts as not passed
            passed = False
        if not passed:
            failed.add(sid)
    return failed


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--data-dir", default=".")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--force", action="store_true", help="close even if some fortnight 6 entries are missing")
    ap.add_argument("--undo", action="store_true")
    a = ap.parse_args()
    closed = db.semester_closed()

    if a.undo:
        final = db.scan("records", FilterExpression=Attr("source").eq("final"), ConsistentRead=True)
        if not closed and not final:
            sys.exit("The semester is not closed.")
        set_closed(False)                               # flag first
        with db.table("records").batch_writer() as w:
            for r in final:
                w.delete_item(Key={k: r[k] for k in KEYS})
        print(f"Removed {len(final)} final records. Semester reopened.")
        return

    if closed:
        sys.exit("The semester is already closed (use --undo to reopen).")

    # 1. preflight
    students = sorted(s["student_id"] for s in db.scan("students"))
    live = db.scan("records", FilterExpression=Attr("fortnight").eq(config.LIVE_FORTNIGHT), ConsistentRead=True)
    with_att = {r["student_id"] for r in live if r["record_key"].startswith("ATT#")}
    n_ass = {s: 0 for s in students}
    for r in live:
        if r["record_key"].startswith("ASS#"):
            n_ass[r["student_id"]] += 1
    no_att = [s for s in students if s not in with_att]
    few = [(s, n) for s, n in n_ass.items() if n < 8]
    if no_att or few:
        print(f"Fortnight 6 gaps: {len(no_att)} students without attendance, "
              f"{len(few)} with fewer than 8 assessments.")
        for sid, n in few[:10]:
            print(f"  {sid}: {n}/8 assessments")
        if not a.force:
            sys.exit("Fix the gaps or re-run with --force.")

    # 2. read only the fortnight-7 rows from the original CSVs
    items = []
    for name, cols in COLS.items():
        df = pd.read_csv(Path(a.data_dir) / f"{name}.csv")
        if list(df.columns) != cols:
            sys.exit(f"{name}.csv columns are not as expected: {list(df.columns)}")
        df = df[df.fortnight == 7]
        if name == "assessments":
            df = df[df.marks_obtained.notna()]          # students not eligible for the exam have no marks
        for r in df.astype(object).to_dict("records"):
            item = {k: db.dec(v) for k, v in r.items() if pd.notna(v)}
            item["fortnight"] = int(r["fortnight"])
            items.append({**item, "record_key": record_key(name, {**r, "fortnight": 7}), "source": "final"})
        print(f"{name}: {len(df)} fortnight 7 rows" + (" (dry run)" if a.dry_run else ""))
    if a.dry_run:
        return

    # 3. load, then set the flag last
    with db.table("records").batch_writer(overwrite_by_pkeys=KEYS) as w:
        for item in items:
            w.put_item(Item=item)
    set_closed(True)

    # 4. report: what the fortnight 6 tiers said vs what happened
    failed = failed_students(db.scan("records", ConsistentRead=True))
    snaps = db.scan("snaps", FilterExpression=Attr("fortnight").eq(config.LIVE_FORTNIGHT), ConsistentRead=True)
    print("\nFortnight 6 tier vs final outcome (synthetic data):")
    for tier in ("Attention", "High", "On track"):
        ids = [s["student_id"] for s in snaps if s["tier"] == tier]
        if ids:
            print(f"  {tier:<10} {len(ids):>3} students, {sum(i in failed for i in ids):>3} "
                  "failed or ineligible in at least one subject")
    print("Semester closed.")


if __name__ == "__main__":
    main()
