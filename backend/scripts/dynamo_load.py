"""Seed the five Quantile DynamoDB tables with fortnights 1-5 only.
Fortnight 6 (live) and fortnight 7 (semester close) are never loaded here.

  python dynamo_load.py --data-dir <folder> --profile quantile --dry-run
  python dynamo_load.py --data-dir <folder> --profile quantile

<folder> holds attendance.csv, assessments.csv, engagement.csv and student_reports.csv.
Credentials come from your AWS profile (aws configure), never from this file.
Needs: pip install boto3 pandas bcrypt
"""
import argparse
import sys
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path

import bcrypt
import boto3
import pandas as pd

REGION = "ap-south-1"
T = {"users": "QuantileUsers", "students": "QuantileStudents", "records": "QuantileAcademicRecords",
     "snaps": "QuantileRiskSnapshots", "state": "QuantileOperationalState"}
CURRENT = 5
EXPECT = {"attendance": 350, "assessments": 1610}
PASSWORD = "demo1234"
HOURS = {1: 72, 2: 66, 3: 66, 4: 60, 5: 66, 6: 66, 7: 60}
SUBJECTS = [("SE", "Software Engineering", "Theory"), ("CN", "Computer Networks", "Theory"),
            ("AI", "Artificial Intelligence", "Theory"), ("BT", "Building Technology", "Theory"),
            ("LR", "Logical Reasoning", "Theory"), ("SE_LAB", "SE Lab", "Lab"),
            ("CN_LAB", "CN Lab", "Lab"), ("AI_LAB", "AI Lab", "Lab")]
COLS = {
    "attendance": ["student_id", "semester_id", "fortnight", "scheduled_hours", "attended_hours", "attendance_percentage"],
    "assessments": ["record_id", "student_id", "semester_id", "subject_id", "subject_type", "assessment_type",
                    "fortnight", "marks_obtained", "maximum_marks", "percentage", "submission_status"],
    "engagement": ["activity_id", "student_id", "semester_id", "fortnight", "activity_title",
                   "category", "outcome", "engagement_points"]}
RANK = {"High": 0, "Attention": 1, "On track": 2}


def clean(d):
    """Plain dict for DynamoDB: floats become Decimal, blanks are dropped."""
    out = {}
    for k, v in d.items():
        if v is None or (isinstance(v, float) and v != v):
            continue
        if hasattr(v, "item"):
            v = v.item()
        out[k] = Decimal(str(round(v, 4))) if isinstance(v, float) else v
    return out


def read(folder, name):
    p = Path(folder) / f"{name}.csv"
    if not p.exists():
        sys.exit(f"Cannot find {p}")
    df = pd.read_csv(p)
    if name in COLS and list(df.columns) != COLS[name]:
        sys.exit(f"{name}.csv columns are {list(df.columns)}, expected {COLS[name]}")
    return df


def build(data_dir):
    """Return {table key: list of items}. Nothing after fortnight 5 is kept."""
    att, ass, eng = (read(data_dir, n) for n in COLS)
    att, ass, eng = (d[d.fortnight <= CURRENT] for d in (att, ass, eng))
    if len(att) != EXPECT["attendance"] or len(ass) != EXPECT["assessments"]:
        sys.exit(f"Unexpected counts: attendance {len(att)} (350), assessments {len(ass)} (1610)")
    if ass.duplicated(["student_id", "subject_id", "assessment_type"]).any():
        sys.exit("Duplicate student/subject/assessment rows found")
    rep = pd.read_csv(Path(data_dir) / "student_reports.csv")
    rep = rep[rep.fortnight <= CURRENT]
    if rep.fortnight.max() != CURRENT:
        sys.exit("student_reports.csv must cover fortnights 1-5")

    ids, sem = sorted(att.student_id.unique()), att.semester_id.iloc[0]
    now = datetime.now(timezone.utc).isoformat()
    pw = lambda: bcrypt.hashpw(PASSWORD.encode(), bcrypt.gensalt(rounds=10)).decode()
    items = {k: [] for k in T}

    items["users"].append(clean({"email": "mentor@quantile.demo", "user_id": 0, "role": "mentor",
                                 "full_name": "Mentor", "password_hash": pw()}))
    for n, sid in enumerate(ids, 1):
        email, name = f"stu{sid[3:]}@quantile.demo", f"Student {sid[3:]}"
        items["users"].append(clean({"email": email, "user_id": n, "role": "student", "full_name": name,
                                     "student_id": sid, "password_hash": pw()}))
        items["students"].append(clean({"student_id": sid, "user_id": n, "email": email,
                                        "full_name": name, "semester_id": sem}))

    for r in att.to_dict("records"):
        items["records"].append(clean({**r, "record_key": f"ATT#{int(r['fortnight']):02d}", "source": "seed"}))
    for r in ass.to_dict("records"):
        items["records"].append(clean({**r, "record_key": f"ASS#{r['subject_id']}#{r['assessment_type']}", "source": "seed"}))
    for r in eng.to_dict("records"):
        items["records"].append(clean({**r, "record_key": f"ENG#{int(r['fortnight']):02d}#{r['activity_id']}", "source": "seed"}))

    rep = rep.rename(columns={"Academic": "academic", "Creative": "creative", "Sports": "sports",
                              "eligibility_status": "status"})
    keep = ["student_id", "fortnight", "att", "att_recent", "att_slope", "att_std", "score", "score_min", "missed",
            "risk_probability", "tier", "reasons", "status", "subject_spread", "mid_change",
            "academic", "creative", "sports", "strongest"]
    for r in rep[keep].astype(object).to_dict("records"):
        k, p = int(r["fortnight"]), r["risk_probability"]
        p = 0.0 if p is None or p != p else float(p)
        items["snaps"].append(clean({**r, "fortnight": k, "reasons": r["reasons"] if r["reasons"] == r["reasons"] else "",
                                     "method": "model + rules" if k >= 4 else "rules only",
                                     "missing_inputs": "", "model_version": "build-1", "computed_at": now,
                                     "cohort_key": f"{sem}#{k}",
                                     "rank_key": f"{RANK[r['tier']]}#{1 - p:.3f}#{r['student_id']}"}))

    items["state"] = [
        {"pk": "CONFIG#SUBJECTS", "sk": "ALL",
         "subjects": [{"subject_id": a, "subject_name": b, "subject_type": c} for a, b, c in SUBJECTS]},
        {"pk": "CONFIG#FORTNIGHTS", "sk": "ALL", "scheduled_hours": {str(k): v for k, v in HOURS.items()}},
        {"pk": f"SEMESTER#{sem}", "sk": "STATE", "semester_id": sem, "current_fortnight": CURRENT,
         "live_fortnight": CURRENT + 1, "closed": False}]
    return items


def count(table):
    n, kw = 0, {"Select": "COUNT"}
    while True:
        r = table.scan(**kw)
        n += r["Count"]
        if "LastEvaluatedKey" not in r:
            return n
        kw["ExclusiveStartKey"] = r["LastEvaluatedKey"]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--data-dir", default=".")
    ap.add_argument("--profile", default=None, help="AWS profile name from aws configure")
    ap.add_argument("--region", default=REGION)
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args()

    items = build(a.data_dir)
    print("Items to write:", {T[k]: len(v) for k, v in items.items()})
    if a.dry_run:
        return print("Dry run: nothing written.")

    db = boto3.Session(profile_name=a.profile, region_name=a.region).resource("dynamodb")
    for k, name in T.items():
        db.Table(name).load()                      # fails early if a table is missing
    live, kw = [], {"FilterExpression": "#s IN (:l, :f)", "ExpressionAttributeNames": {"#s": "source"},
                    "ExpressionAttributeValues": {":l": "live", ":f": "final"}}
    while True:                                    # a scan returns at most 1 MB per call
        r = db.Table(T["records"]).scan(**kw)
        live += r["Items"]
        if "LastEvaluatedKey" not in r:
            break
        kw["ExclusiveStartKey"] = r["LastEvaluatedKey"]
    if live:
        sys.exit("Live or final rows already exist. Seeding stops so they are not mixed up.")

    for k, name in T.items():
        keys = {"users": ["email"], "students": ["student_id"], "records": ["student_id", "record_key"],
                "snaps": ["student_id", "fortnight"], "state": ["pk", "sk"]}[k]
        with db.Table(name).batch_writer(overwrite_by_pkeys=keys) as w:
            for it in items[k]:
                w.put_item(Item=it)
        print(f"{name}: wrote {len(items[k])}")

    print("\nCounts now in AWS:")
    ok = True
    for k, name in T.items():
        n = count(db.Table(name))
        ok &= n == len(items[k])
        print(f"  {name}: {n} {'OK' if n == len(items[k]) else 'MISMATCH, expected ' + str(len(items[k]))}")
    print("\nDONE." if ok else "\nCheck the mismatch above.")


if __name__ == "__main__":
    main()
