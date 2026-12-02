#!/usr/bin/env python3
"""prep_track.py — the PREP per-track deterministic filter + NA typing worker.

ONE shared, deterministic implementation run by BOTH `prep-sto` and `prep-ttr`
(parameterized by --track). This is the bug-killer: before this skill the two
per-track workers were independent LLM agents that wrote their own Python, and
they diverged (prep-ttr resolved structural NaN correctly with sentinels; prep-sto
declared `na_kind=structural` in the context but never wrote the sentinel into the
parquet — the exact defect the PREP gate's `structural_nan_resolved_in_parquet_*`
check rejects). One shared script makes both tracks identical and correct.

PREP FITS NOTHING (prep.methodology §Conventions): no impute, scale, encode, winsor.
The only value PREP writes is a SENTINEL — a fixed constant marking *structural*
absence — which is a recipe, not a learned parameter, so it stays leak-free.

The four deterministic actions (prep.methodology §Procedure step 2), in order:
  a. Name guard (idempotent): strip + space->underscore on column names.
  b. Exact-duplicate removal: df.drop_duplicates().
  c. Universally-broken-row drop: drop rows whose R1 (join-key) is null OR whose
     R5 (temporal) is unparsable to datetime. THE ONLY row drop PREP performs.
  d. Domain-validity coercion: declared rules (ratios in [0,1], counts >= 0); a
     violating value -> NaN, to be typed `genuine` in step e.
  e. NA typing + structural resolution: every NaN column gets na_kind
     (structural|genuine); structural ones are RESOLVED IN PLACE with a documented
     sentinel (na_fill) and written into the parquet; genuine ones are kept+labelled.

NA-typing rule (deterministic; mirrors the prep.methodology family taxonomy,
keyed off the FE-context per-column origin/role/target_candidate):
  - target_candidate KPI (R7-engagement/conversion numerator) -> GENUINE, raw,
    UNFILLED (na_fill=none). Targets stay raw; a track-absent (100% NaN) target is
    left genuine and MODEL's enumerate_units skips it (usable_coverage == 0).
  - R7-awareness denominator (e.g. reach) -> GENUINE, raw, unfilled.
  - origin == heavy_input (heavy pass-through) -> STRUCTURAL (heavy source absent
    on those rows / no R1 join match) -> sentinel.
  - inherited FEATURE (R9 face/visual ratios, R6 caption text) -> STRUCTURAL -> sentinel.
  - inherited ATTRIBUTE (R2/R3/R8 creator/brand): partial NaN -> GENUINE (a present
    value missing on a row); 100% NaN -> STRUCTURAL (track-absent column) -> sentinel.
  - FE-built feature -> GENUINE (conservative; built features are 0/neutral-filled
    by their FE recipe, so they rarely carry NaN).
  - uncatalogued (unknown origin/role) -> GENUINE (conservative), logged.

Numeric sentinel = genuine_min - 1.0 (strictly below the observed range, so the FE
gate's separability check `na_fill == col.min()` and `count(col==na_fill)==n_missing`
hold by construction; reproduces -1.0 for the [0,1] face/media ratios); for an
all-NaN numeric column (no genuine value) it is -1.0. Categorical sentinel = 'missing'
(escaped to '_missing' if 'missing' is already a genuine level, so it never collides).

Writes the filtered parquet + a transient PREP_{sto,ttr}_findings.md whose fenced
```json block (per-column na_kind/na_fill/n_missing/dtype/role/origin/target_candidate
+ dropped-row + coercion counts) is the explicit handoff read by emit_prep_context.py.

Usage:
  python prep_track.py --track STO|TT-R --fe-parquet <..._fe.parquet> \
      --fe-context <.../FE_context.md> --out-parquet <..._prep.parquet> \
      --out-findings <.../PREP_{sto,ttr}_findings.md> \
      --decision-log <.../decision_log_PREP.jsonl>
"""
import argparse
import hashlib
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

try:
    import numpy as np
    import pandas as pd
    import yaml
except ImportError:
    sys.exit("ERROR: pandas/numpy/pyyaml required.")

TRACK_KEY = {"STO": "STO", "TT-R": "TT-R"}

# Declared domain-validity rules (prep.methodology §Conventions: "declared domain knowledge",
# like the lexicons / the holiday calendar — NOT learned from the data). Matched by EXACT name,
# NEVER by substring: a substring test like ("ratio" in name) falsely catches `video_duration_sec`
# ("du-ratio-n"), `tone_aspirational` ("aspi-ratio-nal"), and would wrongly bound `audio_hook_ratio`
# (a ratio that legitimately exceeds 1) to [0,1] — destroying valid columns. Conservative by design:
# on clean data this is a no-op (mirrors the well-behaved prep-ttr worker, which coerced nothing).
RATIO_01_COLS = {"face_frame_ratio", "first_face_position_ratio", "adj_density"}
COUNT_NONNEG_COLS = {"followers", "reach", "likes", "comments", "total_clicks", "num_words",
                     "n_of_unique_tags", "n_of_emojis", "n_of_not_adv_hashtags",
                     "creator_posts_last_30d", "brand_stories_last_30d", "brand_posts_last_30d"}

# Mass-coercion tripwire. A DECLARED rule that flags more than this fraction of a column's
# non-null values is, overwhelmingly, a MIS-DECLARED rule (wrong scale — e.g. bounding a 0-255
# brightness to [0,1]), not a data error. Coercing en masse would smuggle a fake "genuine NaN"
# contract downstream (it happened once: almost every value of a column NaN-ed, and MODEL's
# complete-case filter then dropped nearly a whole segment). Above the threshold the script ABORTS
# (fail-and-diagnose): the fix is a reviewed change to the rule in THIS skill, never a mass-NaN.
MAX_COERCION_FRACTION = 0.20


def _is_count_col(c):
    return c in COUNT_NONNEG_COLS or c.endswith("_count") or c.endswith("_last_30d")


def log_decision(log_path, rec):
    rec = {"ts": datetime.now(timezone.utc).isoformat(), "block": "PREP",
           "worker": f"prep-{rec.get('track', '').lower().replace('-', '')}", **rec}
    with open(log_path, "a") as f:
        f.write(json.dumps(rec, ensure_ascii=False) + "\n")


def load_fe_meta(fe_context_path, track):
    """Per-column (origin, role, target_candidate, dtype) for `track` from the FE
    context machine block — the authoritative provenance the NA-typing rule keys off."""
    text = Path(fe_context_path).read_text()
    block = yaml.safe_load(text.split("```yaml", 1)[1].split("```", 1)[0])
    td = (block.get("tracks_detail") or {}).get(track) or {}
    meta = {}
    for c in (td.get("columns") or []):
        meta[c["name"]] = {"origin": c.get("origin"), "role": c.get("role"),
                           "target_candidate": bool(c.get("target_candidate"))}
    role_map = block.get("role_map", {})
    fe_row_count = td.get("row_count")
    return meta, role_map, fe_row_count


def is_numeric(series):
    return pd.api.types.is_numeric_dtype(series)


def numeric_sentinel(series):
    """A value strictly below the column's observed (genuine) minimum, so it is the
    new strict min carried ONLY by the resolved rows (FE/PREP gate separability)."""
    genuine = series.dropna()
    if len(genuine):
        return float(genuine.min()) - 1.0
    return -1.0  # all-NaN numeric column: any out-of-range constant works


def categorical_sentinel(series):
    levels = set(series.dropna().astype(str))
    token = "missing"
    while token in levels:
        token = "_" + token
    return token


def na_kind_for(col, series, meta):
    """Return (na_kind, na_fill) for a column that carries NaN. na_fill is the sentinel
    value for structural columns, else None (genuine kept raw)."""
    m = meta.get(col, {})
    origin = m.get("origin")
    role = m.get("role") or ""
    tc = m.get("target_candidate", False)
    n = int(series.isna().sum())
    n_rows = len(series)

    # KPIs (targets + awareness denominator) stay RAW — never sentinel-filled.
    if tc or role == "R7-awareness":
        return "genuine", None
    # R1/R5 are universally-required: broken rows were dropped in step c; any residual
    # NaN here would be a genuine anomaly (kept labelled, not filled).
    if role in ("R1", "R5"):
        return "genuine", None

    numeric = is_numeric(series)

    # Heavy pass-through: NaN means the heavy source was absent (e.g. no R1 join match,
    # no face/audio/speech/reference) -> structural.
    if origin == "heavy_input":
        return ("structural", numeric_sentinel(series) if numeric else categorical_sentinel(series))

    # Inherited columns.
    if origin == "inherited_eda":
        feature_inherited = role in ("R6", "R9") or "ratio" in col.lower() or "caption" in col.lower()
        if n == n_rows:
            # entirely absent for this track -> structural (track-absent column)
            return ("structural", numeric_sentinel(series) if numeric else categorical_sentinel(series))
        if feature_inherited:
            # inherited FEATURE absent on a row (e.g. no face -> face-ratio NaN) -> structural
            return ("structural", numeric_sentinel(series) if numeric else categorical_sentinel(series))
        # inherited ATTRIBUTE (creator/brand, R2/R3/R8) missing on a row -> genuine
        return "genuine", None

    # FE-built feature carrying NaN (rare; conservative) -> genuine.
    if origin == "built":
        return "genuine", None

    # Uncatalogued column (unknown origin) -> genuine (conservative).
    return "genuine", None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--track", required=True, choices=["STO", "TT-R"])
    ap.add_argument("--fe-parquet", required=True)
    ap.add_argument("--fe-context", required=True)
    ap.add_argument("--out-parquet", required=True)
    ap.add_argument("--out-findings", required=True)
    ap.add_argument("--decision-log", required=True)
    args = ap.parse_args()

    track = args.track
    log_path = Path(args.decision_log)
    log_path.parent.mkdir(parents=True, exist_ok=True)
    Path(args.out_parquet).parent.mkdir(parents=True, exist_ok=True)
    Path(args.out_findings).parent.mkdir(parents=True, exist_ok=True)

    # Script provenance: prove THIS canonical file ran (the gate recomputes the sha256 of the
    # skill's scripts/prep_track.py and fails on absence/mismatch — kills the "worker rewrites
    # the deterministic script" bug class).
    script_path = Path(__file__).resolve()
    log_decision(log_path, {"track": track, "step": "script_provenance",
                            "script_path": str(script_path),
                            "script_sha256": hashlib.sha256(script_path.read_bytes()).hexdigest()})

    meta, role_map, fe_row_count = load_fe_meta(args.fe_context, track)
    df = pd.read_parquet(args.fe_parquet)
    fe_rows = len(df)

    # ── a. Name guard (idempotent safety net) ──────────────────────────────────
    df.columns = [str(c).strip().replace(" ", "_") for c in df.columns]
    log_decision(log_path, {"track": track, "step": "a_name_guard", "n_columns": df.shape[1]})

    # ── b. Exact-duplicate removal ─────────────────────────────────────────────
    before = len(df)
    df = df.drop_duplicates().reset_index(drop=True)
    n_dup = before - len(df)
    log_decision(log_path, {"track": track, "step": "b_duplicates", "removed": n_dup})

    # ── c. Universally-broken-row drop (R1 null OR R5 unparsable) ───────────────
    r1 = next((c for c, mm in meta.items() if (mm.get("role") == "R1") and c in df.columns), None)
    r5 = next((c for c, mm in meta.items() if (mm.get("role") == "R5") and c in df.columns), None)
    n_before = len(df)
    broken_mask = pd.Series(False, index=df.index)
    if r1 is not None:
        broken_mask |= df[r1].isna()
    if r5 is not None:
        parsed = pd.to_datetime(df[r5], errors="coerce")
        broken_mask |= parsed.isna()
    n_broken = int(broken_mask.sum())
    if n_broken:
        df = df.loc[~broken_mask].reset_index(drop=True)
    log_decision(log_path, {"track": track, "step": "c_broken_universal", "r1_col": r1, "r5_col": r5,
                            "dropped": n_broken, "reason": "R1 null or R5 unparsable to datetime"})

    # ── d. Domain-validity coercion (declared rules; violation -> NaN-genuine) ──
    coercions = []
    for c in df.columns:
        if not is_numeric(df[c]):
            continue
        s = df[c]
        if c in RATIO_01_COLS:                          # declared [0,1] ratios
            bad = s.notna() & ((s < 0) | (s > 1)); rule = "ratio[0,1]"
        elif _is_count_col(c):                          # counts / KPIs: negative is impossible
            bad = s.notna() & (s < 0); rule = "count>=0"
        else:
            continue
        nb = int(bad.sum())
        n_nonnull = int(s.notna().sum())
        if n_nonnull and nb / n_nonnull > MAX_COERCION_FRACTION:
            log_decision(log_path, {"track": track, "step": "fail_and_diagnose",
                                    "trigger": "mass_domain_coercion", "column": c, "rule": rule,
                                    "would_coerce": nb, "n_nonnull": n_nonnull,
                                    "fraction": round(nb / n_nonnull, 4),
                                    "max_fraction": MAX_COERCION_FRACTION,
                                    "diagnosis": "a declared rule flagging most of a column is a "
                                                 "mis-declared rule (wrong scale), not bad data; "
                                                 "fix the rule in prep-skill"})
            sys.exit(f"FAIL-AND-DIAGNOSE: rule {rule} would coerce {nb}/{n_nonnull} non-null "
                     f"values of '{c}' (> {MAX_COERCION_FRACTION:.0%}). A declared rule wiping a "
                     f"column means the RULE is on the wrong scale, not the data. Fix the rule in "
                     f"prep-skill; do not coerce en masse.")
        if nb:
            df.loc[bad, c] = np.nan
            coercions.append({"column": c, "rule": rule, "coerced": nb})
    if coercions:
        log_decision(log_path, {"track": track, "step": "d_domain_validity", "coercions": coercions})
    else:
        log_decision(log_path, {"track": track, "step": "d_domain_validity", "coercions": []})

    # ── e. NA typing + structural resolution ───────────────────────────────────
    columns = []
    for c in df.columns:
        m = meta.get(c, {})
        n_missing = int(df[c].isna().sum())
        if n_missing == 0:
            na_kind, na_fill = "none", None
        else:
            na_kind, na_fill = na_kind_for(c, df[c], meta)
            if na_kind == "structural":
                if is_numeric(df[c]):
                    df[c] = df[c].fillna(na_fill)        # resolve IN PLACE (numeric sentinel)
                else:
                    # categorical/object: fill with 'missing' then normalize to a uniform
                    # string dtype, so a column holding e.g. booleans (has_cta: True/False)
                    # plus the string sentinel still serializes to parquet cleanly.
                    df[c] = df[c].fillna(na_fill).astype(str)
                log_decision(log_path, {"track": track, "step": "e_structural_resolved",
                                        "column": c, "na_fill": na_fill, "n_missing": n_missing,
                                        "dtype": str(df[c].dtype)})
            else:
                log_decision(log_path, {"track": track, "step": "e_genuine_labelled",
                                        "column": c, "n_missing": n_missing,
                                        "origin": m.get("origin"), "role": m.get("role"),
                                        "target_candidate": m.get("target_candidate", False)})
        columns.append({
            "name": c, "dtype": str(df[c].dtype),
            "role": m.get("role") or role_map.get(c) or "unknown",
            "origin": m.get("origin"),
            "na_kind": na_kind, "na_fill": na_fill, "n_missing": n_missing,
            "target_candidate": bool(m.get("target_candidate", False)),
        })

    prep_rows = len(df)
    df.to_parquet(args.out_parquet, index=False)

    findings = {
        "track": track,
        "fe_row_count": fe_row_count,
        "fe_rows_observed": fe_rows,
        "prep_row_count": prep_rows,
        "rows_dropped": {"duplicates": n_dup, "broken_universal": n_broken},
        "coercions": coercions,
        "r1_col": r1, "r5_col": r5,
        "columns": columns,
    }
    md = [
        "---", f"block: PREP\nworker: prep-{track.lower()}\ntrack: {track}", "---", "",
        f"# PREP findings — {track} (transient; folded into PREP_context.md by prep-summary)", "",
        f"- FE rows: {fe_rows}  → PREP rows: {prep_rows}  "
        f"(dropped: {n_dup} duplicates + {n_broken} universally-broken)",
        f"- Columns: {len(columns)}  |  carrying NaN contract: "
        f"{sum(1 for c in columns if c['na_kind'] != 'none')}  "
        f"(structural: {sum(1 for c in columns if c['na_kind']=='structural')}, "
        f"genuine: {sum(1 for c in columns if c['na_kind']=='genuine')})",
        f"- Domain-validity coercions: {len(coercions)}", "",
        "```json", json.dumps(findings, ensure_ascii=False, indent=2), "```", "",
    ]
    Path(args.out_findings).write_text("\n".join(md))

    log_decision(log_path, {"track": track, "step": "FINAL_SUMMARY", "fe_rows": fe_rows,
                            "prep_rows": prep_rows, "rows_dropped": n_dup + n_broken,
                            "duplicates": n_dup, "broken_universal": n_broken,
                            "n_structural": sum(1 for c in columns if c["na_kind"] == "structural"),
                            "n_genuine": sum(1 for c in columns if c["na_kind"] == "genuine"),
                            "out_parquet": args.out_parquet, "out_findings": args.out_findings})
    print(f"PREP {track}: {fe_rows}->{prep_rows} rows "
          f"({n_dup} dup + {n_broken} broken dropped); "
          f"{sum(1 for c in columns if c['na_kind']=='structural')} structural / "
          f"{sum(1 for c in columns if c['na_kind']=='genuine')} genuine NaN cols "
          f"-> {args.out_parquet}")


if __name__ == "__main__":
    main()
