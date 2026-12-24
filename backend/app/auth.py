import datetime as dt

import bcrypt
import jwt
from fastapi import Depends, Header, HTTPException

from . import config, db


def login(email, password):
    email, secret = email.strip().lower(), password.encode()
    u = db.get("users", email=email) if email else None
    # bcrypt only accepts up to 72 bytes
    if not u or len(secret) > 72 or not bcrypt.checkpw(secret, u["password_hash"].encode()):
        raise HTTPException(401, "Wrong email or password")
    token = jwt.encode({"uid": u["user_id"], "role": u["role"], "sid": u.get("student_id"),
                        "exp": dt.datetime.now(dt.timezone.utc) + dt.timedelta(hours=12)},
                       config.SECRET, algorithm="HS256")
    return {"token": token, "role": u["role"], "name": u["full_name"], "student_id": u.get("student_id")}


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
