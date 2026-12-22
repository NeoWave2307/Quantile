"""Semester close: adds the fortnight-7 (end-semester) rows. Nothing else is changed.
   python scripts/close_semester.py --data-dir <folder with the original CSVs> --db "..." [--dry-run] [--force]
   python scripts/close_semester.py --db "..." --undo        (reopen the semester)
"""
import argparse
import os
import sys
from pathlib import Path

import pandas as pd
import psycopg2
from psycopg2.extras import execute_values

COLS = {
    "attendance": ["student_id", "semester_id", "fortnight", "scheduled_hours", "attended_hours", "attendance_percentage"],
    "assessments": ["record_id", "student_id", "semester_id", "subject_id", "subject_type", "assessment_type",
                    "fortnight", "marks_obtained", "maximum_marks", "percentage", "submission_status"],
    "engagement": ["activity_id", "student_id", "semester_id", "fortnight", "activity_title",
                   "category", "outcome", "engagement_points"],
}
ap = argparse.ArgumentParser()
ap.add_argument("--data-dir", default=".")
ap.add_argument("--db", default=os.environ.get("QUANTILE_DB", ""))
ap.add_argument("--dry-run", action="store_true")
ap.add_argument("--force", action="store_true", help="close even if some fortnight 6 entries are missing")
ap.add_argument("--undo", action="store_true")
a = ap.parse_args()
if not a.db:
    sys.exit("Give --db or set QUANTILE_DB")

con = psycopg2.connect(a.db)
with con, con.cursor() as cur:
    cur.execute("SELECT count(*) FROM attendance WHERE fortnight = 7")
    closed = cur.fetchone()[0] > 0

    if a.undo:
        if not closed:
            sys.exit("The semester is not closed.")
        for t in COLS:
            cur.execute(f"DELETE FROM {t} WHERE source = 'final'")
            print(f"{t}: removed {cur.rowcount} final rows")
        con.commit()          # sys.exit inside "with" would roll back
        print("Semester reopened.")
        sys.exit(0)

    if closed:
        sys.exit("The semester is already closed (use --undo to reopen).")

    # 1. preflight
    cur.execute("""SELECT s.student_id FROM students s WHERE NOT EXISTS
                   (SELECT 1 FROM attendance a WHERE a.student_id = s.student_id AND a.fortnight = 6) ORDER BY 1""")
    no_att = [r[0] for r in cur.fetchall()]
    cur.execute("""SELECT s.student_id, count(a.record_id) FROM students s
                   LEFT JOIN assessments a ON a.student_id = s.student_id AND a.fortnight = 6
                   GROUP BY s.student_id HAVING count(a.record_id) < 8 ORDER BY 1""")
    few = cur.fetchall()
    if (no_att or few):
        print(f"Fortnight 6 gaps: {len(no_att)} students without attendance, "
              f"{len(few)} with fewer than 8 assessments.")
        for sid, n in few[:10]:
            print(f"  {sid}: {n}/8 assessments")
        if not a.force:
            sys.exit("Fix the gaps or re-run with --force.")

    # 2. read only the fortnight-7 rows from the original CSVs
    f7 = {}
    for name, cols in COLS.items():
        df = pd.read_csv(Path(a.data_dir) / f"{name}.csv")
        if list(df.columns) != cols:
            sys.exit(f"{name}.csv columns are not as expected: {list(df.columns)}")
        df = df[df.fortnight == 7]
        if name == "assessments":
            df = df[df.marks_obtained.notna()]     # students not eligible for the exam have no marks
        f7[name] = df
        print(f"{name}: {len(df)} fortnight 7 rows" + (" (dry run)" if a.dry_run else ""))
    if a.dry_run:
        sys.exit(0)

    # 3. load
    for name, df in f7.items():
        rows = df.astype(object).where(df.notna(), None).assign(source="final").values.tolist()
        execute_values(cur, f"INSERT INTO {name} ({','.join(COLS[name])}, source) VALUES %s", rows)

    # 4. report: what the fortnight 6 tiers said vs what happened
    cur.execute("""SELECT r.tier, count(*), count(*) FILTER (WHERE f.failed)
                   FROM risk_snapshots r JOIN (SELECT student_id,
                          bool_or(NOT coalesce(subject_pass, false)) AS failed
                        FROM final_results GROUP BY student_id) f USING (student_id)
                   WHERE r.fortnight = 6 GROUP BY r.tier ORDER BY 1""")
    print("\nFortnight 6 tier vs final outcome (synthetic data):")
    for tier, n, failed in cur.fetchall():
        print(f"  {tier:<10} {n:>3} students, {failed:>3} failed or ineligible in at least one subject")
print("Semester closed.")
