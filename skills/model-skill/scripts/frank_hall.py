#!/usr/bin/env python3
"""frank_hall.py — the `fhrf` registry family: Frank & Hall ordinal Random-Forest
+ within-industry quantile binning + leak-safe OHE helpers.

The single coherent recipe distilled in `model.methodology.md` (registry family
`fhrf`). Ported verbatim in behaviour from the validated run; parametrized, no
hard-coded columns. Importable by model_agent.py and diagnosis.py.

Frank & Hall (2001): a K-class ORDINAL target → K-1 binary problems P(y > k); one
RandomForestClassifier per threshold; recombine into class probabilities with a
**monotonicity** constraint (cumulative-min over the P(>k)) and argmax. Respects
order, unlike plain multiclass; the tree base is why no scaling/outlier treatment
is needed.

The within-industry binning is **leak-sensitive** → bounds are fit on the TRAIN
fold only and applied to validation/test (never re-fit on held-out rows). `K` is a
tuned, logged choice (the *method* is fixed; the bin count follows sample size).
"""
import numpy as np
from sklearn.ensemble import RandomForestClassifier
from sklearn.preprocessing import OneHotEncoder


# ── Within-industry ordinal target (fit train-fold only) ────────────────────────
def interior_quantiles(K):
    """The K-1 interior quantile points for K ordinal classes."""
    return np.linspace(0, 1, K + 1)[1:-1]


def compute_industry_bounds(y_rate, industry, K):
    """Per-industry interior quantile bounds from the given (train) rows only.
    A sparse industry (< K rows) falls back to the global bounds + is the caller's
    cue to log a sparse-industry handling choice."""
    y_rate = np.asarray(y_rate, dtype=float)
    industry = np.asarray(industry)
    qs = interior_quantiles(K)
    bounds = {}
    for ind in np.unique(industry):
        vals = y_rate[industry == ind]
        vals = vals[np.isfinite(vals)]
        bounds[ind] = (np.nanquantile(y_rate, qs) if len(vals) < K
                       else np.nanquantile(vals, qs))
    return bounds


def global_quantile_bounds(y_rate, K):
    y_rate = np.asarray(y_rate, dtype=float)
    return np.nanquantile(y_rate, interior_quantiles(K))


def apply_industry_bounds(y_rate, industry, bounds, global_bounds):
    """Assign ordinal class 0..K-1 via searchsorted on the per-industry bounds
    (train bounds applied to any split — no leakage)."""
    y_rate = np.asarray(y_rate, dtype=float)
    industry = np.asarray(industry)
    labels = np.zeros(len(y_rate), dtype=int)
    for i, (r, ind) in enumerate(zip(y_rate, industry)):
        b = bounds.get(ind, global_bounds)
        if b is None or len(np.atleast_1d(b)) == 0:
            labels[i] = 0
        else:
            labels[i] = int(np.searchsorted(b, r))
    return labels


# ── Frank & Hall K-1 binary decomposition over RandomForest ─────────────────────
def fhrf_fit(X_ohe, y_labels, K, params, random_state=42):
    """Fit K-1 binary RandomForest classifiers (target_k = 1[y > k])."""
    classifiers = []
    for k in range(K - 1):
        y_bin = (y_labels > k).astype(int)
        clf = RandomForestClassifier(
            n_estimators=params.get("n_estimators", 100),
            max_depth=params.get("max_depth", None),
            min_samples_leaf=params.get("min_samples_leaf", 5),
            random_state=random_state, n_jobs=-1)
        if len(np.unique(y_bin)) < 2:
            # degenerate threshold (all rows on one side) → constant P(>k)
            classifiers.append(("const", float(y_bin.mean())))
        else:
            clf.fit(X_ohe, y_bin)
            classifiers.append(("model", clf))
    return classifiers


def _p_gt(slot, X_ohe):
    kind, payload = slot
    if kind == "const":
        return np.full(X_ohe.shape[0], payload)
    clf = payload
    return clf.predict_proba(X_ohe)[:, list(clf.classes_).index(1)] if 1 in clf.classes_ \
        else np.zeros(X_ohe.shape[0])


def fhrf_predict(classifiers, X_ohe, K):
    """Monotonic reassembly: cumulative-min over P(y>k), difference into class
    probabilities, argmax → ordinal class 0..K-1."""
    n = X_ohe.shape[0]
    if K <= 1:
        return np.zeros(n, dtype=int)
    p_gt = np.column_stack([_p_gt(s, X_ohe) for s in classifiers])
    p_gt = np.clip(p_gt, 0, 1)
    for i in range(1, p_gt.shape[1]):                  # enforce monotonicity
        p_gt[:, i] = np.minimum(p_gt[:, i], p_gt[:, i - 1])
    class_probs = np.zeros((n, K))
    class_probs[:, 0] = 1 - p_gt[:, 0]
    for k in range(1, K - 1):
        class_probs[:, k] = p_gt[:, k - 1] - p_gt[:, k]
    class_probs[:, K - 1] = p_gt[:, K - 2]
    class_probs = np.clip(class_probs, 0, 1)
    return np.argmax(class_probs, axis=1)


# ── Leak-safe OHE helpers (encoder fit on the train fold only) ──────────────────
def fit_ohe(X_cat_train):
    enc = OneHotEncoder(handle_unknown="ignore", sparse_output=False)
    enc.fit(X_cat_train)
    return enc


def transform_block(enc, X_num, X_cat):
    """Concatenate numeric (as-is, no scaling for trees) + OHE(categorical)."""
    if X_cat.shape[1] == 0:
        return np.asarray(X_num, dtype=float)
    return np.hstack([np.asarray(X_num, dtype=float), enc.transform(X_cat)])


def ohe_feature_names(enc, cat_cols, num_cols):
    names = list(num_cols)
    for i, col in enumerate(cat_cols):
        names += [f"{col}__{cat}" for cat in enc.categories_[i]]
    return names


def ohe_to_original(enc, cat_cols, num_cols):
    """Map each OHE column name → its original feature, for SHAP/importance aggregation."""
    m = {c: c for c in num_cols}
    for i, col in enumerate(cat_cols):
        for cat in enc.categories_[i]:
            m[f"{col}__{cat}"] = col
    return m
