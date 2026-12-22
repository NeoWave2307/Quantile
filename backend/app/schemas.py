from typing import Literal

from pydantic import BaseModel


class Login(BaseModel):
    email: str
    password: str


class AttendanceIn(BaseModel):
    attended_hours: int


class AssessmentItem(BaseModel):
    subject_id: str
    assessment_type: str
    marks_obtained: float | None = None
    submission_status: str = "Not Applicable"


class AssessmentsIn(BaseModel):
    assessments: list[AssessmentItem]


class CommentIn(BaseModel):
    comment: str


class EngagementIn(BaseModel):
    activity_title: str
    category: Literal["Academic", "Creative", "Sports"]
    outcome: Literal["Won", "Participated"]
