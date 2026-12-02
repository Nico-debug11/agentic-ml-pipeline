#!/usr/bin/env python3
"""prep_spec.py — prep-spec[u]: per-unit, model-specific preparation (NO FIT).

The value-deferred step PREP forwarded, executed for THIS unit's `fhrf` family
(`model.methodology.md` § prep-spec / Procedure step 2). It:
  a. segments the track parquet by the inherited R4 level (if the unit is a segment);
  b. DROP_COLS **by role** (+ guards) — drops identifiers (R1), creator identity (R2),
     raw datetime (R5), free-text (R6), ALL R7 KPIs (numerator + denominator + siblings
     = leakage), R8-brand (brand identity = confound), R4 (used only to subset); plus
     any **`*_id` identifier** (e.g. `story_group_id` — but the story-group FEATURES
     `position_in_group`/`n_stories_in_group`/`is_first_in_group`/`is_last_in_group` are
     KEPT) and any **raw datetime-typed** column (its temporal features are built in FE);
     then high-cardinality categoricals (> --max-cat-cardinality). Keeps `industry`
     (R8-industry, forced) + every other column as a candidate feature. Applied
     IDENTICALLY to every unit (same script — no per-unit divergence);
  c. computes the raw target **rate = numerator ÷ denominator** (both by sub-role,
     sentinels → NaN) and drops rows with a NaN / non-finite target;
  d. complete-case drop on rows with a **genuine** NaN in a numeric candidate feature
     (structural sentinels are kept as-is — valid by the PREP contract);
  e. records the encoding spec (OHE, genuine cat NaN → 'missing', no scaling).

Fits **nothing** (the encoder + quantile bounds are fit-in-fold by model_agent).
Writes `model_ready_<unit>.parquet` (features + `__creator__` + `__target_rate__`)
and the transient `MODEL_prepspec_<unit>.md`. Resolves columns BY ROLE.

Usage:
  python prep_spec.py --unit-json <one unit from model_units.json> \
    --prep-context <PREP_context.md> [--group-col <R2 creator col>] \
    --out-parquet <.../model_ready_<unit>.parquet> \
    --out-spec <.../MODEL_prepspec_<unit>.md> --decision-log <decision_log_MODEL.jsonl>
"""
import argparse
import json
import re
import sys
from pathlib import Path

try:
    import numpy as np
    import pandas as pd
except ImportError as e:
    sys.exit(f"ERROR: pandas/numpy required. Missing: {e}")

sys.path.insert(0, str(Path(__file__).resolve().parent))
from model_common import load_prep_context, cols_for_role, log_decision, utc_now_iso

DROP_ROLE_PREFIXES = ("R1", "R2", "R5", "R6", "R7", "R8-brand")   # identifiers/raw/text/all-KPIs/brand-identity
DROP_ROLE_EXACT = {"R4"}                               # used to subset, then excluded


def pick_creator_col(df, r2_cols, override):
    """The R2 creator grouping key (LEAK-SAFE). Explicit override wins; else pick the
    creator IDENTITY = the COARSEST 'owner' R2 partition that SUBSUMES the finer R2
    identifiers — each channel / permalink belongs to exactly one creator, not the
    reverse. Grouping by a FINER column (e.g. `channel`, when a creator owns several
    channels) would scatter one creator across train and test folds → creator-level
    leakage that the overlap==0 check (computed against this very column) cannot see.
    Excludes near-unique (URL/permalink) and near-constant (platform) columns; falls
    back to highest cardinality only if no clean ownership hierarchy exists."""
    if override:
        return override
    cand = [c for c in r2_cols if c in df.columns]
    n = len(df)
    scored = []
    for c in cand:
        nu = df[c].nunique(dropna=True)
        if nu <= 1 or nu >= 0.95 * n:      # constant-ish or near-unique (URL) → not the creator
            continue
        scored.append((nu, c))
    if not scored:
        return cand[0] if cand else None
    scored.sort()                          # ascending cardinality: coarsest candidate first

    def subsumes(coarse, fine):            # every `fine` value maps to exactly ONE `coarse` value
        return df.groupby(fine, dropna=False)[coarse].nunique(dropna=False).max() <= 1

    for nu_c, c in scored:
        finer = [x for (nu_x, x) in scored if nu_x > nu_c]
        if all(subsumes(c, x) for x in finer):
            return c                       # the owner (e.g. creator_name) — leak-safe
    return scored[-1][1]                   # no clean hierarchy → highest cardinality (prior behaviour)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--unit-json", required=True, help="path to a JSON file holding ONE unit dict")
    ap.add_argument("--prep-context", required=True)
    ap.add_argument("--group-col", default=None, help="override the R2 creator grouping column")
    ap.add_argument("--max-cat-cardinality", type=int, default=15,
                    help="drop object/categorical candidate features with more than this many distinct "
                         "values (raw free-text + high-cardinality identifiers like a brand name or a "
                         "fine-grained category; model.methodology Procedure b). Only R8-industry is exempt.")
    ap.add_argument("--out-parquet", required=True)
    ap.add_argument("--out-spec", required=True)
    ap.add_argument("--decision-log", required=True)
    args = ap.parse_args()

    unit = json.loads(Path(args.unit_json).read_text())
    if isinstance(unit, dict) and "units" in unit:        # tolerate the full file + an id
        sys.exit("ERROR: --unit-json must be ONE unit dict, not the full model_units.json")
    uid = unit["id"]
    role_map, tracks_detail = load_prep_context(args.prep_context)
    track = unit["track"]
    colmeta = tracks_detail.get(track, {}).get("columns", {})

    df = pd.read_parquet(unit["parquet"])
    n_in = len(df)
    r4_col = unit.get("r4_col")
    seg = unit.get("platform_segment", "none")
    if seg != "none" and r4_col in df.columns:
        df = df[df[r4_col].astype(str) == str(seg)].reset_index(drop=True)
    n_seg = len(df)

    num_col, den_col = unit["numerator_col"], unit["denominator_col"]
    industry_cols = cols_for_role(role_map, "R8-industry")
    if not industry_cols or industry_cols[0] not in df.columns:
        sys.exit(f"ERROR (fail-and-diagnose): R8-industry role unresolved for unit {uid} "
                 "(within-industry target cannot be defined).")
    industry_col = industry_cols[0]
    creator_col = pick_creator_col(df, cols_for_role(role_map, "R2"), args.group_col)
    if not creator_col:
        sys.exit(f"ERROR (fail-and-diagnose): no R2 creator grouping column resolvable for unit {uid}.")

    # ── b. DROP_COLS by role (+ identifier + raw-datetime guards) ───────────────
    def is_identifier(col):                       # B3: an identifier column (e.g. group_id, topic_id,
        cl = str(col).lower()                     #     channel_id, asset_id42) — name-pattern with token boundary,
        # generic (NOT hard-coded dataset names): an "id" token at start/end or digit-suffixed.
        # Numeric asset/channel ids are identifiers, not features (model.methodology DROP_COLS;
        # long numeric asset ids are dropped — R1 is the only join key).
        return bool(re.search(r"(^|_)id(\d+)?($|_)", cl))
    def is_dropped(col):
        if col == industry_col:                   # R8-industry is FORCED — never dropped
            return False
        r = str(role_map.get(col, ""))
        if r in DROP_ROLE_EXACT:
            return True
        if any(r.startswith(p) for p in DROP_ROLE_PREFIXES):   # R1/R2/R5/R6/all-R7 + R8-brand (brand identity = confound)
            return True
        if is_identifier(col):                    # B3: drop ONLY the *_id identifier — story-group FEATURES are kept
            return True
        if pd.api.types.is_datetime64_any_dtype(df[col]):      # B1: raw datetime survivor (e.g. post_creation_datetime);
            return True                                        #     its derived temporal features are already built in FE
        return False
    features = [c for c in df.columns
                if c not in (num_col, den_col, creator_col) and not is_dropped(c)]
    if industry_col not in features:                      # forced into the model
        features.append(industry_col)
    # b2. drop raw free-text / high-cardinality categoricals (model.methodology §Procedure b:
    #     "raw free-text (R6) and high-cardinality categoricals" — illustrative: transcription,
    #     rationale, hook_description, a fine-grained creator category, raw datetime). Object/category
    #     candidate features with > threshold distinct values are dropped: a brand identifier with dozens of levels
    #     (`brand_name`) or a free-text column would otherwise be OHE-MEMORISED — inflating train fit
    #     (a brand fixed-effect → overfit) and not generalising; brand identity is a confound, not a
    #     content lever. ONLY the R8-industry stratification axis is exempt (forced into the model).
    hi_card = [c for c in features
               if c != industry_col
               and not pd.api.types.is_numeric_dtype(df[c])
               and df[c].nunique(dropna=True) > args.max_cat_cardinality]
    if hi_card:
        features = [c for c in features if c not in hi_card]
        log_decision(args.decision_log, "drop_high_cardinality",
                     {"unit": uid, "threshold": args.max_cat_cardinality,
                      "columns": {c: int(df[c].nunique(dropna=True)) for c in hi_card},
                      "rule": "model.methodology Procedure b — raw free-text / high-cardinality categoricals"},
                     worker=f"prep-spec-{uid}")
    dropped = [c for c in df.columns if c not in features and c not in (num_col, den_col, creator_col)]

    # ── c. target rate (sentinels → NaN) + per-target filter ────────────────────
    def desentinel(col):
        s = pd.to_numeric(df[col], errors="coerce")
        fill = colmeta.get(col, {}).get("na_fill")
        if fill not in (None, "none", "None", ""):
            try:
                s = s.replace(float(fill), np.nan)
            except (TypeError, ValueError):
                pass
        return s
    num = desentinel(num_col)
    den = desentinel(den_col)
    valid = num.notna() & np.isfinite(num) & den.notna() & (den > 0)
    n_drop_target = int((~valid).sum())
    df = df[valid].reset_index(drop=True)
    rate = (num[valid] / den[valid]).reset_index(drop=True)

    # ── d. complete-case on numeric GENUINE-NaN feature columns ─────────────────
    genuine_numeric = [c for c in features
                       if pd.api.types.is_numeric_dtype(df[c])
                       and colmeta.get(c, {}).get("na_kind") == "genuine"]
    cc_mask = df[genuine_numeric].notna().all(axis=1) if genuine_numeric else pd.Series(True, index=df.index)
    n_drop_cc = int((~cc_mask).sum())
    df = df[cc_mask].reset_index(drop=True)
    rate = rate[cc_mask.values].reset_index(drop=True)
    n_out = len(df)
    if n_out == 0:
        log_decision(args.decision_log, "prepspec_empty", {"unit": uid}, worker=f"prep-spec-{uid}")
        sys.exit(f"ERROR (fail-and-diagnose): unit {uid} frame empty after drops.")

    # ── e. encoding spec (recorded, not fitted) ─────────────────────────────────
    cat_cols = [c for c in features if (df[c].dtype == object or str(df[c].dtype) == "category")]
    num_cols = [c for c in features if c not in cat_cols]

    # ── assemble model_ready frame: features + reserved meta (creator, rate) ─────
    out = df[features].copy()
    out["__creator__"] = df[creator_col].values
    out["__target_rate__"] = rate.values
    Path(args.out_parquet).parent.mkdir(parents=True, exist_ok=True)
    out.to_parquet(args.out_parquet, index=False)

    log_decision(args.decision_log, "prepspec_drops",
                 {"unit": uid, "track": track, "segment": seg,
                  "creator_col": creator_col, "industry_col": industry_col,
                  "numerator": num_col, "denominator": den_col, "formula": unit["formula"],
                  "n_in_track": n_in, "n_in_segment": n_seg, "n_out": n_out,
                  "n_dropped_target_invalid": n_drop_target, "n_dropped_complete_case": n_drop_cc,
                  "dropped_by_role": dropped, "n_features": len(features),
                  "categorical_features": cat_cols, "numeric_features": num_cols},
                 worker=f"prep-spec-{uid}")

    spec = f"""---
unit: {uid}
track: {track}
platform_segment: {seg}
model_family: {unit['family']}
generated: {utc_now_iso()}
---

# MODEL_prepspec_{uid}

Per-unit model-specific preparation (prep-spec, no fit). Single source of truth:
`model.methodology.md` § prep-spec.

## Summary

- Input rows (track): {n_in}
- Input rows (segment `{seg}`): {n_seg}
- Output rows: {n_out}
- Rows dropped (invalid target rate): {n_drop_target}
- Rows dropped (complete-case, genuine numeric NaN): {n_drop_cc}
- Candidate features (X): {len(features)}  ({len(num_cols)} numeric, {len(cat_cols)} categorical)
- Columns dropped by role: {len(dropped)}

## a. Segmentation
{"N/A — single-level track (platform_segment = none)." if seg == "none" else f"Subset track on R4 (`{r4_col}`) == `{seg}` → {n_seg} rows."}

## b. DROP_COLS by role (+ identifier/datetime guards)
Dropped (roles R1/R2/R5/R6/all-R7/R8-brand/R4 + `*_id` identifiers + raw datetime): {", ".join(f"`{c}`" for c in dropped) if dropped else "none"}

Kept: `{industry_col}` (R8-industry, forced) + {len(features)-1} other candidate features.
Creator grouping key (R2, peeled to `__creator__`, never a feature): `{creator_col}`.

## c. Target rate
- Numerator: `{num_col}` ({unit['numerator_role']})
- Denominator: `{den_col}` ({unit['denominator_role']})
- Formula: `{unit['formula']}` — rows with NaN/non-finite target dropped ({n_drop_target}).

## d. Complete-case (numeric genuine NaN)
Genuine-NaN numeric feature columns checked: {genuine_numeric if genuine_numeric else "none"} → dropped {n_drop_cc} rows.

## e. Encoding spec (recorded, not fitted)
- Encoder: OneHotEncoder(handle_unknown='ignore'); genuine categorical NaN → 'missing' level.
- Categorical features: {cat_cols if cat_cols else "none"}
- Numeric scaling: none (tree family). Structural sentinels: kept as-is.

## Output
`{Path(args.out_parquet).name}` — {n_out} rows × {len(features)} features (+ `__creator__`, `__target_rate__`).
"""
    Path(args.out_spec).parent.mkdir(parents=True, exist_ok=True)
    Path(args.out_spec).write_text(spec)
    print(f"prep-spec {uid}: {n_out} rows × {len(features)} feats "
          f"(dropped target={n_drop_target}, cc={n_drop_cc}) -> {args.out_parquet}")


if __name__ == "__main__":
    main()
