"""Quick check of the read screens.  Run from backend/:  python scripts/check_reads.py"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from app.routers import mentor_routes as m  # noqa: E402
from app.services import fn6  # noqa: E402

c = m.cohort()
print("students:", len(c["students"]), "tiers:", c["counts"])
print("subjects:", len(m.subjects()))
d = fn6.dashboard("STU010", student_view=False)
print("STU010: attendance", len(d["attendance"]), "assessments", len(d["assessments"]),
      "engagement", len(d["engagement"]), "snapshots", len(d["snapshots"]))
