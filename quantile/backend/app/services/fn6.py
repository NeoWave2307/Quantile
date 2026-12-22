"""Live fortnight-6 entry and the dashboard view. Same code for student and mentor."""
from fastapi import HTTPException

from .. import db
from . import comments, data_access as da, scoring

P, SCHEMA = scoring.P, scoring.SCHEMA


def _run(sid, entry):
    if db.semester_closed():
        raise HTTPException(409, "The semester is closed, fortnight 6 can no longer be changed")
    if not db.rows("SELECT 1 FROM students WHERE student_id = %s", (sid,)):
        raise HTTPException(404, "Unknown student")
    a, s, errors = P.entries_to_rows([{"student_id": sid, **entry}], SCHEMA, {sid})
    if errors:
        raise HTTPException(422, errors)
    da.save_live(a, s)
    return scoring.compute_snapshot(sid)


def submit_attendance(sid, hours):
    return _run(sid, {"attended_hours": hours})


def submit_assessments(sid, items):
    if not items:
        raise HTTPException(422, "No assessments entered")
    submittable = set(SCHEMA["submittable"])
    for i in items:   # exams have no submission status
        if i["assessment_type"] not in submittable:
            i["submission_status"] = "Not Applicable"
    return _run(sid, {"assessments": items})


def dashboard(sid, student_view):
    info = db.rows("SELECT s.student_id, u.full_name FROM students s JOIN users u USING (user_id) "
                   "WHERE s.student_id = %s", (sid,))
    if not info:
        raise HTTPException(404, "Unknown student")
    att = db.rows("SELECT fortnight, scheduled_hours, attended_hours, attendance_percentage FROM attendance "
                  "WHERE student_id = %s AND fortnight <= 6 ORDER BY fortnight", (sid,))
    ass = db.rows("SELECT subject_id, subject_type, assessment_type, fortnight, marks_obtained, maximum_marks, "
                  "percentage, submission_status FROM assessments WHERE student_id = %s AND fortnight <= 6 "
                  "ORDER BY fortnight, subject_id, assessment_type", (sid,))
    eng = db.rows("SELECT fortnight, activity_title, category, outcome, engagement_points FROM engagement "
                  "WHERE student_id = %s AND fortnight <= 6 ORDER BY fortnight", (sid,))
    done = {(r["subject_id"], r["assessment_type"]): r for r in ass if r["fortnight"] == 6}
    items = [{"subject_id": s, "assessment_type": t, "max": SCHEMA["max_marks"][t],
              "marks": done.get((s, t), {}).get("marks_obtained")} for s, t in SCHEMA["expected"]]
    f6 = next((r for r in att if r["fortnight"] == 6), None)
    return {"student": info[0], "closed": db.semester_closed(),
            "attendance": att, "assessments": ass, "engagement": eng,
            "snapshots": da.snapshots(sid),
            "f6": {"scheduled_hours": SCHEMA["scheduled_hours"],
                   "attended_hours": f6["attended_hours"] if f6 else None, "items": items},
            "comment": comments.read(sid, mark_seen=student_view)}
