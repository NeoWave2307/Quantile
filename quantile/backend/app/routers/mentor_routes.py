from fastapi import APIRouter, Depends, HTTPException

from .. import db
from ..auth import mentor_only
from ..schemas import AssessmentsIn, AttendanceIn, CommentIn, EngagementIn
from ..services import comments, data_access as da, fn6

router = APIRouter(tags=["mentor"], dependencies=[Depends(mentor_only)])
ORDER = {"High": 0, "Attention": 1, "On track": 2}


@router.get("/students")
def cohort():
    r = db.rows("""SELECT s.student_id, u.full_name, r5.tier AS tier5, r6.tier AS tier6,
                          r5.risk_probability AS p5, r6.risk_probability AS p6, r6.status,
                          r5.att, r5.score, COALESCE(r6.strongest, r5.strongest) AS strongest,
                          (r6.mentor_comment IS NOT NULL) AS has_comment, r6.comment_seen_at AS seen_at
                   FROM students s JOIN users u USING (user_id)
                   LEFT JOIN risk_snapshots r5 ON r5.student_id = s.student_id AND r5.fortnight = 5
                   LEFT JOIN risk_snapshots r6 ON r6.student_id = s.student_id AND r6.fortnight = 6""")
    counts = {"High": 0, "Attention": 0, "On track": 0}
    for x in r:
        x["tier"] = x["tier6"] or x["tier5"]
        x["fortnight"] = 6 if x["tier6"] else 5 if x["tier5"] else None
        x["changed"] = bool(x["tier6"] and x["tier5"] and x["tier6"] != x["tier5"])
        if x["tier"]:
            counts[x["tier"]] += 1
    r.sort(key=lambda x: (ORDER.get(x["tier"], 3),
                          -(x["p6"] if x["p6"] is not None else (x["p5"] or 0)), x["student_id"]))
    return {"counts": counts, "students": r}


@router.get("/subjects")
def subjects():
    return db.rows("""SELECT subject_id, round(avg(percentage)::numeric, 1) AS avg_percentage,
                  round((avg((submission_status = 'Not Submitted')::int)
                         FILTER (WHERE submission_status <> 'Not Applicable'))::numeric * 100, 1)
                         AS non_submission_pct
                FROM assessments WHERE fortnight <= 6 GROUP BY subject_id ORDER BY subject_id""")


@router.get("/students/{sid}/dashboard")
def dashboard(sid: str):
    return fn6.dashboard(sid, student_view=False)


@router.put("/students/{sid}/fn6/attendance")
def attendance(sid: str, b: AttendanceIn):
    return fn6.submit_attendance(sid, b.attended_hours)


@router.put("/students/{sid}/fn6/assessments")
def assessments(sid: str, b: AssessmentsIn):
    return fn6.submit_assessments(sid, [i.model_dump() for i in b.assessments])


@router.post("/students/{sid}/fn6/engagement")
def engagement(sid: str, b: EngagementIn):
    if db.semester_closed():
        raise HTTPException(409, "The semester is closed, fortnight 6 can no longer be changed")
    if not db.rows("SELECT 1 FROM students WHERE student_id = %s", (sid,)):
        raise HTTPException(404, "Unknown student")
    da.add_engagement(sid, b.activity_title, b.category, b.outcome)
    return fn6.scoring.compute_snapshot(sid)


@router.get("/students/{sid}/comment")
def get_comment(sid: str):
    return comments.read(sid)


@router.put("/students/{sid}/comment")
def put_comment(sid: str, b: CommentIn):
    return comments.write(sid, b.comment)
