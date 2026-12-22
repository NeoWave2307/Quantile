import uuid

from .. import db

ATT = ["student_id", "semester_id", "fortnight", "scheduled_hours", "attended_hours", "attendance_percentage"]
ASS = ["record_id", "student_id", "semester_id", "subject_id", "subject_type", "assessment_type",
       "fortnight", "marks_obtained", "maximum_marks", "percentage", "submission_status"]
ENG = ["activity_id", "student_id", "semester_id", "fortnight", "activity_title",
       "category", "outcome", "engagement_points"]
SNAP = ["student_id", "fortnight", "att", "att_recent", "att_slope", "att_std", "score", "score_min",
        "missed", "risk_probability", "tier", "reasons", "method", "status", "missing_inputs",
        "subject_spread", "mid_change", "academic", "creative", "sports", "strongest", "model_version"]


def history(sid):
    """One student's rows up to fortnight 6, shaped like the original CSVs."""
    q = "SELECT {} FROM {} WHERE student_id = %s AND fortnight <= 6"
    return (db.frame(q.format(",".join(ATT), "attendance"), (sid,), ATT),
            db.frame(q.format(",".join(ASS), "assessments"), (sid,), ASS),
            db.frame(q.format(",".join(ENG), "engagement"), (sid,), ENG))


def save_live(att_df, ass_df):
    with db.cursor() as cur:
        for r in att_df.to_dict("records"):
            cur.execute("""INSERT INTO attendance (student_id, semester_id, fortnight, scheduled_hours,
                             attended_hours, attendance_percentage, source)
                           VALUES (%s,%s,%s,%s,%s,%s,'live')
                           ON CONFLICT (student_id, fortnight) DO UPDATE SET
                             attended_hours = EXCLUDED.attended_hours,
                             attendance_percentage = EXCLUDED.attendance_percentage""",
                        (r["student_id"], r["semester_id"], int(r["fortnight"]), int(r["scheduled_hours"]),
                         int(r["attended_hours"]), round(float(r["attendance_percentage"]), 2)))
        for r in ass_df.to_dict("records"):
            cur.execute("""INSERT INTO assessments (record_id, student_id, semester_id, subject_id,
                             subject_type, assessment_type, fortnight, marks_obtained, maximum_marks,
                             percentage, submission_status, source)
                           VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,'live')
                           ON CONFLICT (record_id) DO UPDATE SET
                             marks_obtained = EXCLUDED.marks_obtained, percentage = EXCLUDED.percentage,
                             submission_status = EXCLUDED.submission_status""",
                        (r["record_id"], r["student_id"], r["semester_id"], r["subject_id"],
                         r["subject_type"], r["assessment_type"], int(r["fortnight"]),
                         float(r["marks_obtained"]), float(r["maximum_marks"]),
                         round(float(r["percentage"]), 2), r["submission_status"]))


def save_snapshot(s):
    """Upsert the result. The mentor's comment columns are never touched."""
    upd = ",".join(f"{c}=EXCLUDED.{c}" for c in SNAP[2:])
    with db.cursor() as cur:
        cur.execute(f"""INSERT INTO risk_snapshots ({','.join(SNAP)})
                        VALUES ({','.join(['%s'] * len(SNAP))})
                        ON CONFLICT (student_id, fortnight) DO UPDATE SET {upd}, computed_at = now()""",
                    [s[c] for c in SNAP])


def snapshots(sid):
    cols = [c for c in SNAP if c not in ("student_id", "model_version")] + ["computed_at"]
    return db.rows(f"SELECT {','.join(cols)} FROM risk_snapshots WHERE student_id = %s ORDER BY fortnight", (sid,))


def add_engagement(sid, title, category, outcome):
    sem = db.rows("SELECT semester_id FROM students WHERE student_id = %s", (sid,))[0]["semester_id"]
    db.rows("""INSERT INTO engagement (activity_id, student_id, semester_id, fortnight, activity_title,
                 category, outcome, engagement_points, source)
               VALUES (%s,%s,%s,6,%s,%s,%s,%s,'live')""",
            (f"LIVE-{sid}-{uuid.uuid4().hex[:6]}", sid, sem, title, category, outcome,
             2 if outcome == "Won" else 1))
