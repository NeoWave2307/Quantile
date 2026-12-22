from fastapi import APIRouter, Depends

from ..auth import student_only
from ..schemas import AssessmentsIn, AttendanceIn
from ..services import comments, fn6

router = APIRouter(prefix="/me", tags=["student"])


@router.get("/dashboard")
def dashboard(u=Depends(student_only)):
    return fn6.dashboard(u["sid"], student_view=True)


@router.put("/fn6/attendance")
def attendance(b: AttendanceIn, u=Depends(student_only)):
    return fn6.submit_attendance(u["sid"], b.attended_hours)


@router.put("/fn6/assessments")
def assessments(b: AssessmentsIn, u=Depends(student_only)):
    return fn6.submit_assessments(u["sid"], [i.model_dump() for i in b.assessments])


@router.get("/comment")
def comment(u=Depends(student_only)):
    return comments.read(u["sid"], mark_seen=True)
