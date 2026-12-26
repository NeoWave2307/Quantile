from decimal import ROUND_HALF_UP, Decimal

from boto3.dynamodb.conditions import Attr, Key
from fastapi import APIRouter, Depends

from .. import config, db
from ..auth import mentor_only
from ..schemas import AssessmentsIn, AttendanceIn, CommentIn, EngagementIn
from ..services import comments, fn6

router = APIRouter(tags=["mentor"], dependencies=[Depends(mentor_only)])
ORDER = {"High": 0, "Attention": 1, "On track": 2}


@router.get("/students")
def cohort():
    sem = config.SEMESTER_ID
    students = db.query("students", IndexName="by_semester", KeyConditionExpression=Key("semester_id").eq(sem))
    snap = {k: {x["student_id"]: x for x in db.query(
                "snaps", IndexName="by_cohort", KeyConditionExpression=Key("cohort_key").eq(f"{sem}#{k}"))}
            for k in (5, 6)}
    r, counts = [], {"High": 0, "Attention": 0, "On track": 0}
    for s in students:
        r5, r6 = snap[5].get(s["student_id"], {}), snap[6].get(s["student_id"], {})
        x = {"student_id": s["student_id"], "full_name": s["full_name"],
             "tier5": r5.get("tier"), "tier6": r6.get("tier"),
             "p5": r5.get("risk_probability"), "p6": r6.get("risk_probability"), "status": r6.get("status"),
             "att": r5.get("att"), "score": r5.get("score"),
             "strongest": r6.get("strongest") or r5.get("strongest"),
             "has_comment": "mentor_comment" in r6, "seen_at": r6.get("comment_seen_at")}
        x["tier"] = x["tier6"] or x["tier5"]
        x["fortnight"] = 6 if x["tier6"] else 5
        x["changed"] = bool(x["tier6"] and x["tier5"] and x["tier6"] != x["tier5"])
        counts[x["tier"]] += 1
        r.append(x)
    r.sort(key=lambda x: (ORDER[x["tier"]],
                          -(x["p6"] if x["p6"] is not None else (x["p5"] or 0)), x["student_id"]))
    return {"counts": counts, "students": r}


def _round1(v):
    return float(Decimal(str(v)).quantize(Decimal("0.1"), ROUND_HALF_UP))


@router.get("/subjects")
def subjects():
    rows = db.scan("records", FilterExpression=Attr("record_key").begins_with("ASS#") & Attr("fortnight").lte(6))
    by_subject = {}
    for x in rows:
        by_subject.setdefault(x["subject_id"], []).append(x)
    out = []
    for sid, items in sorted(by_subject.items()):
        missed = [x["submission_status"] == "Not Submitted" for x in items
                  if x["submission_status"] != "Not Applicable"]
        out.append({"subject_id": sid,
                    "avg_percentage": _round1(sum(x["percentage"] for x in items) / len(items)),
                    "non_submission_pct": _round1(sum(missed) / len(missed) * 100) if missed else None})
    return out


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
    return fn6.submit_engagement(sid, b.activity_title, b.category, b.outcome)


@router.get("/students/{sid}/comment")
def get_comment(sid: str):
    return comments.read(sid)


@router.put("/students/{sid}/comment")
def put_comment(sid: str, b: CommentIn):
    return comments.write(sid, b.comment)
