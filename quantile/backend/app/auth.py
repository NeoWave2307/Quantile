import datetime as dt

import jwt
from fastapi import Depends, Header, HTTPException

from . import config, db


def login(email, password):
    r = db.rows("""SELECT u.user_id, u.role, u.full_name, s.student_id
                   FROM users u LEFT JOIN students s ON s.user_id = u.user_id
                   WHERE u.email = %s AND u.password_hash = crypt(%s, u.password_hash)""",
                (email.strip().lower(), password))
    if not r:
        raise HTTPException(401, "Wrong email or password")
    u = r[0]
    token = jwt.encode({"uid": u["user_id"], "role": u["role"], "sid": u["student_id"],
                        "exp": dt.datetime.now(dt.timezone.utc) + dt.timedelta(hours=12)},
                       config.SECRET, algorithm="HS256")
    return {"token": token, "role": u["role"], "name": u["full_name"], "student_id": u["student_id"]}


def current_user(authorization: str = Header(default="")):
    if not authorization.startswith("Bearer "):
        raise HTTPException(401, "Log in first")
    try:
        return jwt.decode(authorization[7:], config.SECRET, algorithms=["HS256"])
    except jwt.PyJWTError:
        raise HTTPException(401, "Session expired, log in again")


def mentor_only(user=Depends(current_user)):
    if user["role"] != "mentor":
        raise HTTPException(403, "Mentor only")
    return user


def student_only(user=Depends(current_user)):
    """A student's id comes from the token only, never from the request."""
    if user["role"] != "student" or not user.get("sid"):
        raise HTTPException(403, "Student only")
    return user
