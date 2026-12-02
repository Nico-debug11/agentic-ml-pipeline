#!/usr/bin/env python3
"""diagnosis.py — diagnosis[u]: robustness + methodology check + SHAP interpretation.

`model.methodology.md` § diagnosis / Procedure step 4. Reads the model-agent
artifacts and:
  1. **Methodology checks (leak-free):** creator overlap train∩test == 0;
     the within-industry bounds are keyed exactly to the train industries (a necessary
     condition for train-only fitting, checked; the encoder is fit on train by construction); the target's sibling KPIs + components
     (every R7 col, by role) are **absent** from the feature set. A failed leak check
     is a STRUCTURAL break → exit non-zero (the gate/emitter must not pass it).
  2. **Robustness:** Train / CV / Test QWK gap (+ overfit flag) and the per-industry
     QWK / accuracy breakdown (sparse industries flagged).
  3. **Response bootstrap per-industry:** N_boot resamples of TRAIN creators (with
     replacement, stratified by industry × follower-tier; R3 absent → reduces to
     industry-only); per resample the K-1 classifiers are REFIT (best_params, seed =
     boot index; encoder/bounds/labels fixed from train — the CI captures model
     variability), TreeSHAP on ALL rows (train+test), OHE→original aggregated (sum)
     per observation; per (industry, feature) the RESPONSE statistic — flag x∈{0,1}:
     Δ = mean(φ|x=1) − mean(φ|x=0) (min per-group support); continuous: corr(x, φ)
     (≥10 valid, sd>0). The R8-industry column is excluded (context, not a lever);
     positioning (the sector's mean signed SHAP) is deliberately NOT computed — it
     describes where the sector sits, not what a lever does, and has no consumer.
     Report mean, 95% CI, %positive, significance (CI excludes 0), sign-stability
     (≥ threshold), direction, stat (delta|corr), coverage. Emits the machine-
     readable `shap_by_industry` block MODEL_context §3 (and BA) gate on — NOT prose.
  4. **Variable importance (model composition):** (a) GLOBAL per unit — impurity
     F&H-max (max feature_importances_ across the K-1 RFs, OHE→original max — the
     SAME aggregation model-agent's top-N selection used) + **permutation importance
     on the test set** (metric = quadratic-weighted kappa, fixed n_repeats + seed →
     mean±std QWK-drop; practically significant when mean − 2σ > 0); (b) PER
     INDUSTRY — mean |SHAP| with bootstrap CI, collected from the SAME creator
     resamples as point 3 (no extra cost, coherent significance). Emits the
     machine-readable `variable_importance` block (selected_features + global +
     by_industry) MODEL_context §3 and BA gate on.
  5. Plots (confusion matrix, per-industry QWK, SHAP-CI, variable-importance global
     + per-industry) + `MODEL_diag_<unit>.md`.

`shap` is a hard prerequisite (the signed per-driver block cannot be produced by a
magnitude-only fallback). N_boot, sign-stability, overfit + sparse thresholds,
perm_repeats and the response min-support / min-cov are tuned, **logged** choices.
Resolved BY ROLE; no hard-coded column names.

Usage:
  python diagnosis.py --unit-json <one unit> --models <.../models/<unit>> \
    --prep-context <PREP_context.md> --out-plots <.../plots/<unit>> \
    --out-diag <.../MODEL_diag_<unit>.md> --decision-log <decision_log_MODEL.jsonl> \
    [--n-boot 50] [--sign-stability 0.70] [--overfit-threshold 0.5] [--sparse-n 0] \
    [--perm-repeats 20] [--min-support 5] [--min-cov 30] [--seed 42]
"""
import argparse
import json
import sys
from pathlib import Path

try:
    import numpy as np
    import pandas as pd
    import joblib
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from sklearn.metrics import confusion_matrix, cohen_kappa_score
except ImportError as e:
    sys.exit(f"ERROR: scikit-learn/pandas/numpy/joblib/matplotlib required. Missing: {e}")
try:
    import shap
except ImportError:
    sys.exit("ERROR (fail-and-diagnose): the `shap` library is a prerequisite for diagnosis "
             "(the signed shap_by_industry block BA gates on cannot be produced without it).")

sys.path.insert(0, str(Path(__file__).resolve().parent))
from model_common import load_prep_context, cols_for_role_prefix, log_decision, utc_now_iso
from frank_hall import transform_block, fhrf_predict, fhrf_fit


def _split(frame, cat, num):
    Xn = frame[num].apply(pd.to_numeric, errors="coerce").fillna(0).values if num else np.empty((len(frame), 0))
    Xc = frame[cat].fillna("missing").astype(str) if cat else frame.iloc[:, :0]
    return Xn, Xc


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--unit-json", required=True)
    ap.add_argument("--models", required=True)
    ap.add_argument("--prep-context", required=True)
    ap.add_argument("--out-plots", required=True)
    ap.add_argument("--out-diag", required=True)
    ap.add_argument("--decision-log", required=True)
    ap.add_argument("--n-boot", type=int, default=50)
    ap.add_argument("--sign-stability", type=float, default=0.70)
    ap.add_argument("--overfit-threshold", type=float, default=0.5)
    ap.add_argument("--sparse-n", type=int, default=0, help="0 → auto (max(20, K*10))")
    ap.add_argument("--perm-repeats", type=int, default=20,
                    help="permutation-importance repeats per feature (test set, QWK metric)")
    ap.add_argument("--min-support", type=int, default=5,
                    help="response (flag): min rows per group (x=0 / x=1) within the industry")
    ap.add_argument("--min-cov", type=int, default=30,
                    help="min valid bootstrap runs for a (industry, driver) response row")
    ap.add_argument("--seed", type=int, default=42)
    args = ap.parse_args()

    unit = json.loads(Path(args.unit_json).read_text())
    uid = unit["id"]
    wk = f"diagnosis-{uid}"
    M = Path(args.models)
    Path(args.out_plots).mkdir(parents=True, exist_ok=True)
    role_map, _ = load_prep_context(args.prep_context)

    clfs = joblib.load(M / "classifiers.joblib")
    enc = joblib.load(M / "encoder.joblib") if (M / "encoder.joblib").exists() else None
    sf = joblib.load(M / "selected_features.joblib")
    ev = joblib.load(M / "eval_data.joblib")
    K = sf["K"]; sel_cat, sel_num = sf["sel_cat"], sf["sel_num"]
    ohe_map = sf["ohe_map"]
    Xte_sel = pd.read_parquet(M / "X_test_sel.parquet")
    if not (M / "X_train_sel.parquet").exists() or "follower_tier_train" not in ev:
        log_decision(args.decision_log, "fail_and_diagnose",
                     {"unit": uid, "reason": "models/<unit> artifacts predate the response contract "
                      "(missing X_train_sel.parquet / follower_tier_train in eval_data) — "
                      "re-run model-agent (RESUME_FROM=MODEL)"}, wk)
        sys.exit(f"FAIL (structural): artifacts predate the response contract for {uid} — re-run model-agent.")
    Xtr_sel = pd.read_parquet(M / "X_train_sel.parquet")
    best_params = joblib.load(M / "best_params.joblib")

    y_test = np.array(ev["y_test_labels"]); y_test_pred = np.array(ev["y_test_pred"])
    creators_train = list(ev["creators_train"]); creators_test = np.array(ev["creators_test"])
    industry_test = np.array(ev["industry_test"])
    creators_train_rows = np.array([str(c) for c in ev["creators_train"]])
    industry_train = np.array(ev["industry_train"])
    follower_tier_train = np.asarray(ev["follower_tier_train"])
    y_train_labels = np.asarray(ev["y_train_labels"], dtype=int)
    train_qwk, cv_qwk, test_qwk = ev["train_qwk"], ev["cv_qwk"], ev["test_qwk"]
    train_acc, test_acc = ev["train_acc"], ev["test_acc"]
    # A — split-robust generalization metric (model-agent repeated holdout). Fallback to the
    # canonical single split if an older artifact has no robust block.
    robust = ev.get("robust") or {
        "n_splits": 1, "seeds": [42], "train_qwk_mean": train_qwk, "train_qwk_sd": 0.0,
        "cv_qwk_mean": cv_qwk, "cv_qwk_sd": 0.0, "test_qwk_mean": test_qwk, "test_qwk_sd": 0.0,
        "test_qwk_min": test_qwk, "test_qwk_max": test_qwk, "test_qwk_values": [round(test_qwk, 4)],
        "train_cv_gap_mean": round(train_qwk - cv_qwk, 4)}
    per_industry = ev["per_industry_metrics"]
    industries = sorted(per_industry.keys())

    # ── 1. methodology checks (by role) ─────────────────────────────────────────
    overlap = set(map(str, creators_train)) & set(map(str, creators_test.tolist()))
    overlap_ok = len(overlap) == 0
    train_bounds = joblib.load(M / "train_bounds.joblib")
    # compute_industry_bounds keys the bounds by the industries of the rows it was given: bounds
    # fitted on the train rows carry exactly the train industries. A key from outside the train set
    # (e.g. an industry present only in test) proves they were fitted on more than train. This is a
    # necessary condition, not a proof: when train and test share every industry it cannot tell.
    bounds_ok = len(train_bounds) > 0 and \
        set(map(str, train_bounds.keys())) == set(map(str, industry_train.tolist()))
    all_r7 = cols_for_role_prefix(role_map, "R7")     # every KPI by role (siblings + components)
    leak_cols = [c for c in all_r7 if c in sf["selected"]]
    sibling_ok = len(leak_cols) == 0
    methodology_ok = overlap_ok and bounds_ok and sibling_ok
    log_decision(args.decision_log, "methodology_checks",
                 {"unit": uid, "creator_overlap": len(overlap), "overlap_ok": overlap_ok,
                  "bounds_train_only_ok": bounds_ok, "r7_cols_checked": all_r7,
                  "leak_cols_in_features": leak_cols, "sibling_ok": sibling_ok,
                  "methodology_ok": methodology_ok}, wk)
    if not overlap_ok:
        sys.exit(f"FAIL (structural): creator overlap train∩test = {len(overlap)} for {uid}")
    if not sibling_ok:
        sys.exit(f"FAIL (structural): R7 KPI leakage in features {leak_cols} for {uid}")

    # ── 2. robustness ───────────────────────────────────────────────────────────
    train_cv_gap = train_qwk - cv_qwk; train_test_gap = train_qwk - test_qwk; cv_test_gap = abs(cv_qwk - test_qwk)
    # D1: "severe overfit" = Train−CV gap ≥ threshold. Use the ROBUST gap (mean over R splits) so
    # the flag is not itself a single-split artifact (coherent with BA, which reads the same robust gap).
    robust_gap = robust["train_cv_gap_mean"]
    severe_overfit = robust_gap >= args.overfit_threshold
    sparse_n = args.sparse_n or max(20, K * 10)
    sparse = {i: per_industry[i]["n"] for i in industries if per_industry[i]["n"] < sparse_n}
    log_decision(args.decision_log, "robustness",
                 {"unit": uid, "train_qwk": train_qwk, "cv_qwk": cv_qwk, "test_qwk": test_qwk,
                  "robust_test_qwk_mean": round(robust["test_qwk_mean"], 4),
                  "robust_test_qwk_sd": round(robust["test_qwk_sd"], 4),
                  "robust_train_cv_gap": robust_gap, "robust_n_splits": robust["n_splits"],
                  "train_cv_gap": round(train_cv_gap, 4), "train_test_gap": round(train_test_gap, 4),
                  "cv_test_gap": round(cv_test_gap, 4), "overfit_threshold": args.overfit_threshold,
                  "severe_overfit": severe_overfit, "sparse_n_threshold": sparse_n,
                  "sparse_industries": sparse}, wk)

    # ── 3. Response bootstrap per-industry (refit-per-resample, train+test rows) ─
    X_all_sel = pd.concat([Xtr_sel, Xte_sel], ignore_index=True)
    industry_all = np.concatenate([industry_train, industry_test])
    Xn_a, Xc_a = _split(X_all_sel, sel_cat, sel_num)
    X_all_ohe = transform_block(enc, Xn_a, Xc_a) if enc is not None else np.asarray(Xn_a, dtype=float)
    X_tr_ohe = X_all_ohe[:len(Xtr_sel)]
    ohe_names = (sf["ohe_names"])

    # ── 3.0 Variable importance — GLOBAL (model composition) ───────────────────
    # (a) impurity F&H-max: max feature_importances_ across the K-1 RFs, then OHE→original
    #     by max — the SAME aggregation model-agent's top-N selection used (coherent ranking).
    imp_ohe = np.zeros(len(ohe_names))
    for slot in clfs:
        if slot[0] == "model":
            imp_ohe = np.maximum(imp_ohe, slot[1].feature_importances_)
    impurity_orig = {}
    for name, v in zip(ohe_names, imp_ohe):
        oc = ohe_map.get(name, name)
        impurity_orig[oc] = max(impurity_orig.get(oc, 0.0), float(v))
    # (b) permutation importance on TEST: shuffle one ORIGINAL column, re-encode with the
    #     train-fit encoder, fhrf-predict, QWK drop vs the unpermuted baseline. Dedicated
    #     rng stream (seed+1) so the SHAP-bootstrap draws below stay byte-stable vs prior runs.
    rng_perm = np.random.RandomState(args.seed + 1)
    base_qwk = float(cohen_kappa_score(y_test, y_test_pred, weights="quadratic"))
    vi_global = []
    for feat in sf["selected"]:
        drops = []
        for _ in range(args.perm_repeats):
            Xp = Xte_sel.copy()
            Xp[feat] = rng_perm.permutation(Xp[feat].values)
            Xn_p, Xc_p = _split(Xp, sel_cat, sel_num)
            Xohe_p = transform_block(enc, Xn_p, Xc_p) if enc is not None else np.asarray(Xn_p, dtype=float)
            q = cohen_kappa_score(y_test, fhrf_predict(clfs, Xohe_p, K), weights="quadratic")
            drops.append(base_qwk - (0.0 if np.isnan(q) else float(q)))
        d = np.array(drops)
        mean_d, std_d = float(np.mean(d)), float(np.std(d))
        vi_global.append({"feature": feat,
                          "perm_qwk_drop_mean": round(mean_d, 6),
                          "perm_qwk_drop_std": round(std_d, 6),
                          "perm_significant": bool(mean_d - 2 * std_d > 0),
                          "impurity_fhmax": round(impurity_orig.get(feat, 0.0), 6)})
    vi_global.sort(key=lambda r: r["perm_qwk_drop_mean"], reverse=True)
    log_decision(args.decision_log, "variable_importance_global",
                 {"unit": uid, "method": "impurity F&H-max (OHE→original max) + permutation on test "
                                         f"(QWK drop, n_repeats={args.perm_repeats}, seed={args.seed + 1})",
                  "baseline_test_qwk": round(base_qwk, 4), "n_features": len(vi_global),
                  "top3": [{"feature": r["feature"], "perm_qwk_drop_mean": r["perm_qwk_drop_mean"],
                            "perm_significant": r["perm_significant"]} for r in vi_global[:3]]}, wk)
    # follower-tier per train row (R3 tertile from model-agent; all-zeros when R3 absent →
    # the industry×tier resample below degenerates to industry-only, matching model-agent's logged fallback)
    strat_axis = ("industry × follower-tier" if len(np.unique(follower_tier_train)) > 1
                  else "industry-only (follower-tier degenerate — R3 absent/constant)")
    log_decision(args.decision_log, "tuned_parameter",
                 {"unit": uid, "name": "response_min_support", "value": args.min_support,
                  "rationale": "flag response Δ=φ(1)−φ(0) needs both groups populated within the industry"}, wk)
    log_decision(args.decision_log, "tuned_parameter",
                 {"unit": uid, "name": "response_min_cov", "value": args.min_cov,
                  "rationale": "a (industry, driver) response row must rest on enough valid bootstrap runs"}, wk)
    log_decision(args.decision_log, "shap_params",
                 {"unit": uid, "n_boot": args.n_boot, "sign_stability_threshold": args.sign_stability,
                  "stratification": strat_axis,
                  "method": f"RESPONSE bootstrap: resample TRAIN creators (replace) stratified by {strat_axis}, "
                            "REFIT the K-1 RF classifiers per resample (best_params, seed = boot index; "
                            "encoder/bounds/labels fixed from train), TreeSHAP on train+test rows, "
                            "OHE→original aggregated (sum) per observation; response = Δφ(x=1)−φ(x=0) "
                            "for flags / corr(x, φ) for continuous; R8-industry excluded (not a lever)",
                  "min_support": args.min_support, "min_cov": args.min_cov,
                  "k_minus_1": K - 1}, wk)

    # creator cells for the stratified TRAIN resample (creator → its first industry×tier)
    cre_first = {}
    for c, i, t in zip(creators_train_rows, industry_train, follower_tier_train):
        cre_first.setdefault(c, (str(i), int(t)))
    cells_train = {}
    for c, cell in cre_first.items():
        cells_train.setdefault(cell, []).append(c)
    rows_of = {c: np.where(creators_train_rows == c)[0] for c in cre_first}

    # per-(industry, feature) response eligibility — x is fixed across boots, so the
    # flag/continuous kind + support are dataset constants (excluded cells are logged)
    feats_sel = list(sf["selected"])
    fidx = {f: k for k, f in enumerate(feats_sel)}
    cols_per_feat = {f: np.array([j for j, n in enumerate(ohe_names) if ohe_map.get(n, n) == f], dtype=int)
                     for f in feats_sel}
    industry_role_col = sf["industry_col"]
    resp_industries = sorted(str(i) for i in np.unique(industry_all))
    industry_all_str = industry_all.astype(str)
    cells_resp = {}        # (industry, feature) → {stat, idx (rows in X_all), x}
    excluded_support = []
    for ind in resp_industries:
        ridx = np.where(industry_all_str == ind)[0]
        for f in feats_sel:
            if f == industry_role_col:
                continue   # the R8-industry axis is context, not a lever → no response
            x = pd.to_numeric(X_all_sel[f], errors="coerce").values.astype(float)[ridx]
            ok = ~np.isnan(x)
            xo = x[ok]
            if xo.size == 0:
                excluded_support.append({"industry": ind, "driver": f, "reason": "no numeric x (categorical/empty)"})
                continue
            if set(np.unique(xo).tolist()) <= {0.0, 1.0}:
                n1, n0 = int((xo == 1).sum()), int((xo == 0).sum())
                if min(n1, n0) >= args.min_support:
                    cells_resp[(ind, f)] = {"stat": "delta", "idx": ridx[ok], "x": xo}
                else:
                    excluded_support.append({"industry": ind, "driver": f, "reason": "flag support",
                                             "n1": n1, "n0": n0, "min_support": args.min_support})
            elif xo.size >= 10 and float(np.std(xo)) > 0:
                cells_resp[(ind, f)] = {"stat": "corr", "idx": ridx[ok], "x": xo}
            else:
                excluded_support.append({"industry": ind, "driver": f, "reason": "continuous support",
                                         "n_valid": int(xo.size)})

    collector = {}       # industry → feature → [per-boot response]
    collector_abs = {}   # industry → feature → [per-boot per-industry mean |SHAP|] (per-industry VI)
    n_degenerate_boots = 0
    for b in range(args.n_boot):
        rs = np.random.RandomState(b)
        sel_creators = []
        for cell in sorted(cells_train):
            cs = cells_train[cell]
            sel_creators.extend(rs.choice(cs, size=len(cs), replace=True).tolist())
        idx_tr = np.concatenate([rows_of[c] for c in sel_creators])
        clfs_b = fhrf_fit(X_tr_ohe[idx_tr], y_train_labels[idx_tr], K, best_params, random_state=b)
        model_clfs_b = [p for (k, p) in clfs_b if k == "model"]
        if not model_clfs_b:
            n_degenerate_boots += 1
            continue
        acc = np.zeros_like(X_all_ohe, dtype=float)
        for clf in model_clfs_b:
            sv = shap.TreeExplainer(clf).shap_values(X_all_ohe, check_additivity=False)
            if isinstance(sv, list):
                sv = sv[1] if len(sv) > 1 else sv[0]
            elif isinstance(sv, np.ndarray) and sv.ndim == 3:
                sv = sv[:, :, 1]
            acc += np.asarray(sv)
        acc /= len(model_clfs_b)
        phi = np.zeros((X_all_ohe.shape[0], len(feats_sel)))
        for k, f in enumerate(feats_sel):
            if cols_per_feat[f].size:
                phi[:, k] = acc[:, cols_per_feat[f]].sum(axis=1)
        for (ind, f), cell in cells_resp.items():
            ph = phi[cell["idx"], fidx[f]]
            if cell["stat"] == "delta":
                v = float(ph[cell["x"] == 1].mean() - ph[cell["x"] == 0].mean())
            else:
                v = float(np.corrcoef(cell["x"], ph)[0, 1]) if float(np.std(ph)) > 0 else np.nan
            collector.setdefault(ind, {}).setdefault(f, []).append(v)
        for ind in resp_industries:
            ind_mask = industry_all_str == ind
            for k, f in enumerate(feats_sel):
                collector_abs.setdefault(ind, {}).setdefault(f, []).append(
                    float(np.mean(np.abs(phi[ind_mask, k]))))
    if n_degenerate_boots:
        log_decision(args.decision_log, "response_degenerate_boots",
                     {"unit": uid, "n_skipped": n_degenerate_boots, "n_boot": args.n_boot}, wk)

    thr = args.sign_stability
    shap_by_industry = {}
    excluded_low_cov = []
    for ind in resp_industries:
        rows = []
        for feat, vals in collector.get(ind, {}).items():
            v = np.array(vals, dtype=float)
            v = v[~np.isnan(v)]
            cov = int(v.size)
            if cov < args.min_cov:
                excluded_low_cov.append({"industry": ind, "driver": feat, "coverage": cov,
                                         "min_cov": args.min_cov})
                continue
            mean = float(np.mean(v)); ci_lo = float(np.percentile(v, 2.5)); ci_hi = float(np.percentile(v, 97.5))
            pct_pos = float(np.mean(v > 0))
            rows.append({"driver": feat, "mean": round(mean, 6), "ci_low": round(ci_lo, 6),
                         "ci_high": round(ci_hi, 6), "pct_positive": round(pct_pos, 4),
                         "significant": bool(ci_lo > 0 or ci_hi < 0),
                         "sign_stable": bool(pct_pos >= thr or pct_pos <= (1 - thr)),
                         "direction": "up" if mean >= 0 else "down",
                         "stat": cells_resp[(ind, feat)]["stat"], "coverage": cov})
        rows.sort(key=lambda d: abs(d["mean"]), reverse=True)
        if rows:                       # an all-excluded industry must not emit an empty YAML key
            shap_by_industry[ind] = rows
        sig_ss = [d for d in rows if d["significant"] and d["sign_stable"]]
        log_decision(args.decision_log, "shap_industry",
                     {"unit": uid, "industry": ind, "n_drivers": len(rows),
                      "n_significant_sign_stable": len(sig_ss),
                      "top3": [{"driver": d["driver"], "mean": d["mean"], "stat": d["stat"],
                                "direction": d["direction"]} for d in sig_ss[:3]]}, wk)
    if excluded_support or excluded_low_cov:
        log_decision(args.decision_log, "response_exclusions",
                     {"unit": uid, "n_support": len(excluded_support), "n_low_cov": len(excluded_low_cov),
                      "support": excluded_support, "low_coverage": excluded_low_cov}, wk)

    # ── 3.6 Variable importance — PER INDUSTRY (mean |SHAP| with bootstrap CI) ──
    # Collected from the SAME creator resamples as the response block: zero extra
    # cost, and the per-industry importance shares the bootstrap's uncertainty model.
    vi_by_industry = {}
    for ind in resp_industries:
        rows = []
        for feat, vals in collector_abs.get(ind, {}).items():
            v = np.array(vals)
            rows.append({"driver": feat,
                         "mean_abs_shap": round(float(np.mean(v)), 6),
                         "ci_low": round(float(np.percentile(v, 2.5)), 6),
                         "ci_high": round(float(np.percentile(v, 97.5)), 6)})
        rows.sort(key=lambda d: d["mean_abs_shap"], reverse=True)
        vi_by_industry[ind] = rows
    log_decision(args.decision_log, "variable_importance_by_industry",
                 {"unit": uid, "method": f"mean |SHAP| per industry (train+test rows), bootstrap CI from the "
                                         f"same {args.n_boot} refit resamples as shap_by_industry",
                  "top1_per_industry": {ind: (vi_by_industry[ind][0]["driver"] if vi_by_industry[ind] else None)
                                        for ind in resp_industries}}, wk)

    # ── 4. plots ────────────────────────────────────────────────────────────────
    cm = confusion_matrix(y_test, y_test_pred, labels=list(range(K)))
    fig, ax = plt.subplots(figsize=(5.5, 5)); im = ax.imshow(cm, cmap="Blues")
    ax.set_title(f"Confusion (test) — {uid} K={K} QWK={test_qwk:.3f}")
    ax.set_xlabel("Predicted"); ax.set_ylabel("True"); ax.set_xticks(range(K)); ax.set_yticks(range(K))
    for i in range(K):
        for j in range(K):
            ax.text(j, i, cm[i, j], ha="center", va="center",
                    color="white" if cm[i, j] > cm.max() / 2 else "black")
    plt.tight_layout(); plt.savefig(Path(args.out_plots) / "confusion_matrix.png", dpi=130, bbox_inches="tight"); plt.close()

    fig, ax = plt.subplots(figsize=(9, 5))
    qs = [per_industry[i].get("test_qwk", 0.0) for i in industries]
    cols = ["#f4a261" if i in sparse else ("#2a9d8f" if q >= 0.4 else "#e9c46a" if q >= 0.2 else "#e76f51")
            for i, q in zip(industries, qs)]
    ax.bar(industries, qs, color=cols); ax.axhline(test_qwk, ls="--", color="#264653", label=f"Global Test QWK={test_qwk:.3f}")
    ax.axhline(0, color="black", lw=0.8); ax.set_ylabel("Test QWK"); ax.set_title(f"Per-industry Test QWK — {uid}")
    ax.legend(fontsize=8); plt.tight_layout(); plt.savefig(Path(args.out_plots) / "per_industry_qwk.png", dpi=130, bbox_inches="tight"); plt.close()

    for ind in resp_industries:
        drivers = [d for d in shap_by_industry.get(ind, []) if d["significant"] and d["sign_stable"]] \
            or shap_by_industry.get(ind, [])[:5]
        drivers = sorted(drivers, key=lambda d: abs(d["mean"]), reverse=True)[:5]
        if not drivers:
            continue
        fig, ax = plt.subplots(figsize=(6, 3.6))
        names = [f"{d['driver']} ({d['stat']})" for d in drivers]; means = [d["mean"] for d in drivers]
        xerr = [[m - d["ci_low"] for m, d in zip(means, drivers)], [d["ci_high"] - m for m, d in zip(means, drivers)]]
        ax.barh(names, means, xerr=xerr, color=["#2a9d8f" if m >= 0 else "#e76f51" for m in means],
                error_kw={"ecolor": "#264653", "capsize": 3}, height=0.6)
        ax.axvline(0, color="black", lw=0.8); ax.set_title(f"Response CI — {uid} / {ind}", fontsize=10)
        ax.set_xlabel("Response (Δφ flag / corr continuous)"); plt.tight_layout()
        safe = "".join(ch if ch.isalnum() else "_" for ch in str(ind))
        plt.savefig(Path(args.out_plots) / f"04_shap_ci_{safe}.png", dpi=130, bbox_inches="tight"); plt.close()

    # variable importance — global (two panels: permutation QWK-drop ± std | impurity F&H-max)
    vg = vi_global[::-1]                                   # barh draws bottom-up → reverse for top-first
    fig, (axL, axR) = plt.subplots(1, 2, figsize=(10.5, max(3.2, 0.42 * len(vg) + 1.2)))
    names = [r["feature"] for r in vg]
    axL.barh(names, [r["perm_qwk_drop_mean"] for r in vg],
             xerr=[r["perm_qwk_drop_std"] for r in vg],
             color=["#2a9d8f" if r["perm_significant"] else "#e9c46a" for r in vg],
             error_kw={"ecolor": "#264653", "capsize": 3}, height=0.62)
    axL.axvline(0, color="black", lw=0.8)
    axL.set_title(f"Permutation importance (test) — {uid}", fontsize=10)
    axL.set_xlabel("QWK drop when shuffled (mean ± sd)")
    axR.barh(names, [r["impurity_fhmax"] for r in vg], color="#264653", height=0.62)
    axR.set_title("Impurity importance (F&H-max)", fontsize=10)
    axR.set_xlabel("Max impurity importance across thresholds")
    axR.set_yticklabels([])
    plt.tight_layout()
    plt.savefig(Path(args.out_plots) / "05_variable_importance_global.png", dpi=130, bbox_inches="tight"); plt.close()

    # variable importance — per industry (mean |SHAP| with bootstrap CI)
    for ind in resp_industries:
        rows = vi_by_industry.get(ind, [])[:10]
        if not rows:
            continue
        rows = rows[::-1]
        fig, ax = plt.subplots(figsize=(6, max(2.8, 0.42 * len(rows) + 1.0)))
        names = [r["driver"] for r in rows]; means = [r["mean_abs_shap"] for r in rows]
        xerr = [[m - r["ci_low"] for m, r in zip(means, rows)], [r["ci_high"] - m for m, r in zip(means, rows)]]
        ax.barh(names, means, xerr=xerr, color="#2a9d8f",
                error_kw={"ecolor": "#264653", "capsize": 3}, height=0.62)
        ax.set_title(f"Variable importance (mean |SHAP|) — {uid} / {ind}", fontsize=10)
        ax.set_xlabel("Mean |SHAP| (bootstrap 95% CI)")
        plt.tight_layout()
        safe = "".join(ch if ch.isalnum() else "_" for ch in str(ind))
        plt.savefig(Path(args.out_plots) / f"06_vi_{safe}.png", dpi=130, bbox_inches="tight"); plt.close()

    # ── machine-readable shap_by_industry block (response statistics) ───────────
    yml = ["shap_by_industry:", f"  {uid}:"]
    for ind in resp_industries:
        if not shap_by_industry.get(ind):
            continue                   # all-excluded industry → no empty YAML key
        yml.append(f"    {ind}:")
        for d in shap_by_industry.get(ind, []):
            yml.append(f"      - {{driver: {d['driver']}, mean: {d['mean']:.6f}, "
                       f"ci_low: {d['ci_low']:.6f}, ci_high: {d['ci_high']:.6f}, "
                       f"pct_positive: {d['pct_positive']:.4f}, significant: {str(d['significant']).lower()}, "
                       f"sign_stable: {str(d['sign_stable']).lower()}, direction: {d['direction']}, "
                       f"stat: {d['stat']}, coverage: {d['coverage']}}}")
    shap_yaml = "\n".join(yml)

    # ── machine-readable variable_importance block ──────────────────────────────
    yml = ["variable_importance:", f"  {uid}:"]
    yml.append("    selected_features: [" + ", ".join(sf["selected"]) + "]")
    yml.append("    global:")
    for r in vi_global:
        yml.append(f"      - {{feature: {r['feature']}, perm_qwk_drop_mean: {r['perm_qwk_drop_mean']:.6f}, "
                   f"perm_qwk_drop_std: {r['perm_qwk_drop_std']:.6f}, "
                   f"perm_significant: {str(r['perm_significant']).lower()}, "
                   f"impurity_fhmax: {r['impurity_fhmax']:.6f}}}")
    yml.append("    by_industry:")
    for ind in resp_industries:
        yml.append(f"      {ind}:")
        for r in vi_by_industry.get(ind, []):
            yml.append(f"        - {{driver: {r['driver']}, mean_abs_shap: {r['mean_abs_shap']:.6f}, "
                       f"ci_low: {r['ci_low']:.6f}, ci_high: {r['ci_high']:.6f}}}")
    yml.append(f"    params: {{perm_repeats: {args.perm_repeats}, perm_metric: quadratic_kappa, "
               f"perm_seed: {args.seed + 1}, n_boot: {args.n_boot}}}")
    vi_yaml = "\n".join(yml)

    # ── interpretation prose ────────────────────────────────────────────────────
    STAT_LBL = {"delta": "Δφ(1−0)", "corr": "corr(x,φ)"}
    def interp():
        out = []
        for ind in resp_industries:
            sig = [d for d in shap_by_industry.get(ind, []) if d["significant"] and d["sign_stable"]]
            pin = per_industry.get(ind, {})
            n = pin.get("n", 0); q = pin.get("test_qwk", float("nan"))
            tag = "  ⚠ sparse — interpret with caution" if ind in sparse else ""
            out.append(f"**{ind}** (n_test={n}, QWK={q:.3f}){tag}")
            if sig:
                for d in sig[:5]:
                    out.append(f"  - `{d['driver']}` ({d['direction']}, {STAT_LBL[d['stat']]}) "
                               f"response={d['mean']:.4f}, 95% CI=[{d['ci_low']:.4f}, {d['ci_high']:.4f}], "
                               f"pct_pos={d['pct_positive']:.0%}, cov={d['coverage']}/{args.n_boot}")
            else:
                out.append("  - No significant + sign-stable response drivers "
                           "(CI includes 0 / sign unstable / insufficient support)")
            out.append("")
        return "\n".join(out)

    ind_rows = "".join(
        f"| {i}{' [sparse]' if i in sparse else ''} | {per_industry[i]['n']} | "
        + (f"{per_industry[i]['test_qwk']:.4f} | {per_industry[i]['test_acc']:.4f} |\n"
           if 'test_qwk' in per_industry[i] else "sparse | sparse |\n")
        for i in industries)
    overfit_note = (f"**Severe overfitting flagged** (robust Train−CV gap = {robust_gap:.3f} ≥ {args.overfit_threshold}). "
                    f"Robust Test QWK={robust['test_qwk_mean']:.3f}±{robust['test_qwk_sd']:.3f} is the reliable measure; "
                    f"the high Train QWK is inflated."
                    if severe_overfit else f"Robust Train−CV gap = {robust_gap:.3f} — within range.")

    Path(args.out_diag).parent.mkdir(parents=True, exist_ok=True)
    Path(args.out_diag).write_text(f"""---
unit: {uid}
track: {unit['track']}
platform_segment: {unit['platform_segment']}
model_family: {unit['family']}
generated: {utc_now_iso()}
methodology_ok: {str(methodology_ok).lower()}
---

# MODEL_diag_{uid}

> Diagnosis worker output (model.methodology § diagnosis). Robustness + methodology check
> + SHAP bootstrap. Transient handoff to model-summary (folded into MODEL_context.md).

## 1. Methodology checks (leak-free assertions)

| Check | Result | Detail |
|-------|--------|--------|
| Creator overlap train∩test == 0 | {'PASS' if overlap_ok else 'FAIL'} | train creators: {len(set(map(str,creators_train)))}, test creators: {len(set(creators_test.tolist()))}, overlap: {len(overlap)} |
| Quantile bounds keyed to the train industries only (encoder fit on train by construction) | {'PASS' if bounds_ok else 'FAIL'} | bounds keys: {sorted(map(str, train_bounds.keys()))}; train industries: {sorted(set(map(str, industry_train.tolist())))}; encoder fit in-fold + on full train |
| Sibling KPI (R7) exclusion from features | {'PASS' if sibling_ok else 'FAIL'} | R7 cols by role: {all_r7}; found in features: {leak_cols if leak_cols else 'none'} |

**Overall methodology_ok:** `{methodology_ok}`

Target (by sub-role): numerator `{sf['numerator_col']}` ({sf['numerator_role']}) ÷ denominator `{sf['denominator_col']}` ({sf['denominator_role']}); grouping key R2; within-industry key R8-industry=`{sf['industry_col']}`.

## 2. Robustness — QWK gap

**Split-robust generalization (A — {robust['n_splits']} repeated leak-free holdout splits):**

| Metric (robust mean ± sd) | Value |
|--------|-------|
| **Test QWK** | **{robust['test_qwk_mean']:.4f} ± {robust['test_qwk_sd']:.4f}** (range [{robust['test_qwk_min']:.4f}, {robust['test_qwk_max']:.4f}]) |
| Train QWK | {robust['train_qwk_mean']:.4f} ± {robust['train_qwk_sd']:.4f} |
| CV QWK | {robust['cv_qwk_mean']:.4f} ± {robust['cv_qwk_sd']:.4f} |
| Train − CV gap | {robust_gap:.4f} |

Per-seed Test QWK: {robust['test_qwk_values']}. This is the honest, reproducible generalization measure
(a single creator-grouped split is a lottery on small segments).

**Canonical-seed split (the shipped artifact — SHAP/VI below run on this fitted model):**

| Metric | Value |
|--------|-------|
| Train QWK | {train_qwk:.4f} |
| CV QWK | {cv_qwk:.4f} |
| Test QWK | {test_qwk:.4f} |
| Train Acc | {train_acc:.4f} |
| Test Acc | {test_acc:.4f} |
| Train − Test gap | {train_test_gap:.4f} |

{overfit_note}

### Per-industry test performance

| Industry | N (test) | Test QWK | Test Acc |
|----------|----------|----------|----------|
{ind_rows}
Sparse (N_test < {sparse_n}): {', '.join(f'{i} (N={n})' for i, n in sparse.items()) if sparse else 'none'}.

## 3. Response bootstrap (SHAP) — per-industry interpretation

Response bootstrap: N_boot={args.n_boot} resamples of TRAIN creators (with replacement, stratified {strat_axis}); per resample the K−1 classifiers are REFIT (best_params, seed = boot index; encoder/bounds/labels fixed from train), TreeSHAP on train+test rows, OHE→feature aggregated (sum) per observation. Per (industry, driver) the RESPONSE statistic — the within-sector lever effect: flag → Δφ(x=1)−φ(x=0) (min support {args.min_support}/group); continuous → corr(x, φ) (≥10 valid). The R8-industry column is excluded (context, not a lever); the sector's mean signed SHAP (positioning) is deliberately not computed. Sign-stability threshold: {thr} (pct_positive ≥ {thr} or ≤ {1-thr:.2f}); significant = 95% CI excludes 0; rows with < {args.min_cov} valid runs are excluded and logged.

{interp()}

### Machine-readable SHAP block (for model-summary → MODEL_context §3)

```yaml
{shap_yaml}
```

## 4. Variable importance — model composition

The model uses **{len(sf['selected'])} features**: {', '.join('`' + f + '`' for f in sf['selected'])}.

Global importance (what the model relies on overall) — permutation on the **test set** (QWK drop when
the feature is shuffled, mean ± sd over {args.perm_repeats} repeats; practically significant when
mean − 2·sd > 0) next to the impurity F&H-max ranking used by the feature selection:

| Feature | Perm. QWK-drop (mean ± sd) | Perm. significant | Impurity (F&H-max) |
|---------|----------------------------|-------------------|--------------------|
{chr(10).join(f"| {r['feature']} | {r['perm_qwk_drop_mean']:.4f} ± {r['perm_qwk_drop_std']:.4f} | {'yes' if r['perm_significant'] else 'no'} | {r['impurity_fhmax']:.4f} |" for r in vi_global)}

Per-industry importance = mean |SHAP| with bootstrap 95% CI (same creator resamples as §3) —
numbers in the machine block below, charts in `06_vi_<industry>.png`.

### Machine-readable variable-importance block (for model-summary → MODEL_context §3)

```yaml
{vi_yaml}
```

## 5. Plots produced

| Plot | Path |
|------|------|
| Confusion matrix (test) | `{Path(args.out_plots)}/confusion_matrix.png` |
| Per-industry QWK | `{Path(args.out_plots)}/per_industry_qwk.png` |
| SHAP-CI per industry | `{Path(args.out_plots)}/04_shap_ci_<industry>.png` |
| Variable importance — global | `{Path(args.out_plots)}/05_variable_importance_global.png` |
| Variable importance — per industry | `{Path(args.out_plots)}/06_vi_<industry>.png` |

## 6. Tuned parameters
| Parameter | Value |
|-----------|-------|
| Response N_boot (refit resamples) | {args.n_boot} |
| Response min support (flag, per group) | {args.min_support} |
| Response min coverage (valid runs) | {args.min_cov} |
| Sign-stability threshold | {thr} |
| Overfit flag threshold (Train−CV) | {args.overfit_threshold} |
| Sparse industry N threshold | {sparse_n} |
| Permutation-importance repeats | {args.perm_repeats} |
""")
    # machine-readable summary for model-summary (robust fold — no md parsing)
    (M / "diag_summary.json").write_text(json.dumps({
        "unit": uid, "methodology_ok": methodology_ok,
        "creator_overlap": len(overlap), "bounds_train_only_ok": bounds_ok,
        "sibling_ok": sibling_ok, "leak_cols": leak_cols, "r7_cols_checked": all_r7,
        "train_qwk": train_qwk, "cv_qwk": cv_qwk, "test_qwk": test_qwk,
        "train_acc": train_acc, "test_acc": test_acc,
        "robust": robust,
        "train_cv_gap": round(train_cv_gap, 4), "train_test_gap": round(train_test_gap, 4),
        "cv_test_gap": round(cv_test_gap, 4), "robust_train_cv_gap": robust_gap,
        "severe_overfit": severe_overfit,
        "overfit_threshold": args.overfit_threshold, "sparse_n_threshold": sparse_n,
        "sparse_industries": sparse, "per_industry": per_industry,
        "shap_by_industry": shap_by_industry,
        "selected_features": list(sf["selected"]),
        "variable_importance": {
            "global": vi_global,
            "by_industry": vi_by_industry,
            "params": {"perm_repeats": args.perm_repeats, "perm_metric": "quadratic_kappa",
                       "perm_seed": args.seed + 1, "n_boot": args.n_boot},
        },
        "n_boot": args.n_boot, "sign_stability": thr,
        "response_params": {"min_support": args.min_support, "min_cov": args.min_cov,
                            "refit": "per-resample (best_params, seed = boot index)",
                            "rows": "train+test", "resample": "train creators, with replacement, "
                            "stratified industry × follower-tier"},
    }, indent=2, ensure_ascii=False))

    log_decision(args.decision_log, "diagnosis_complete",
                 {"unit": uid, "methodology_ok": methodology_ok, "severe_overfit": severe_overfit,
                  "sparse_industries": list(sparse.keys()), "out_diag": args.out_diag}, wk)
    print(f"diagnosis {uid}: methodology_ok={methodology_ok} overlap={len(overlap)} "
          f"severe_overfit={severe_overfit} sparse={list(sparse.keys())} -> {args.out_diag}")


if __name__ == "__main__":
    main()
