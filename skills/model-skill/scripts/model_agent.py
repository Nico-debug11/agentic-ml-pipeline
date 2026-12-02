#!/usr/bin/env python3
"""model_agent.py — model-agent[u]: the `fhrf` fit/judgement core (leak-free).

`model.methodology.md` § model-agent / Procedure step 3. Reads the unit's
`model_ready_<unit>.parquet` (features + `__creator__` + `__target_rate__`) and the
inherited role_map, then:
  - defines the ordinal **within-industry** target (K classes, bounds fit train-fold
    only — never on validation/test);
  - performs the **leak-free grouped split** (held-out test grouped by creator (R2),
    stratified industry (R8) × follower-tier (R3); R3 absent → industry-only + log);
  - **F&H-max feature selection** (max importance across the K-1 binary RFs, OHE→
    original, top-N + force `industry`), once on the train;
  - **GroupKFold tuning** scored by CV-QWK, encoder + within-industry bounds
    **fit-in-fold**; final fit on full train with the best config;
  - saves the fitted artifacts + `MODEL_metrics_<unit>.md` (Train/CV/Test QWK +
    per-industry breakdown). No fitted value enters the methodology.

K, top-N, the tuning grid and the test fraction are tuned, **logged** choices
(CLAUDE §7). Everything resolved BY ROLE; no hard-coded column names.

Usage:
  python model_agent.py --unit-json <one unit> --model-ready <model_ready_<unit>.parquet> \
    --prep-context <PREP_context.md> --out-models <.../models/<unit>> \
    --out-metrics <.../MODEL_metrics_<unit>.md> --decision-log <decision_log_MODEL.jsonl> \
    [--k N] [--top-n N|adaptive] [--test-frac 0.20] [--cv 5] [--grid '<json>'] [--seed 42]
"""
import argparse
import json
import sys
from pathlib import Path

try:
    import numpy as np
    import pandas as pd
    import joblib
    from sklearn.metrics import cohen_kappa_score, accuracy_score
    from sklearn.model_selection import GroupKFold, ParameterGrid
except ImportError as e:
    sys.exit(f"ERROR: scikit-learn/pandas/numpy/joblib required. Missing: {e}")

sys.path.insert(0, str(Path(__file__).resolve().parent))
from model_common import load_prep_context, cols_for_role, log_decision, utc_now_iso
from frank_hall import (compute_industry_bounds, global_quantile_bounds,
                        apply_industry_bounds, fhrf_fit, fhrf_predict,
                        fit_ohe, transform_block, ohe_feature_names, ohe_to_original)

DEFAULT_GRID = {"max_depth": [5, 10, None], "min_samples_leaf": [5, 10, 20], "n_estimators": [100]}

# A — split-robust evaluation (model.methodology § model-agent). A single creator-grouped
# train/test split is a lottery on small segments (the held-out score swings widely on segments of a few hundred rows): it
# made one segment look strong and another broken purely by which creators landed in test.
# So the HONEST generalization metric is a REPEATED leak-free holdout: re-split / re-select /
# re-tune / re-fit / score over R fixed seeds → report mean ± sd. The shipped ARTIFACT stays the
# canonical-seed model (so SHAP/VI run on a real fitted model); only the headline Train/CV/Test
# numbers become robust means. Fixed seed list → byte-reproducible across runs and datasets.
ROBUST_SEEDS = [42, 1, 2, 3, 7, 11, 17, 23]


def auto_top_n(n_rows):
    """Adaptive top-N feature count, sample-size driven (A1, model.methodology §model-agent).
    Anchored on the hand-tuned choices of the first analysis (about one feature every 90
    rows): top_n ≈ round(n/90), floored at 6 and capped at 22 — FEWER features on small
    segments (overfit control), more on large ones. A logged choice; --top-n overrides it."""
    return int(min(22, max(6, round(n_rows / 90))))


def qwk(y_true, y_pred, K):
    return float(cohen_kappa_score(y_true, y_pred, weights="quadratic", labels=list(range(K))))


def split_block(frame, cat_cols, num_cols):
    """Return (num_array, cat_frame-as-str) for an OHE transform."""
    Xn = frame[num_cols].apply(pd.to_numeric, errors="coerce").fillna(0).values if num_cols \
        else np.empty((len(frame), 0))
    Xc = frame[cat_cols].fillna("missing").astype(str) if cat_cols else frame.iloc[:, :0]
    return Xn, Xc


def grouped_split(creators, industry, follower_tier, test_frac, rng):
    """Leak-free held-out test grouped by creator (R2), stratified industry×follower-tier,
    targeting ~test_frac of ROWS per stratum (≥1 creator stays in train). Returns (train_mask,
    test_mask). Identical recipe to the canonical split below — factored so the robust-eval
    loop reuses the EXACT same splitter."""
    strat = np.array([f"{i}_{t}" for i, t in zip(industry, follower_tier)])
    test_creators = set()
    for s in np.unique(strat):
        smask = strat == s
        s_creators = np.unique(creators[smask])
        if len(s_creators) < 2:
            continue
        target_rows = int(round(test_frac * int(smask.sum())))
        if target_rows <= 0:
            continue
        acc, taken = 0, []
        for c in rng.permutation(s_creators):
            if acc >= target_rows or len(taken) >= len(s_creators) - 1:
                break
            taken.append(c)
            acc += int((creators == c).sum())
        test_creators.update(taken)
    if not test_creators:
        k = max(1, int(round(len(np.unique(creators)) * test_frac)))
        test_creators.update(rng.choice(np.unique(creators), size=k, replace=False).tolist())
    test_mask = np.array([c in test_creators for c in creators])
    return ~test_mask, test_mask


def _robust_one(df, feats, cat_cols, num_cols, creators, y_rate, industry, follower_tier,
                industry_col, K, top_n, grid, test_frac, cv, seed):
    """A — one repeated-holdout sample: fresh grouped split at `seed`, then the FULL leak-free
    pipeline (F&H-max top-N selection on train, GroupKFold tuning, final fit) → (train, cv, test)
    QWK. Re-selecting + re-tuning per split keeps the metric leak-free (no feature peeked at this
    split's test). Returns None if the split degenerates (no 2-class train)."""
    rng = np.random.RandomState(seed)
    trm, tem = grouped_split(creators, industry, follower_tier, test_frac, rng)
    if tem.sum() == 0 or trm.sum() == 0:
        return None
    Xtr, Xte = df[feats][trm].reset_index(drop=True), df[feats][tem].reset_index(drop=True)
    yr_tr, yr_te = y_rate[trm], y_rate[tem]
    ind_tr, ind_te = industry[trm], industry[tem]
    cre_tr = creators[trm]

    def _ohe_fit(fr, cc, nc):
        return fit_ohe(split_block(fr, cc, nc)[1]) if cc else None

    def _ohe(fr, enc, cc, nc):
        Xn, Xc = split_block(fr, cc, nc)
        return transform_block(enc, Xn, Xc) if enc is not None else np.asarray(Xn, dtype=float)

    # selection (single-fit F&H-max top-N on train)
    enc_s = _ohe_fit(Xtr, cat_cols, num_cols)
    names = ohe_feature_names(enc_s, cat_cols, num_cols) if enc_s is not None else list(num_cols)
    omap = ohe_to_original(enc_s, cat_cols, num_cols) if enc_s is not None else {c: c for c in num_cols}
    b0 = compute_industry_bounds(yr_tr, ind_tr, K); gb0 = global_quantile_bounds(yr_tr, K)
    yl0 = apply_industry_bounds(yr_tr, ind_tr, b0, gb0)
    if np.unique(yl0).size < 2:
        return None
    clfs0 = fhrf_fit(_ohe(Xtr, enc_s, cat_cols, num_cols), yl0, K,
                     {"n_estimators": 100, "max_depth": None, "min_samples_leaf": 5}, seed)
    imp = np.zeros(len(names))
    for slot in clfs0:
        if slot[0] == "model":
            imp = np.maximum(imp, slot[1].feature_importances_)
    orig = {}
    for nm, v in zip(names, imp):
        oc = omap.get(nm, nm); orig[oc] = max(orig.get(oc, 0.0), float(v))
    sel = [f for f, _ in sorted(orig.items(), key=lambda t: t[1], reverse=True)[:top_n]]
    if industry_col not in sel:
        sel.append(industry_col)
    sc = [c for c in sel if c in cat_cols]; sn = [c for c in sel if c in num_cols]
    Xtr_s, Xte_s = Xtr[sel], Xte[sel]

    # tuning (GroupKFold by creator, encoder+bounds fit-in-fold) + final fit
    gkf = GroupKFold(n_splits=max(2, min(cv, np.unique(cre_tr).size)))
    best_q, best_p = -np.inf, None
    for params in grid:
        fq = []
        for tri, vai in gkf.split(Xtr_s, groups=cre_tr):
            ef = _ohe_fit(Xtr_s.iloc[tri], sc, sn)
            bf = compute_industry_bounds(yr_tr[tri], ind_tr[tri], K); gbf = global_quantile_bounds(yr_tr[tri], K)
            ytl = apply_industry_bounds(yr_tr[tri], ind_tr[tri], bf, gbf)
            yvl = apply_industry_bounds(yr_tr[vai], ind_tr[vai], bf, gbf)
            if np.unique(ytl).size < 2:
                continue
            cl = fhrf_fit(_ohe(Xtr_s.iloc[tri], ef, sc, sn), ytl, K, params, seed)
            fq.append(qwk(yvl, fhrf_predict(cl, _ohe(Xtr_s.iloc[vai], ef, sc, sn), K), K))
        mq = float(np.mean(fq)) if fq else -np.inf
        if mq > best_q:
            best_q, best_p = mq, params
    ef = _ohe_fit(Xtr_s, sc, sn)
    bft = compute_industry_bounds(yr_tr, ind_tr, K); gbft = global_quantile_bounds(yr_tr, K)
    ytl = apply_industry_bounds(yr_tr, ind_tr, bft, gbft); yel = apply_industry_bounds(yr_te, ind_te, bft, gbft)
    cl = fhrf_fit(_ohe(Xtr_s, ef, sc, sn), ytl, K, best_p, seed)
    tr_q = qwk(ytl, fhrf_predict(cl, _ohe(Xtr_s, ef, sc, sn), K), K)
    te_q = qwk(yel, fhrf_predict(cl, _ohe(Xte_s, ef, sc, sn), K), K)
    return {"train": tr_q, "cv": best_q if best_q > -np.inf else float("nan"), "test": te_q}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--unit-json", required=True)
    ap.add_argument("--model-ready", required=True)
    ap.add_argument("--prep-context", required=True)
    ap.add_argument("--out-models", required=True)
    ap.add_argument("--out-metrics", required=True)
    ap.add_argument("--decision-log", required=True)
    ap.add_argument("--k", type=int, default=None)
    ap.add_argument("--top-n", type=int, default=None,
                    help="top-N selected features; default None → adaptive auto_top_n(n_rows) (A1)")
    ap.add_argument("--test-frac", type=float, default=0.20)
    ap.add_argument("--cv", type=int, default=5)
    ap.add_argument("--grid", default=None, help="JSON hyperparameter grid (overrides default)")
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--eval-repeats", type=int, default=len(ROBUST_SEEDS),
                    help="A: number of repeated leak-free holdout splits for the robust "
                         "Train/CV/Test QWK mean±sd (default 8). 1 → single-split (legacy).")
    args = ap.parse_args()

    unit = json.loads(Path(args.unit_json).read_text())
    uid = unit["id"]
    wk = f"model-agent-{uid}"
    role_map, _ = load_prep_context(args.prep_context)
    rng = np.random.RandomState(args.seed)
    Path(args.out_models).mkdir(parents=True, exist_ok=True)

    df = pd.read_parquet(args.model_ready)
    creators = df["__creator__"].astype(str).values
    y_rate = pd.to_numeric(df["__target_rate__"], errors="coerce").values
    feats = [c for c in df.columns if c not in ("__creator__", "__target_rate__")]
    industry_cols = cols_for_role(role_map, "R8-industry")
    industry_col = industry_cols[0]
    if industry_col not in feats:
        sys.exit(f"ERROR (fail-and-diagnose): industry feature '{industry_col}' absent in model_ready for {uid}.")
    industry = df[industry_col].astype(str).values

    # follower numeric (R3) for stratification — optional
    r3_cols = [c for c in cols_for_role(role_map, "R3") if c in feats and pd.api.types.is_numeric_dtype(df[c])]
    follower_col = r3_cols[0] if r3_cols else None
    if follower_col:
        followers = pd.to_numeric(df[follower_col], errors="coerce").values
        terts = np.nanpercentile(followers, [33.3, 66.7])
        follower_tier = np.digitize(followers, terts).astype(int)
    else:
        follower_tier = np.zeros(len(df), dtype=int)
    log_decision(args.decision_log, "stratification",
                 {"unit": uid, "follower_col": follower_col,
                  "fallback_industry_only": follower_col is None}, worker=wk)

    cat_cols = [c for c in feats if (df[c].dtype == object or str(df[c].dtype) == "category")]
    num_cols = [c for c in feats if c not in cat_cols]

    # ── top-N (A1: adaptive to sample size unless overridden) ────────────────────
    top_n = args.top_n if args.top_n is not None else auto_top_n(len(df))
    log_decision(args.decision_log, "tuned_choice_topN",
                 {"unit": uid, "top_n": top_n, "n_rows": int(len(df)),
                  "source": "explicit --top-n" if args.top_n is not None
                            else "adaptive auto_top_n(n_rows) = clamp(round(n/90), 6, 22)"}, wk)

    # ── K (tuned, logged) ───────────────────────────────────────────────────────
    K = args.k or (4 if len(df) >= 1500 else 3)
    log_decision(args.decision_log, "tuned_choice_K",
                 {"unit": uid, "K": K, "n_rows": int(len(df)),
                  "rule": "explicit --k or heuristic (4 if n>=1500 else 3); within-industry quantile bins"}, wk)

    # ── leak-free grouped split (A3) ─────────────────────────────────────────────
    #    Per stratum (industry × follower-tier), RANDOMLY (seeded RandomState, declared
    #    + logged) pick WHOLE creators until ~test_frac of that stratum's ROWS is held
    #    out. Random within stratum; stratification best-effort; targets the fraction BY
    #    ROWS (no per-stratum min-1 distortion → the realized fraction tracks the target,
    #    unlike a per-stratum loop, which inflates the test share). Always leaves ≥1 creator in
    #    train per stratum (no creator leak, no empty stratum).
    strat = np.array([f"{i}_{t}" for i, t in zip(industry, follower_tier)])
    all_creators = np.unique(creators)
    test_creators = set()
    for s in np.unique(strat):
        smask = strat == s
        s_creators = np.unique(creators[smask])
        if len(s_creators) < 2:                  # 1-creator stratum: can't split → stays in train
            continue
        target_rows = int(round(args.test_frac * int(smask.sum())))
        if target_rows <= 0:
            continue
        acc, taken = 0, []
        for c in rng.permutation(s_creators):    # seeded random order within the stratum
            if acc >= target_rows or len(taken) >= len(s_creators) - 1:
                break
            taken.append(c)
            acc += int((creators == c).sum())
        test_creators.update(taken)
    if not test_creators:                        # global floor: never leave the test set empty
        k = max(1, int(round(len(all_creators) * args.test_frac)))
        test_creators.update(rng.choice(all_creators, size=k, replace=False).tolist())
    test_mask = np.array([c in test_creators for c in creators])
    train_mask = ~test_mask
    overlap = set(creators[train_mask]) & set(creators[test_mask])
    assert not overlap, f"creator overlap: {overlap}"
    log_decision(args.decision_log, "train_test_split",
                 {"unit": uid, "n_train": int(train_mask.sum()), "n_test": int(test_mask.sum()),
                  "n_creators_train": int(np.unique(creators[train_mask]).size),
                  "n_creators_test": int(np.unique(creators[test_mask]).size),
                  "creator_overlap": len(overlap),
                  "test_frac_target": args.test_frac,
                  "test_frac_realized": round(float(test_mask.mean()), 4), "seed": args.seed,
                  "strategy": "grouped by R2 creator; stratified industry×follower-tier best-effort; "
                              "seeded random per-stratum creator selection to target the ROW fraction"}, wk)

    Xtr_f, Xte_f = df[feats][train_mask].reset_index(drop=True), df[feats][test_mask].reset_index(drop=True)
    yr_tr, yr_te = y_rate[train_mask], y_rate[test_mask]
    ind_tr, ind_te = industry[train_mask], industry[test_mask]
    cre_tr, cre_te = creators[train_mask], creators[test_mask]
    ft_tr, ft_te = follower_tier[train_mask], follower_tier[test_mask]

    # ── F&H-max feature selection (once on train) ───────────────────────────────
    enc_sel = fit_ohe(split_block(Xtr_f, cat_cols, num_cols)[1]) if cat_cols else None
    def ohe(frame, enc):
        Xn, Xc = split_block(frame, cat_cols, num_cols)
        return transform_block(enc, Xn, Xc) if enc is not None else np.asarray(Xn, dtype=float)
    Xtr_ohe_sel = ohe(Xtr_f, enc_sel)
    b_sel = compute_industry_bounds(yr_tr, ind_tr, K)
    gb_sel = global_quantile_bounds(yr_tr, K)
    ytr_lab_sel = apply_industry_bounds(yr_tr, ind_tr, b_sel, gb_sel)
    clfs_sel = fhrf_fit(Xtr_ohe_sel, ytr_lab_sel, K, {"n_estimators": 100, "max_depth": None, "min_samples_leaf": 5}, args.seed)
    ohe_names = ohe_feature_names(enc_sel, cat_cols, num_cols) if enc_sel is not None else list(num_cols)
    ohe_map = ohe_to_original(enc_sel, cat_cols, num_cols) if enc_sel is not None else {c: c for c in num_cols}
    imp = np.zeros(len(ohe_names))
    for slot in clfs_sel:
        if slot[0] == "model":
            imp = np.maximum(imp, slot[1].feature_importances_)            # F&H-max
    orig_imp = {}
    for name, v in zip(ohe_names, imp):
        oc = ohe_map.get(name, name)
        orig_imp[oc] = max(orig_imp.get(oc, 0.0), float(v))
    ranked = sorted(orig_imp.items(), key=lambda t: t[1], reverse=True)
    selected = [f for f, _ in ranked[:top_n]]
    forced = industry_col not in selected
    if forced:
        selected.append(industry_col)
    log_decision(args.decision_log, "fh_max_selection",
                 {"unit": uid, "top_n": top_n, "selected": selected, "industry_forced": forced,
                  "importances_top10": [{"feature": f, "max_importance": round(v, 5)} for f, v in ranked[:10]]}, wk)

    sel_cat = [c for c in selected if c in cat_cols]
    sel_num = [c for c in selected if c in num_cols]
    Xtr_sel, Xte_sel = Xtr_f[selected].copy(), Xte_f[selected].copy()

    def ohe_sel_fit(frame):
        return fit_ohe(split_block(frame, sel_cat, sel_num)[1]) if sel_cat else None
    def ohe_sel(frame, enc):
        Xn, Xc = split_block(frame, sel_cat, sel_num)
        return transform_block(enc, Xn, Xc) if enc is not None else np.asarray(Xn, dtype=float)

    # ── GroupKFold tuning by CV-QWK (encoder + bounds fit-in-fold) ───────────────
    grid = list(ParameterGrid(json.loads(args.grid) if args.grid else DEFAULT_GRID))
    n_groups_tr = np.unique(cre_tr).size
    cv = max(2, min(args.cv, n_groups_tr))
    gkf = GroupKFold(n_splits=cv)
    best_qwk, best_params, cv_log = -np.inf, None, []
    for params in grid:
        fold_q = []
        for tri, vai in gkf.split(Xtr_sel, groups=cre_tr):
            enc_f = ohe_sel_fit(Xtr_sel.iloc[tri])
            Xtr_o = ohe_sel(Xtr_sel.iloc[tri], enc_f)
            Xva_o = ohe_sel(Xtr_sel.iloc[vai], enc_f)
            bf = compute_industry_bounds(yr_tr[tri], ind_tr[tri], K)
            gbf = global_quantile_bounds(yr_tr[tri], K)
            ytr_l = apply_industry_bounds(yr_tr[tri], ind_tr[tri], bf, gbf)
            yva_l = apply_industry_bounds(yr_tr[vai], ind_tr[vai], bf, gbf)   # TRAIN bounds → val
            if np.unique(ytr_l).size < 2:
                continue
            clfs_f = fhrf_fit(Xtr_o, ytr_l, K, params, args.seed)
            fold_q.append(qwk(yva_l, fhrf_predict(clfs_f, Xva_o, K), K))
        mq = float(np.mean(fold_q)) if fold_q else -np.inf
        cv_log.append({"params": params, "cv_qwk": round(mq, 4)})
        if mq > best_qwk:
            best_qwk, best_params = mq, params
    log_decision(args.decision_log, "hyperparameter_tuning",
                 {"unit": uid, "cv_folds": cv, "scoring": "CV-QWK", "grid": cv_log,
                  "best_params": best_params, "best_cv_qwk": round(best_qwk, 4),
                  "leak_free": "encoder + within-industry bounds fit train-fold only"}, wk)

    # ── final fit on full train ─────────────────────────────────────────────────
    enc_final = ohe_sel_fit(Xtr_sel)
    Xtr_o = ohe_sel(Xtr_sel, enc_final)
    Xte_o = ohe_sel(Xte_sel, enc_final)
    b_final = compute_industry_bounds(yr_tr, ind_tr, K)
    gb_final = global_quantile_bounds(yr_tr, K)
    ytr_lab = apply_industry_bounds(yr_tr, ind_tr, b_final, gb_final)
    yte_lab = apply_industry_bounds(yr_te, ind_te, b_final, gb_final)
    clfs_final = fhrf_fit(Xtr_o, ytr_lab, K, best_params, args.seed)
    ytr_pred = fhrf_predict(clfs_final, Xtr_o, K)
    yte_pred = fhrf_predict(clfs_final, Xte_o, K)

    train_qwk, test_qwk = qwk(ytr_lab, ytr_pred, K), qwk(yte_lab, yte_pred, K)
    train_acc, test_acc = float(accuracy_score(ytr_lab, ytr_pred)), float(accuracy_score(yte_lab, yte_pred))
    per_ind = {}
    for ind in np.unique(ind_te):
        m = ind_te == ind
        if m.sum() < 2:
            per_ind[str(ind)] = {"n": int(m.sum()), "note": "too_sparse"}
        else:
            per_ind[str(ind)] = {"n": int(m.sum()),
                                 "test_qwk": qwk(yte_lab[m], yte_pred[m], K),
                                 "test_acc": float(accuracy_score(yte_lab[m], yte_pred[m]))}
    log_decision(args.decision_log, "final_metrics",
                 {"unit": uid, "train_qwk": round(train_qwk, 4), "cv_qwk": round(best_qwk, 4),
                  "test_qwk": round(test_qwk, 4), "train_acc": round(train_acc, 4),
                  "test_acc": round(test_acc, 4), "per_industry": per_ind}, wk)

    # ── A: split-robust generalization metric (repeated leak-free holdout) ───────
    # Re-runs the FULL pipeline over ROBUST_SEEDS and reports Train/CV/Test QWK mean±sd.
    # De-randomizes the single-split lottery → reproducible across runs/datasets. The
    # shipped artifact above is unchanged (it IS the canonical-seed sample). Downstream
    # (diagnosis, BA floor, overfit gap) reads the robust means, not the single split.
    robust_seeds = ROBUST_SEEDS[:max(1, args.eval_repeats)]
    rob = [r for r in (_robust_one(df, feats, cat_cols, num_cols, creators, y_rate, industry,
                                   follower_tier, industry_col, K, top_n, grid, args.test_frac,
                                   args.cv, s) for s in robust_seeds) if r is not None]
    if rob:
        rtr = np.array([r["train"] for r in rob]); rcv = np.array([r["cv"] for r in rob])
        rte = np.array([r["test"] for r in rob])
        robust = {
            "n_splits": len(rob), "seeds": robust_seeds[:len(rob)],
            "train_qwk_mean": float(np.nanmean(rtr)), "train_qwk_sd": float(np.nanstd(rtr)),
            "cv_qwk_mean": float(np.nanmean(rcv)), "cv_qwk_sd": float(np.nanstd(rcv)),
            "test_qwk_mean": float(np.nanmean(rte)), "test_qwk_sd": float(np.nanstd(rte)),
            "test_qwk_min": float(np.nanmin(rte)), "test_qwk_max": float(np.nanmax(rte)),
            "test_qwk_values": [round(float(v), 4) for v in rte],
        }
    else:  # degenerate (1-creator strata everywhere) → robust == single split
        robust = {
            "n_splits": 1, "seeds": [args.seed],
            "train_qwk_mean": train_qwk, "train_qwk_sd": 0.0,
            "cv_qwk_mean": float(best_qwk), "cv_qwk_sd": 0.0,
            "test_qwk_mean": test_qwk, "test_qwk_sd": 0.0,
            "test_qwk_min": test_qwk, "test_qwk_max": test_qwk, "test_qwk_values": [round(test_qwk, 4)],
        }
    # robust overfit gap (stable: not a single-split artifact)
    robust["train_cv_gap_mean"] = round(robust["train_qwk_mean"] - robust["cv_qwk_mean"], 4)
    log_decision(args.decision_log, "robust_eval",
                 {"unit": uid, "n_splits": robust["n_splits"], "seeds": robust["seeds"],
                  "test_qwk_mean": round(robust["test_qwk_mean"], 4),
                  "test_qwk_sd": round(robust["test_qwk_sd"], 4),
                  "test_qwk_values": robust["test_qwk_values"],
                  "train_qwk_mean": round(robust["train_qwk_mean"], 4),
                  "cv_qwk_mean": round(robust["cv_qwk_mean"], 4),
                  "method": "repeated leak-free holdout (re-split/select/tune/fit per seed); "
                            "honest generalization, de-randomizes the single-split lottery"}, wk)

    # ── save artifacts (UNIFIED format) ─────────────────────────────────────────
    sel_ohe_names = ohe_feature_names(enc_final, sel_cat, sel_num) if enc_final is not None else list(sel_num)
    sel_ohe_map = ohe_to_original(enc_final, sel_cat, sel_num) if enc_final is not None else {c: c for c in sel_num}
    M = Path(args.out_models)
    joblib.dump(clfs_final, M / "classifiers.joblib")
    if enc_final is not None:
        joblib.dump(enc_final, M / "encoder.joblib")
    joblib.dump(b_final, M / "train_bounds.joblib")
    joblib.dump(gb_final, M / "global_bounds.joblib")
    joblib.dump({"selected": selected, "sel_cat": sel_cat, "sel_num": sel_num, "K": K,
                 "ohe_names": sel_ohe_names, "ohe_map": sel_ohe_map,
                 "industry_col": industry_col, "follower_col": follower_col,
                 "numerator_col": unit["numerator_col"], "denominator_col": unit["denominator_col"],
                 "numerator_role": unit["numerator_role"], "denominator_role": unit["denominator_role"]},
                M / "selected_features.joblib")
    joblib.dump(best_params, M / "best_params.joblib")
    joblib.dump({"y_test_labels": yte_lab.tolist(), "y_test_pred": yte_pred.tolist(),
                 "y_train_labels": ytr_lab.tolist(), "y_train_pred": ytr_pred.tolist(),
                 "creators_train": cre_tr.tolist(), "creators_test": cre_te.tolist(),
                 "industry_train": ind_tr.tolist(), "industry_test": ind_te.tolist(),
                 "follower_tier_train": ft_tr.tolist(), "follower_tier_test": ft_te.tolist(),
                 "train_qwk": train_qwk, "cv_qwk": float(best_qwk), "test_qwk": test_qwk,
                 "train_acc": train_acc, "test_acc": test_acc, "per_industry_metrics": per_ind,
                 "robust": robust},
                M / "eval_data.joblib")
    # test selected-feature frame (cat as str) so diagnosis can OHE + SHAP
    Xte_sel.assign(**{c: Xte_sel[c].fillna("missing").astype(str) for c in sel_cat}).to_parquet(M / "X_test_sel.parquet", index=False)
    # train selected-feature frame (cat as str) so diagnosis can refit the K-1 stack
    # per bootstrap resample and evaluate the response statistic on train+test rows
    Xtr_sel.assign(**{c: Xtr_sel[c].fillna("missing").astype(str) for c in sel_cat}).to_parquet(M / "X_train_sel.parquet", index=False)

    metric_rows = "\n".join(
        f"| {ind}{' [sparse]' if (isinstance(m,dict) and m.get('n',0)<50) else ''} | {m['n']} | "
        + (f"{m['test_qwk']:.4f} | {m['test_acc']:.4f} |" if "test_qwk" in m else "sparse | sparse |")
        for ind, m in per_ind.items())
    Path(args.out_metrics).parent.mkdir(parents=True, exist_ok=True)
    Path(args.out_metrics).write_text(f"""---
unit: {uid}
track: {unit['track']}
platform_segment: {unit['platform_segment']}
model_family: {unit['family']}
generated: {utc_now_iso()}
---

# MODEL_metrics_{uid}

## Summary

| Metric | Value |
|--------|-------|
| **Test QWK (robust, {robust['n_splits']} splits)** | **{robust['test_qwk_mean']:.4f} ± {robust['test_qwk_sd']:.4f}** (range [{robust['test_qwk_min']:.4f}, {robust['test_qwk_max']:.4f}]) |
| Train QWK (robust) | {robust['train_qwk_mean']:.4f} ± {robust['train_qwk_sd']:.4f} |
| CV QWK (robust) | {robust['cv_qwk_mean']:.4f} ± {robust['cv_qwk_sd']:.4f} |
| Train−CV gap (robust) | {robust['train_cv_gap_mean']:.4f} |
| Test QWK (canonical seed {args.seed}) | {test_qwk:.4f} |
| Train QWK (canonical seed) | {train_qwk:.4f} |
| CV QWK (canonical seed, {cv}-fold GroupKFold) | {best_qwk:.4f} |
| Train Accuracy (canonical) | {train_acc:.4f} |
| Test Accuracy (canonical) | {test_acc:.4f} |
| K (ordinal classes) | {K} |
| Top-N features | {len(selected)} |
| Train rows (canonical) | {int(train_mask.sum())} |
| Test rows (canonical) | {int(test_mask.sum())} |

**Note (A — split-robust eval):** the headline **Test QWK is the mean ± sd over {robust['n_splits']} repeated
leak-free holdout splits** — the honest, reproducible generalization measure (a single creator-grouped split
is a lottery on small segments). The canonical-seed row is the shipped artifact's own split (SHAP / variable
importance below run on that fitted model). CV QWK is mildly optimistic (served tuning).

## Target definition
- Numerator: `{unit['numerator_col']}` ({unit['numerator_role']})
- Denominator: `{unit['denominator_col']}` ({unit['denominator_role']})
- Formula: `{unit['formula']}` — within-industry quantile binning, K={K}, train bounds only.

## Best hyperparameters (finding)
```
{json.dumps(best_params, indent=2)}
```

## Selected features ({len(selected)})
{', '.join(f'`{f}`' for f in selected)}

## Per-industry test performance
| Industry | N (test) | Test QWK | Test Acc |
|----------|----------|----------|----------|
{metric_rows}

## Artifacts
- Models: `{args.out_models}`
""")
    print(f"model-agent {uid}: Test(robust {robust['n_splits']}x)={robust['test_qwk_mean']:.4f}±{robust['test_qwk_sd']:.4f} "
          f"| canonical Train={train_qwk:.4f} CV={best_qwk:.4f} Test={test_qwk:.4f} "
          f"K={K} | sel={len(selected)} | train={train_mask.sum()} test={test_mask.sum()} -> {args.out_models}")


if __name__ == "__main__":
    main()
