import datetime as dt
import uuid

import pandas as pd
from boto3.dynamodb.conditions import Key

from .. import config, db

ATT = ["student_id", "semester_id", "fortnight", "scheduled_hours", "attended_hours", "attendance_percentage"]
ASS = ["record_id", "student_id", "semester_id", "subject_id", "subject_type", "assessment_type",
       "fortnight", "marks_obtained", "maximum_marks", "percentage", "submission_status"]
ENG = ["activity_id", "student_id", "semester_id", "fortnight", "activity_title",
       "category", "outcome", "engagement_points"]
SNAP = ["student_id", "fortnight", "att", "att_recent", "att_slope", "att_std", "score", "score_min",
        "missed", "risk_probability", "tier", "reasons", "method", "status", "missing_inputs",
        "subject_spread", "mid_change", "academic", "creative", "sports", "strongest", "model_version"]


def records(sid):
    """All of one student's rows up to fortnight 6, split by kind."""
    items = db.query("records", KeyConditionExpression=Key("student_id").eq(sid), ConsistentRead=True)
    return tuple([r for r in items if r["record_key"].startswith(prefix) and r["fortnight"] <= 6]
                 for prefix in ("ATT#", "ASS#", "ENG#"))


def history(sid):
    """One student's rows up to fortnight 6, shaped like the original CSVs."""
    return tuple(pd.DataFrame(rows, columns=cols) for rows, cols in zip(records(sid), (ATT, ASS, ENG)))


def save_live(att_df, ass_df):
    """Fortnight 6 entries. The key is fixed per item, so saving again overwrites, never duplicates."""
    items = []
    for r in att_df.to_dict("records"):
        items.append({"student_id": r["student_id"], "record_key": f"ATT#{int(r['fortnight']):02d}",
                      "semester_id": r["semester_id"], "fortnight": int(r["fortnight"]),
                      "scheduled_hours": int(r["scheduled_hours"]), "attended_hours": int(r["attended_hours"]),
                      "attendance_percentage": db.dec(round(float(r["attendance_percentage"]), 2)),
                      "source": "live"})
    for r in ass_df.to_dict("records"):
        items.append({"student_id": r["student_id"],
                      "record_key": f"ASS#{r['subject_id']}#{r['assessment_type']}",
                      "record_id": r["record_id"], "semester_id": r["semester_id"],
                      "subject_id": r["subject_id"], "subject_type": r["subject_type"],
                      "assessment_type": r["assessment_type"], "fortnight": int(r["fortnight"]),
                      "marks_obtained": db.dec(float(r["marks_obtained"])),
                      "maximum_marks": db.dec(float(r["maximum_marks"])),
                      "percentage": db.dec(round(float(r["percentage"]), 2)),
                      "submission_status": r["submission_status"], "source": "live"})
    with db.table("records").batch_writer(overwrite_by_pkeys=["student_id", "record_key"]) as w:
        for item in items:
            w.put_item(Item=item)


def save_snapshot(s):
    """Upsert the result. Only the listed attributes are set, so the mentor's comment is never touched."""
    tier_rank = {"High": 0, "Attention": 1, "On track": 2}[s["tier"]]
    values = {c: db.dec(s[c]) for c in SNAP[2:]}
    values["computed_at"] = dt.datetime.now(dt.timezone.utc).isoformat()
    values["cohort_key"] = f"{config.SEMESTER_ID}#{s['fortnight']}"
    values["rank_key"] = f"{tier_rank}#{1 - s['risk_probability']:.3f}#{s['student_id']}"
    db.table("snaps").update_item(
        Key={"student_id": s["student_id"], "fortnight": s["fortnight"]},
        UpdateExpression="SET " + ", ".join(f"#{c} = :{c}" for c in values),
        ExpressionAttributeNames={f"#{c}": c for c in values},      # some names are reserved words
        ExpressionAttributeValues={f":{c}": v for c, v in values.items()})


def snapshots(sid):
    cols = [c for c in SNAP if c not in ("student_id", "model_version")] + ["computed_at"]
    items = db.query("snaps", KeyConditionExpression=Key("student_id").eq(sid), ConsistentRead=True)
    return [{c: r.get(c) for c in cols} for r in items]      # sorted by fortnight (the sort key)


def add_engagement(sid, title, category, outcome):
    sem = db.get("students", student_id=sid)["semester_id"]
    activity_id = f"LIVE-{sid}-{uuid.uuid4().hex[:6]}"
    k = config.LIVE_FORTNIGHT
    db.table("records").put_item(Item={
        "student_id": sid, "record_key": f"ENG#{k:02d}#{activity_id}", "activity_id": activity_id,
        "semester_id": sem, "fortnight": k, "activity_title": title, "category": category,
        "outcome": outcome, "engagement_points": 2 if outcome == "Won" else 1, "source": "live"})
