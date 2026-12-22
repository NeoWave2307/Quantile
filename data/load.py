import argparse, sys
from pathlib import Path
import pandas as pd
import psycopg2
from psycopg2.extras import execute_values
import joblib

SCHEMA = """
DROP TABLE IF EXISTS risk_snapshots, engagement, assessments, attendance,
                     subjects, fortnights, students, users CASCADE;
DROP VIEW IF EXISTS final_results;
CREATE EXTENSION IF NOT EXISTS pgcrypto;

CREATE TABLE users (
  user_id SERIAL PRIMARY KEY, email TEXT UNIQUE NOT NULL, password_hash TEXT NOT NULL,
  role TEXT NOT NULL CHECK (role IN ('student','mentor')), full_name TEXT NOT NULL);
CREATE TABLE students (
  student_id TEXT PRIMARY KEY, user_id INTEGER UNIQUE NOT NULL REFERENCES users,
  semester_id TEXT NOT NULL);
CREATE TABLE fortnights (
  fortnight INTEGER PRIMARY KEY CHECK (fortnight BETWEEN 1 AND 7),
  scheduled_hours INTEGER NOT NULL);
CREATE TABLE subjects (
  subject_id TEXT PRIMARY KEY, subject_name TEXT NOT NULL,
  subject_type TEXT NOT NULL CHECK (subject_type IN ('Theory','Lab')));

CREATE TABLE attendance (
  student_id TEXT NOT NULL REFERENCES students, semester_id TEXT NOT NULL,
  fortnight INTEGER NOT NULL REFERENCES fortnights,
  scheduled_hours INTEGER NOT NULL, attended_hours INTEGER NOT NULL,
  attendance_percentage NUMERIC(5,2) NOT NULL,
  source TEXT NOT NULL CHECK (source IN ('seed','live','final')),
  PRIMARY KEY (student_id, fortnight),
  CHECK (attended_hours BETWEEN 0 AND scheduled_hours),
  CHECK ((source='seed' AND fortnight<=5) OR (source='live' AND fortnight=6)
      OR (source='final' AND fortnight=7)));

CREATE TABLE assessments (
  record_id TEXT PRIMARY KEY, student_id TEXT NOT NULL REFERENCES students,
  semester_id TEXT NOT NULL, subject_id TEXT NOT NULL REFERENCES subjects,
  subject_type TEXT NOT NULL CHECK (subject_type IN ('Theory','Lab')),
  assessment_type TEXT NOT NULL, fortnight INTEGER NOT NULL REFERENCES fortnights,
  marks_obtained NUMERIC(5,1) NOT NULL, maximum_marks NUMERIC(5,1) NOT NULL,
  percentage NUMERIC(5,2) NOT NULL,
  submission_status TEXT NOT NULL
    CHECK (submission_status IN ('Submitted','Not Submitted','Not Applicable')),
  source TEXT NOT NULL CHECK (source IN ('seed','live','final')),
  UNIQUE (student_id, subject_id, assessment_type),
  CHECK (marks_obtained BETWEEN 0 AND maximum_marks),
  CHECK (submission_status <> 'Not Submitted' OR marks_obtained = 0),
  CHECK ((source='seed' AND fortnight<=5) OR (source='live' AND fortnight=6)
      OR (source='final' AND fortnight=7)));

CREATE TABLE engagement (
  activity_id TEXT PRIMARY KEY, student_id TEXT NOT NULL REFERENCES students,
  semester_id TEXT NOT NULL, fortnight INTEGER NOT NULL REFERENCES fortnights,
  activity_title TEXT NOT NULL,
  category TEXT NOT NULL CHECK (category IN ('Academic','Creative','Sports')),
  outcome TEXT NOT NULL CHECK (outcome IN ('Won','Participated')),
  engagement_points INTEGER NOT NULL,
  source TEXT NOT NULL CHECK (source IN ('seed','live','final')),
  CHECK ((source='seed' AND fortnight<=5) OR (source='live' AND fortnight=6)
      OR (source='final' AND fortnight=7)));

CREATE TABLE risk_snapshots (
  student_id TEXT NOT NULL REFERENCES students,
  fortnight INTEGER NOT NULL REFERENCES fortnights,
  att NUMERIC, att_recent NUMERIC, att_slope NUMERIC, att_std NUMERIC,
  score NUMERIC, score_min NUMERIC, missed INTEGER,
  risk_probability NUMERIC(4,3),
  tier TEXT NOT NULL CHECK (tier IN ('High','Attention','On track')),
  reasons TEXT, method TEXT NOT NULL,
  status TEXT NOT NULL CHECK (status IN ('provisional','final')),
  missing_inputs TEXT, subject_spread NUMERIC, mid_change NUMERIC,
  academic NUMERIC, creative NUMERIC, sports NUMERIC, strongest TEXT,
  model_version TEXT, computed_at TIMESTAMPTZ DEFAULT now(),
  mentor_comment TEXT, mentor_commented_at TIMESTAMPTZ, comment_seen_at TIMESTAMPTZ,
  PRIMARY KEY (student_id, fortnight),
  CHECK (mentor_comment IS NULL OR fortnight = 6),
  CHECK (mentor_comment IS NULL OR length(trim(mentor_comment)) > 0));

INSERT INTO fortnights VALUES (1,72),(2,66),(3,66),(4,60),(5,66),(6,66),(7,60);
INSERT INTO subjects VALUES
 ('SE','Software Engineering','Theory'),('CN','Computer Networks','Theory'),
 ('AI','Artificial Intelligence','Theory'),('BT','Building Technology','Theory'),
 ('LR','Logical Reasoning','Theory'),
 ('SE_LAB','SE Lab','Lab'),('CN_LAB','CN Lab','Lab'),('AI_LAB','AI Lab','Lab');

INSERT INTO users (email, password_hash, role, full_name)
VALUES ('mentor@quantile.demo', crypt('demo1234', gen_salt('bf')), 'mentor', 'Mentor');
INSERT INTO users (email, password_hash, role, full_name)
SELECT 'stu'||lpad(n::text,3,'0')||'@quantile.demo', crypt('demo1234', gen_salt('bf')),
       'student', 'Student '||lpad(n::text,3,'0') FROM generate_series(1,70) n;
INSERT INTO students (student_id, user_id, semester_id)
SELECT 'STU'||lpad(n::text,3,'0'), u.user_id, 'SEM001' FROM generate_series(1,70) n
JOIN users u ON u.email = 'stu'||lpad(n::text,3,'0')||'@quantile.demo';

CREATE VIEW final_results AS
SELECT *, internal >= 14 AS internal_eligible, external >= 26 AS external_pass,
       (internal >= 14 AND external >= 26) AS subject_pass, internal + external AS total
FROM (SELECT student_id, subject_id, subject_type,
  CASE WHEN subject_type='Theory' THEN
    (max(marks_obtained) FILTER (WHERE assessment_type='Mid-1')
   + max(marks_obtained) FILTER (WHERE assessment_type='Mid-2'))/2
  + (max(marks_obtained) FILTER (WHERE assessment_type='Assignment-1')
   + max(marks_obtained) FILTER (WHERE assessment_type='Assignment-2'))/2
  + max(marks_obtained) FILTER (WHERE assessment_type='Presentation')
  ELSE max(marks_obtained) FILTER (WHERE assessment_type='Lab-Internal') END AS internal,
  max(marks_obtained) FILTER (WHERE assessment_type IN ('End-Semester','Lab-External')) AS external
  FROM assessments GROUP BY student_id, subject_id, subject_type) t;
"""

COLS = {
 "attendance": ["student_id","semester_id","fortnight","scheduled_hours","attended_hours","attendance_percentage"],
 "assessments": ["record_id","student_id","semester_id","subject_id","subject_type","assessment_type",
                 "fortnight","marks_obtained","maximum_marks","percentage","submission_status"],
 "engagement": ["activity_id","student_id","semester_id","fortnight","activity_title",
                "category","outcome","engagement_points"],
}
RISK = ["student_id","fortnight","att","att_recent","att_slope","att_std","score","score_min","missed",
        "risk_probability","tier","reasons","method","status","subject_spread","mid_change",
        "academic","creative","sports","strongest","model_version"]

def read(folder, name):
    p = Path(folder) / f"{name}.csv"
    if not p.exists():
        sys.exit(f"Cannot find {p}")
    df = pd.read_csv(p)
    if name in COLS and list(df.columns) != COLS[name]:
        sys.exit(f"{name}.csv columns are {list(df.columns)}\nexpected {COLS[name]}")
    return df

def put(cur, table, df):
    rows = df.astype(object).where(df.notna(), None).values.tolist()
    execute_values(cur, f"INSERT INTO {table} ({','.join(df.columns)}) VALUES %s", rows)
    return len(rows)

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--data-dir", default=".")
    ap.add_argument("--db", required=True)
    ap.add_argument("--final", action="store_true", help="also load fortnight 7 (semester close)")
    a = ap.parse_args()

    data = {n: read(a.data_dir, n) for n in COLS}
    rep = pd.read_csv(Path(a.data_dir) / "student_reports.csv")
    rep = rep.rename(columns={"Academic": "academic", "Creative": "creative",
                              "Sports": "sports", "eligibility_status": "status"})
    rep = rep[rep.fortnight <= 5].copy()
    rep["method"] = rep.fortnight.map(lambda k: "model + rules" if k >= 4 else "rules only")
    rep["model_version"] = "build-1"
    rep = rep[RISK]

    con = psycopg2.connect(a.db)
    try:
        with con, con.cursor() as cur:
            cur.execute(SCHEMA)
            for name, df in data.items():
                seed = df[df.fortnight <= 5].assign(source="seed")
                print(name, "seed rows:", put(cur, name, seed))
            print("risk_snapshots rows:", put(cur, "risk_snapshots", rep))
            if a.final:
                for name, df in data.items():
                    f7 = df[(df.fortnight == 7) & df.iloc[:, 0].notna()]
                    if name == "assessments":
                        f7 = f7[f7.marks_obtained.notna()]
                    print(name, "final rows:", put(cur, name, f7.assign(source="final")))
            cur.execute("SELECT (SELECT count(*) FROM attendance), (SELECT count(*) FROM assessments)")
            att, ass = cur.fetchone()
            if not a.final and (att != 350 or ass != 1610):
                raise SystemExit(f"Unexpected counts: attendance {att} (350), assessments {ass} (1610)")
        print("\nDONE. All tables created and loaded.")
    except Exception as e:
        print("\nFAILED, nothing was saved:\n", e)
        sys.exit(1)

main()