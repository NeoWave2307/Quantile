"""Early-intervention analytics pipeline (synthetic data only).

Run:  python early_warning_pipeline.py --data-dir . --out results
Needs: pandas numpy scikit-learn joblib
"""
import argparse
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
from sklearn.impute import SimpleImputer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import average_precision_score, roc_auc_score
from sklearn.model_selection import RepeatedStratifiedKFold
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

FEATURES = ["att", "att_recent", "att_slope", "att_std", "score", "score_min"]   # "missed" is used by the tier rules only
REASONS = {"att": "cumulative attendance", "att_recent": "latest attendance",
           "att_slope": "attendance trend", "att_std": "attendance variability",
           "score": "average score", "score_min": "weakest assessment"}
MODEL_FORTNIGHTS = (4, 5, 6)   # earlier fortnights use rules only
# expected sign of each coefficient (+1: higher value means higher risk)
DIRECTION = np.array([-1, -1, -1, 1, -1, -1])
P_HIGH, P_ATTENTION = 0.60, 0.35
MIN_GROUP = 5


# ---------- 1. load and validate ----------
def load(folder):
    return tuple(pd.read_csv(Path(folder) / f"{n}.csv")
                 for n in ("attendance", "assessments", "engagement"))


def validate(att, ass, eng):
    ids = set(att.student_id)
    ns = ass.submission_status == "Not Submitted"
    checks = {
        "attendance: one row per student per fortnight":
            not att.duplicated(["student_id", "fortnight"]).any()
            and (att.groupby("student_id").fortnight.nunique() == 7).all(),
        "attendance: 456 scheduled hours per student":
            (att.groupby("student_id").scheduled_hours.sum() == 456).all(),
        "attendance: hours within range":
            att.attended_hours.between(0, att.scheduled_hours).all(),
        "attendance: percentage matches hours":
            np.allclose(att.attendance_percentage,
                        att.attended_hours / att.scheduled_hours * 100, atol=0.06),
        "assessments: 39 records per student":
            (ass.groupby("student_id").size() == 39).all(),
        "assessments: unique ids and keys":
            ass.record_id.is_unique
            and not ass.duplicated(["student_id", "subject_id", "assessment_type"]).any(),
        "assessments: marks within range":
            ((ass.marks_obtained.dropna() >= 0).all()
             and not (ass.marks_obtained > ass.maximum_marks).any()),
        "assessments: missed submissions score zero":
            (ass.loc[ns, "marks_obtained"] == 0).all(),
        "assessments: only external marks may be blank":
            ass.loc[ass.marks_obtained.isna(), "assessment_type"]
            .isin(["End-Semester", "Lab-External"]).all(),
        "engagement: unique ids, known students":
            eng.activity_id.is_unique and set(eng.student_id) <= ids,
        "engagement: points match outcome":
            (eng.engagement_points == eng.outcome.map({"Won": 2, "Participated": 1})).all(),
        "same students in attendance and assessments": ids == set(ass.student_id),
    }
    report = pd.DataFrame({"check": checks.keys(), "passed": [bool(v) for v in checks.values()]})
    return report


# ---------- 2. labels and features ----------
def subject_marks(ass):
    return ass.pivot_table(index=["student_id", "subject_id", "subject_type"],
                           columns="assessment_type", values="marks_obtained",
                           dropna=False).dropna(how="all").reset_index()


def make_labels(ass):
    """1 = ineligible or failed in at least one subject."""
    w = subject_marks(ass)
    theory = w.subject_type == "Theory"
    internal = ((w["Mid-1"] + w["Mid-2"]) / 2
                + (w["Assignment-1"] + w["Assignment-2"]) / 2 + w["Presentation"])
    w["internal"] = np.where(theory, internal, w["Lab-Internal"])
    w["external"] = np.where(theory, w["End-Semester"], w["Lab-External"])
    w["failed"] = (w.internal < 14) | ~(w.external >= 26)
    return w.groupby("student_id").failed.any().astype(int)


def features(att, ass, k):
    """Uses only records up to fortnight k. Fortnight 7 (finals) is never an input."""
    a = att[att.fortnight <= k].sort_values(["student_id", "fortnight"])
    s = ass[(ass.fortnight <= k) & ~ass.assessment_type.isin(["End-Semester", "Lab-External"])]
    g, sg = a.groupby("student_id"), s.groupby("student_id")
    f = pd.DataFrame(index=pd.Index(sorted(att.student_id.unique()), name="student_id"))
    f["att"] = g.attended_hours.sum() / g.scheduled_hours.sum() * 100
    f["att_recent"] = g.attendance_percentage.last()
    f["att_slope"] = g[["fortnight", "attendance_percentage"]].apply(
        lambda d: np.polyfit(d.fortnight, d.attendance_percentage, 1)[0] if len(d) > 1 else 0.0)
    f["att_std"] = g.attendance_percentage.std(ddof=0)
    f["score"] = sg.percentage.mean()
    f["score_min"] = sg.percentage.min()
    missed = s[s.submission_status == "Not Submitted"].groupby("student_id").size()
    f["missed"] = missed.reindex(f.index, fill_value=0)
    return f


def unreachable(ass, k):
    """Students who can no longer reach 14 internal marks in some subject."""
    s = ass[ass.fortnight <= k]
    full = subject_marks(ass)[["student_id", "subject_id", "subject_type"]]
    seen = subject_marks(s).drop(columns="subject_type")
    w = full.merge(seen, on=["student_id", "subject_id"], how="left")

    def best(col, maximum):   # unknown component = assume full marks
        return w[col].fillna(maximum) if col in w else pd.Series(maximum, index=w.index)

    theory = ((best("Mid-1", 30) + best("Mid-2", 30)) / 2
              + (best("Assignment-1", 5) + best("Assignment-2", 5)) / 2
              + best("Presentation", 5))
    possible = np.where(w.subject_type == "Theory", theory, best("Lab-Internal", 40))
    return set(w.loc[possible < 14, "student_id"])


# ---------- 3. model ----------
def new_model():
    return make_pipeline(SimpleImputer(strategy="median"), StandardScaler(),
                         LogisticRegression(C=0.5, class_weight="balanced", max_iter=2000))


def cross_validate(x, y):
    """Out-of-fold probability and reasons, averaged over 20 repeats of 5-fold CV."""
    cv = RepeatedStratifiedKFold(n_splits=5, n_repeats=20, random_state=42)
    prob = np.zeros(len(y))
    contrib = np.zeros(x.shape)
    scores = []
    for train, test in cv.split(x, y):
        m = new_model().fit(x.iloc[train], y.iloc[train])
        p = m.predict_proba(x.iloc[test])[:, 1]
        z = m[:-1].transform(x.iloc[test])
        prob[test] += p / 20
        coef = m[-1].coef_[0]
        # reasons skip features whose learned weight points the wrong way
        contrib[test] += z * np.where(coef * DIRECTION > 0, coef, 0) / 20
        truth, hit = y.iloc[test].to_numpy(), p >= 0.5
        tp = (hit & (truth == 1)).sum()
        scores.append([roc_auc_score(truth, p), average_precision_score(truth, p),
                       tp / truth.sum(), tp / max(hit.sum(), 1)])
    metrics = dict(zip(["roc_auc", "pr_auc", "recall", "precision"], np.mean(scores, axis=0).round(3)))
    return prob, contrib, metrics


# ---------- 4. tiers, strengths, reports ----------
def assign_tiers(f, prob, cannot):
    high = (f.att < 60) | f.index.isin(cannot) | (prob >= P_HIGH)
    attention = (f.att < 75) | (f.missed >= 2) | (prob >= P_ATTENTION)
    return np.select([high, attention], ["High", "Attention"], "On track")


def explain(row, contrib, cannot, sid):
    out = []
    if row.att < 75:
        out.append(f"attendance {row.att:.0f}%")
    if row.missed >= 2:
        out.append(f"{int(row.missed)} missed submissions")
    if sid in cannot:
        out.append("internal pass mark no longer reachable")
    if contrib is not None:
        top = [FEATURES[i] for i in np.argsort(contrib)[::-1][:3] if contrib[i] > 0]
        out.append("model factors: " + ", ".join(REASONS[t] for t in top))
    return "; ".join(out)


def strengths(eng, index, k):
    e = eng[eng.fortnight <= k].groupby(["student_id", "category"]).engagement_points.agg(["sum", "count"])
    table = (e["sum"] / (2 * e["count"]) * 100).unstack().reindex(index).round(1)
    table = table.reindex(columns=["Academic", "Creative", "Sports"])

    def strongest(r):
        r = r.dropna()
        return " / ".join(r[r == r.max()].index) if len(r) else "No data"

    table["strongest"] = table.apply(strongest, axis=1)
    return table


# ---------- 5. run ----------
def run(data_dir, out_dir):
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    att, ass, eng = load(data_dir)

    checks = validate(att, ass, eng)
    checks.to_csv(out / "validation_report.csv", index=False)
    if not checks.passed.all():
        raise SystemExit("Validation failed:\n" + checks[~checks.passed].to_string(index=False))

    y = make_labels(ass)
    reports, cohort, metrics, audit, coefs = [], [], [], [], []

    for k in range(1, 7):
        f = features(att, ass, k)
        yk = y.reindex(f.index)
        cannot = unreachable(ass, k)
        prob, contrib = np.full(len(f), np.nan), None

        if k in MODEL_FORTNIGHTS:
            x = f[FEATURES]
            prob, contrib, m = cross_validate(x, yk)
            final = new_model().fit(x, yk)
            joblib.dump({"model": final, "features": FEATURES}, out / f"model_f{k}.joblib")
            coefs += [{"fortnight": k, "feature": n, "coefficient": round(c, 3)}
                      for n, c in zip(FEATURES, final[-1].coef_[0])]
        else:
            m = {}

        tier = assign_tiers(f, prob, cannot)
        flagged = tier != "On track"
        tp = int((flagged & (yk == 1)).sum())
        metrics.append({"fortnight": k, "method": "model + rules" if m else "rules only", **m,
                        "tier_recall": round(tp / max(yk.sum(), 1), 3),
                        "tier_precision": round(tp / max(flagged.sum(), 1), 3),
                        "students_flagged": int(flagged.sum())})

        # error rates by attendance band (consistency check, not demographic fairness)
        band = pd.cut(f.att, [0, 75, 85, 101], right=False, labels=["<75", "75-85", "85+"])
        for name in band.cat.categories:
            sel = (band == name).to_numpy()
            pos, neg = sel & (yk == 1).to_numpy(), sel & (yk == 0).to_numpy()
            small = sel.sum() < MIN_GROUP
            audit.append({"fortnight": k, "attendance_band": name, "students": int(sel.sum()),
                          "at_risk": int(pos.sum()),
                          "recall": None if small or not pos.sum() else round(flagged[pos].mean(), 3),
                          "false_positive_rate": None if small or not neg.sum() else round(flagged[neg].mean(), 3)})

        r = f.round(1).copy()
        r.insert(0, "fortnight", k)
        r["risk_probability"] = np.round(prob, 3)
        r["tier"] = tier
        r["eligibility_status"] = "provisional" if k < 6 else "internals complete"
        r["reasons"] = [("" if t == "On track" else
                         explain(f.iloc[i], None if contrib is None else contrib[i], cannot, sid))
                        for i, (sid, t) in enumerate(zip(f.index, tier))]

        # longitudinal indicators
        s = ass[(ass.fortnight <= k) & (ass.fortnight < 7)]
        by_subject = s.groupby(["student_id", "subject_id"]).percentage.mean()
        r["subject_spread"] = by_subject.groupby("student_id").std().round(1)
        mids = s[s.assessment_type.isin(["Mid-1", "Mid-2"])].pivot_table(
            index="student_id", columns="assessment_type", values="percentage")
        r["mid_change"] = (mids["Mid-2"] - mids["Mid-1"]).round(1) if "Mid-2" in mids else np.nan
        reports.append(r.join(strengths(eng, r.index, k)))

        counts = pd.Series(tier).value_counts().reindex(["High", "Attention", "On track"], fill_value=0)
        cohort.append({"fortnight": k, **counts.to_dict(),
                       "avg_attendance": round(f.att.mean(), 1),
                       "avg_score": round(f.score.mean(), 1)})

    # subject-level cohort summary (all internal work, no student ids)
    s = ass[ass.fortnight < 7]
    subjects = s.groupby("subject_id").agg(avg_percentage=("percentage", "mean"))
    subjects["non_submission_rate"] = (s[s.submission_status != "Not Applicable"]
                                       .groupby("subject_id").submission_status
                                       .apply(lambda v: (v == "Not Submitted").mean()))

    pd.concat(reports).to_csv(out / "student_reports.csv")
    pd.DataFrame(cohort).to_csv(out / "cohort_summary.csv", index=False)
    subjects.round(3).to_csv(out / "subject_summary.csv")
    pd.DataFrame(metrics).to_csv(out / "model_metrics.csv", index=False)
    pd.DataFrame(audit).to_csv(out / "attendance_band_audit.csv", index=False)
    pd.DataFrame(coefs).to_csv(out / "model_coefficients.csv", index=False)
    (out / "responsible_use.txt").write_text(
        "Data is synthetic; results say nothing about accuracy on real students.\n"
        "Demographic fairness was NOT assessed: the data has no demographic fields.\n"
        "The attendance-band audit is a consistency check only.\n"
        "Every flag needs faculty review. Not for grading or discipline.\n"
        "student_reports.csv is pseudonymous, not anonymous: restrict access by role.\n")

    print(pd.DataFrame(metrics).to_string(index=False))
    print(pd.DataFrame(cohort).to_string(index=False))


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--data-dir", default=".")
    ap.add_argument("--out", default="results")
    args = ap.parse_args()
    run(args.data_dir, args.out)
