"""Live fortnight-6 entry and the dashboard view. Same code for student and mentor."""
from fastapi import HTTPException

from .. import db
from . import comments, data_access as da, scoring

P, SCHEMA = scoring.P, scoring.SCHEMA


STATUSES = {"Submitted", "Not Submitted", "Not Applicable"}


def _check_open(sid):
    if db.semester_closed():
        raise HTTPException(409, "The semester is closed, fortnight 6 can no longer be changed")
    if not db.get("students", student_id=sid):
        raise HTTPException(404, "Unknown student")


def _run(sid, entry):
    _check_open(sid)
    a, s, errors = P.entries_to_rows([{"student_id": sid, **entry}], SCHEMA, {sid})
    if errors:
        raise HTTPException(422, errors)
    da.save_live(a, s)
    return scoring.compute_snapshot(sid)


def submit_attendance(sid, hours):
    return _run(sid, {"attended_hours": hours})


def submit_assessments(sid, items):
    submittable = set(SCHEMA["submittable"])
    for i in items:   # exams have no submission status
        if i["assessment_type"] not in submittable:
            i["submission_status"] = "Not Applicable"
        if i["submission_status"] not in STATUSES:
            raise HTTPException(422, f"Unknown submission status: {i['submission_status']}")
    return _run(sid, {"assessments": items})


def submit_engagement(sid, title, category, outcome):
    _check_open(sid)
    da.add_engagement(sid, title, category, outcome)
    return scoring.compute_snapshot(sid)


def dashboard(sid, student_view):
    info = db.get("students", student_id=sid)
    if not info:
        raise HTTPException(404, "Unknown student")

    def pick(rows, cols, order):
        return [{c: r.get(c) for c in cols} for r in sorted(rows, key=lambda r: [r[k] for k in order])]

    att, ass, eng = da.records(sid)
    att = pick(att, ["fortnight", "scheduled_hours", "attended_hours", "attendance_percentage"], ["fortnight"])
    ass = pick(ass, ["subject_id", "subject_type", "assessment_type", "fortnight", "marks_obtained",
                     "maximum_marks", "percentage", "submission_status"],
               ["fortnight", "subject_id", "assessment_type"])
    eng = pick(eng, ["fortnight", "activity_title", "category", "outcome", "engagement_points"], ["fortnight"])
    done = {(r["subject_id"], r["assessment_type"]): r for r in ass if r["fortnight"] == 6}
    items = [{"subject_id": s, "assessment_type": t, "max": SCHEMA["max_marks"][t],
              "marks": done.get((s, t), {}).get("marks_obtained")} for s, t in SCHEMA["expected"]]
    f6 = next((r for r in att if r["fortnight"] == 6), None)
    return {"student": {"student_id": sid, "full_name": info["full_name"]}, "closed": db.semester_closed(),
            "attendance": att, "assessments": ass, "engagement": eng,
            "snapshots": da.snapshots(sid),
            "f6": {"scheduled_hours": SCHEMA["scheduled_hours"],
                   "attended_hours": f6["attended_hours"] if f6 else None, "items": items},
            "comment": comments.read(sid, mark_seen=student_view)}
