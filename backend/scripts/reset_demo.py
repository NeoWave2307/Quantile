"""Wipe live fortnight-6 data so the demo can be run again. Seeded F1-F5 data is kept.
   python scripts/reset_demo.py
"""
import sys
from pathlib import Path

from boto3.dynamodb.conditions import Attr

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from app import config, db  # noqa: E402

if db.semester_closed():
    sys.exit("The semester is closed. Run close_semester.py --undo first.")

live = db.scan("records", FilterExpression=Attr("source").eq("live"), ConsistentRead=True)
with db.table("records").batch_writer() as w:
    for r in live:
        w.delete_item(Key={"student_id": r["student_id"], "record_key": r["record_key"]})
print(f"records: removed {len(live)} live items")

snaps = db.scan("snaps", FilterExpression=Attr("fortnight").eq(config.LIVE_FORTNIGHT), ConsistentRead=True)
with db.table("snaps").batch_writer() as w:
    for s in snaps:
        w.delete_item(Key={"student_id": s["student_id"], "fortnight": s["fortnight"]})
print(f"snapshots: removed {len(snaps)} fortnight 6 results (mentor comments included)")
print("Done.")
