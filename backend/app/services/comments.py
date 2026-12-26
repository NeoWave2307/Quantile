import datetime as dt

from botocore.exceptions import ClientError
from fastapi import HTTPException

from .. import config, db


def read(sid, mark_seen=False):
    key = {"student_id": sid, "fortnight": config.LIVE_FORTNIGHT}
    if mark_seen:
        try:        # only the first time a student sees a comment
            db.table("snaps").update_item(
                Key=key, UpdateExpression="SET comment_seen_at = :now",
                ConditionExpression="attribute_exists(mentor_comment) AND attribute_not_exists(comment_seen_at)",
                ExpressionAttributeValues={":now": dt.datetime.now(dt.timezone.utc).isoformat()})
        except ClientError as e:
            if e.response["Error"]["Code"] != "ConditionalCheckFailedException":
                raise
    r = db.get("snaps", **key)
    if not r or not r.get("mentor_comment"):
        return None
    return {"comment": r["mentor_comment"], "written_at": r.get("mentor_commented_at"),
            "seen_at": r.get("comment_seen_at"),
            "result_changed": r["computed_at"] > r["mentor_commented_at"]}


def write(sid, text):
    text = (text or "").strip()
    if not text:
        raise HTTPException(422, "Comment is empty")
    try:
        db.table("snaps").update_item(
            Key={"student_id": sid, "fortnight": config.LIVE_FORTNIGHT},
            UpdateExpression="SET mentor_comment = :c, mentor_commented_at = :now REMOVE comment_seen_at",
            ConditionExpression="attribute_exists(student_id)",     # never create a half-empty result
            ExpressionAttributeValues={":c": text, ":now": dt.datetime.now(dt.timezone.utc).isoformat()})
    except ClientError as e:
        if e.response["Error"]["Code"] != "ConditionalCheckFailedException":
            raise
        raise HTTPException(409, "This student has no fortnight 6 result yet")
    return read(sid)
