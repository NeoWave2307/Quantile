from fastapi import HTTPException

from .. import db


def read(sid, mark_seen=False):
    if mark_seen:
        db.rows("""UPDATE risk_snapshots SET comment_seen_at = now()
                   WHERE student_id = %s AND fortnight = 6
                     AND mentor_comment IS NOT NULL AND comment_seen_at IS NULL""", (sid,))
    r = db.rows("""SELECT mentor_comment AS comment, mentor_commented_at AS written_at,
                          comment_seen_at AS seen_at, computed_at > mentor_commented_at AS result_changed
                   FROM risk_snapshots WHERE student_id = %s AND fortnight = 6""", (sid,))
    return r[0] if r and r[0]["comment"] else None


def write(sid, text):
    text = (text or "").strip()
    if not text:
        raise HTTPException(422, "Comment is empty")
    r = db.rows("""UPDATE risk_snapshots SET mentor_comment = %s, mentor_commented_at = now(),
                          comment_seen_at = NULL
                   WHERE student_id = %s AND fortnight = 6 RETURNING 1""", (text, sid))
    if not r:
        raise HTTPException(409, "This student has no fortnight 6 result yet")
    return read(sid)
