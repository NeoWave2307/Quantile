"""compute_snapshot(): the single calculation both roles use. It calls the pipeline's own functions."""
import json
import sys

import joblib
import numpy as np
import pandas as pd

from .. import config
from . import data_access as da

sys.path.insert(0, str(config.PIPELINE_DIR))
import early_warning_pipeline as P  # noqa: E402

SCHEMA = json.loads(config.SCHEMA_PATH.read_text())
BUNDLE = joblib.load(config.MODEL_PATH)          # only load model files you built yourself
MODEL, FEATS = BUNDLE["model"], BUNDLE["features"]
K = config.LIVE_FORTNIGHT
if SCHEMA["next_fortnight"] != K:
    raise RuntimeError(f"live_schema.json is for fortnight {SCHEMA['next_fortnight']}, expected {K}")


def _num(v, nd=None):
    if v is None or (isinstance(v, float) and np.isnan(v)):
        return None
    v = v.item() if hasattr(v, "item") else v
    return round(v, nd) if nd is not None and isinstance(v, float) else v


def missing_inputs(att, ass):
    gaps = [] if (att.fortnight == K).any() else ["attendance"]
    have = {tuple(p) for p in ass.loc[ass.fortnight == K, ["subject_id", "assessment_type"]].values}
    return gaps + [f"{s} {t}" for s, t in SCHEMA["expected"] if (s, t) not in have]


def _strengths(eng, sid):
    if eng.empty:
        return {"academic": None, "creative": None, "sports": None, "strongest": "No data"}
    t = P.strengths(eng, pd.Index([sid]), K).iloc[0]
    return {"academic": _num(t["Academic"]), "creative": _num(t["Creative"]),
            "sports": _num(t["Sports"]), "strongest": t["strongest"]}


def compute_snapshot(sid, save=True):
    att, ass, eng = da.history(sid)
    f = P.features(att, ass, K)
    cannot = P.unreachable(ass, K)
    x = f[FEATS]
    prob = MODEL.predict_proba(x)[:, 1]
    contrib = MODEL[:-1].transform(x) * P.reason_coef(MODEL[-1].coef_[0])
    tier = P.assign_tiers(f, prob, cannot)
    gaps = missing_inputs(att, ass)
    row = f.iloc[0]

    s = ass[ass.fortnight <= K]
    spread = s.groupby("subject_id").percentage.mean().std()
    mids = s[s.assessment_type.isin(["Mid-1", "Mid-2"])].pivot_table(
        index="student_id", columns="assessment_type", values="percentage")
    mid_change = (mids["Mid-2"].iloc[0] - mids["Mid-1"].iloc[0]) if {"Mid-1", "Mid-2"} <= set(mids.columns) else None

    snap = {"student_id": sid, "fortnight": K,
            **{c: _num(row[c], 1) for c in ["att", "att_recent", "att_slope", "att_std", "score", "score_min"]},
            "missed": int(row["missed"]),
            "risk_probability": round(float(prob[0]), 3),
            "tier": str(tier[0]),
            "reasons": "" if tier[0] == "On track" else P.explain(row, contrib[0], cannot, sid),
            "method": "model + rules",
            "status": "provisional" if gaps else "final",
            "missing_inputs": ", ".join(gaps),
            "subject_spread": _num(spread, 1), "mid_change": _num(mid_change, 1),
            **_strengths(eng, sid), "model_version": config.MODEL_VERSION}
    if save:
        da.save_snapshot(snap)
    return snap
