"""Quick check of DynamoDB login.  Run from backend/:  python scripts/check_login.py"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from fastapi import HTTPException  # noqa: E402

from app import auth, db  # noqa: E402

for email, password in [("mentor@quantile.demo", "demo1234"), ("stu001@quantile.demo", "demo1234"),
                        ("stu001@quantile.demo", "wrong")]:
    try:
        r = auth.login(email, password)
        print(f"{email} / {password}: OK, role={r['role']}, student_id={r['student_id']}")
    except HTTPException as e:
        print(f"{email} / {password}: {e.status_code} {e.detail}")
print("semester closed:", db.semester_closed())
