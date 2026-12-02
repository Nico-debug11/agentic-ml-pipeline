#!/usr/bin/env python3
"""split_and_standardize.py — the EDA `eda-standard-split` worker (deterministic).

The load-bearing deterministic step of EDA. Given the single tabular file and the
inherited role_map (R7/R8 sub-role encoded INTO the role value, e.g. R7-awareness),
it:
  1. standardizes column NAMES (lowercase, spaces/dashes -> '_'; naming only, no
     value changes — real cleaning is PREP);
  2. consolidates the temporal role (date + time -> one datetime) — light helper;
  3. derives a platform flag from the channel-like R2 column — light helper;
  4. EXECUTES the split on R4 (split-rule) into the two tracks STO / TT-R and
     writes pipeline-data/output/data/{stories,reels_tiktok}.parquet;
  5. writes the standardization artifact EDA_standardization.yaml — the renaming
     map AND the COMPLETE post-standardization role_map (every standardized column
     -> its inherited role, incl. the consolidated datetime as R5 and the platform
     helper) + split + per-track blocks. This is the self-contained handoff that
     `eda-plot` copies through as the EDA role_map WITHOUT re-binding.

CONTRACT (single source of truth = eda.methodology.md). EDA does NOT re-bind: the
role values are inherited verbatim (suffix preserved); only NAMES are standardized.

role_map input (--role-map): JSON, either {col: "R7-awareness"} (the DATA_context
mapping / plan binding) or {col: {"role": "R7-awareness", ...}}.

Usage:
  python split_and_standardize.py --input <tabular-file> --role-map <role_map.json> \
      [--track-map track_map.json] --data-out-dir <.../output/data> \
      --std-out <.../output/findings/EDA_standardization.yaml> \
      --decision-log <.../output/findings/decision_log_EDA.jsonl>
"""
import argparse
import json
import re
import sys
from datetime import datetime, timezone
from pathlib import Path

try:
    import pandas as pd
    import numpy as np
    import yaml
except ImportError:
    sys.exit("ERROR: pandas/numpy/pyyaml required.")

BASE_ROLES = {f"R{i}" for i in range(1, 11)}
VALID_ROLES = BASE_ROLES | {"R7-awareness", "R7-engagement", "R7-conversion",
                            "R8-brand", "R8-industry"}
R7_AWARENESS = "R7-awareness"
R7_NUMERATORS = {"R7-engagement", "R7-conversion"}
KPI_AVAIL_MIN_PCT = 5.0  # tuned-at-runtime cutoff (logged): a KPI counts as available
#                          on a track if >5% of that track's rows are non-null.


def load_table(path: Path):
    suf = path.suffix.lower()
    if suf in {".xlsx", ".xlsm", ".xls"}:
        return pd.read_excel(path, sheet_name=0)
    if suf in {".parquet", ".pq"}:
        return pd.read_parquet(path)
    return pd.read_csv(path, low_memory=False)


def canonical(name: str) -> str:
    s = str(name).strip().lower()
    s = re.sub(r"[\s\-]+", "_", s)
    s = re.sub(r"[^0-9a-z_]+", "", s)
    return re.sub(r"_+", "_", s).strip("_")


def log_decision(log_path: Path, kind: str, detail: dict):
    rec = {"ts": datetime.now(timezone.utc).isoformat(), "block": "EDA",
           "worker": "eda-standard-split", "kind": kind, **detail}
    with open(log_path, "a") as f:
        f.write(json.dumps(rec, ensure_ascii=False) + "\n")


def norm_role_map(raw: dict) -> dict:
    out = {}
    for col, v in raw.items():
        out[str(col)] = v if isinstance(v, str) else (v or {}).get("role")
    return out


def infer_track(level: str) -> str:
    s = str(level).lower()
    return "STO" if ("story" in s or "stories" in s) else "TT-R"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--input", required=True)
    ap.add_argument("--role-map", required=True)
    ap.add_argument("--track-map", default=None)
    ap.add_argument("--data-out-dir", required=True)
    ap.add_argument("--std-out", required=True)
    ap.add_argument("--decision-log", required=True)
    args = ap.parse_args()

    log_path = Path(args.decision_log)
    log_path.parent.mkdir(parents=True, exist_ok=True)
    data_dir = Path(args.data_out_dir)
    data_dir.mkdir(parents=True, exist_ok=True)

    p = Path(args.input)
    if not p.exists() or p.is_dir():
        log_decision(log_path, "fail_and_diagnose", {"reason": f"no single tabular file at {p}"})
        sys.exit(f"ERROR (fail-and-diagnose): no single tabular file at {p}")

    df = load_table(p)
    inherited = norm_role_map(json.loads(Path(args.role_map).read_text()))

    # ── validate inherited roles (with suffix); EDA does NOT re-bind ───────────
    problems = []
    for col in df.columns:
        role = inherited.get(str(col))
        if role is None:
            problems.append(f"inherited role_map has no role for column '{col}'")
        elif role not in VALID_ROLES:
            problems.append(f"column '{col}': invalid inherited role '{role}'")
    if problems:
        log_decision(log_path, "fail_and_diagnose", {"problems": problems})
        print("FAIL-AND-DIAGNOSE (inherited role_map):", file=sys.stderr)
        for pr in problems:
            print(f"  - {pr}", file=sys.stderr)
        sys.exit(2)

    # ── 1. name standardization (naming only) ──────────────────────────────────
    name_map, seen = {}, {}
    for col in df.columns:
        c = str(col)
        canon = canonical(c)
        if canon in seen and seen[canon] != c:
            log_decision(log_path, "fail_and_diagnose",
                         {"reason": f"name collision: '{c}' and '{seen[canon]}' -> '{canon}'"})
            sys.exit(f"ERROR (fail-and-diagnose): name collision -> '{canon}'")
        seen[canon] = c
        name_map[c] = canon
    df = df.rename(columns=name_map)
    role_map = {name_map[c]: inherited[c] for c in inherited if c in name_map}
    log_decision(log_path, "name_standardization", {"n": len(name_map)})

    def cols_with_role(role_set):
        return [c for c in df.columns if role_map.get(c) in role_set]

    # ── 2. temporal consolidation (light helper, best-effort) ──────────────────
    temporal = None
    r5 = cols_with_role({"R5"})
    date_c = next((c for c in r5 if "date" in c), None)
    time_c = next((c for c in r5 if "time" in c), None)
    if date_c and time_c and date_c != time_c:
        pref = date_c[: -len("date")] if date_c.endswith("date") else date_c + "_"
        new_col = f"{pref}datetime".replace("__", "_")
        try:
            combined = pd.to_datetime(
                df[date_c].astype(str).str.strip() + " " + df[time_c].astype(str).str.strip(),
                errors="coerce")
            df[new_col] = combined
            role_map[new_col] = "R5"
            temporal = {"original_columns": [date_c, time_c], "consolidated_column": new_col,
                        "format": "datetime64[ns]", "n_parsed": int(combined.notna().sum())}
            log_decision(log_path, "temporal_consolidation", temporal)
        except Exception as e:
            log_decision(log_path, "conditional_skip",
                         {"step": "temporal_consolidation", "reason": str(e)})

    # ── 2b. temporal dtype normalization (mixed-type single R5 column) ──────────
    # An Excel-read R5 column can arrive as OBJECT dtype mixing datetime cells with
    # ISO-string cells (some tz-aware, e.g. "...T12:14:16Z"): written as-is to parquet
    # it breaks pyarrow, and a vectorized pd.to_datetime downstream raises "Cannot mix
    # tz-aware with tz-naive". EDA owns the temporal consolidation, so normalize HERE:
    # element-wise parse — every value keeps its DECLARED wall-clock, the timezone
    # marker is dropped (deterministic, no clock shifting). Triggered ONLY when the
    # object column actually contains datetime instances (the Excel mix); pure-time or
    # pure-string columns are untouched (legacy date+time behaviour unchanged).
    for c in cols_with_role({"R5"}):
        if df[c].dtype != "object":
            continue
        nn = df[c].dropna()
        if not len(nn) or not nn.map(lambda v: isinstance(v, datetime)).any():
            continue
        def _parse_wallclock(v):
            if pd.isna(v):
                return pd.NaT
            t = pd.to_datetime(v, errors="coerce", utc=True)
            return t.tz_convert(None) if t is not pd.NaT else pd.NaT
        parsed = df[c].map(_parse_wallclock)
        n_str = int(nn.map(lambda v: isinstance(v, str)).sum())
        n_unparsable = int(len(nn) - parsed.loc[nn.index].notna().sum())
        df[c] = parsed
        log_decision(log_path, "temporal_dtype_normalization",
                     {"column": c, "reason": "object column mixing datetime and string cells",
                      "string_cells": n_str, "n_parsed": int(parsed.notna().sum()),
                      "n_unparsable_to_NaT": n_unparsable,
                      "policy": "wall-clock preserved, timezone marker dropped; unparsable -> NaT (PREP drops as universally-broken)"})

    # ── 3. platform flag (light helper, best-effort) ───────────────────────────
    platform = None
    r2 = cols_with_role({"R2"})
    r2_url = [c for c in r2 if df[c].astype(str).str.contains(
        "tiktok|instagram|http", case=False, regex=True, na=False).any()]
    # prefer the highest-coverage R2 URL/channel column (e.g. a fully-present channel
    # over a track-conditional permalink), so the flag is reliable on every row.
    chan = max(r2_url, key=lambda c: int(df[c].notna().sum())) if r2_url else None
    if chan:
        df["platform"] = np.where(
            df[chan].astype(str).str.contains("tiktok", case=False, na=False), "tiktok", "instagram")
        role_map["platform"] = "R2"
        platform = {"source_column": chan, "derived_column": "platform",
                    "rule": "channel contains 'tiktok' -> tiktok; else instagram",
                    "distribution": {k: int(v) for k, v in df["platform"].value_counts().items()}}
        log_decision(log_path, "platform_flag_derivation", platform)

    # ── coerce mostly-numeric object columns to numeric (minimal type normalization,
    #    required to materialize the columnar split; matches the manual EDA). This is a
    #    DTYPE fix only — genuine-NA IMPUTATION stays deferred to PREP. Pure-string
    #    columns are left as object (parquet stores them fine). ──────────────────
    anomalies = {}
    for c in df.columns:
        if df[c].dtype == "object":
            nn = df[c].dropna()
            if len(nn):
                coerced = pd.to_numeric(nn, errors="coerce")
                frac = float(coerced.notna().mean())
                if 0.5 <= frac < 1.0:
                    before_na = int(df[c].isna().sum())
                    df[c] = pd.to_numeric(df[c], errors="coerce")
                    newly_nulled = int(df[c].isna().sum()) - before_na
                    anomalies[c] = {
                        "description": f"mixed-type object ({int(frac*len(nn))}/{len(nn)} numeric)",
                        "action": "coerced to numeric (pd.to_numeric errors='coerce'); dtype fix only",
                        "newly_nulled": newly_nulled,
                        "deferred_to_prep": "imputation of the resulting genuine NAs"}
                    log_decision(log_path, "object_coercion",
                                 {"column": c, "newly_nulled": newly_nulled})

    # ── 4. execute the split on R4 ─────────────────────────────────────────────
    r4 = cols_with_role({"R4"})
    if not r4:
        log_decision(log_path, "fail_and_diagnose", {"reason": "no R4 column — cannot split"})
        sys.exit("ERROR (fail-and-diagnose): no R4 content-type discriminator bound")
    r4_col = r4[0]
    levels = {str(k): int(v) for k, v in df[r4_col].value_counts().items()}
    track_map = (json.loads(Path(args.track_map).read_text()) if args.track_map
                 else {lv: infer_track(lv) for lv in levels})
    if not args.track_map:
        log_decision(log_path, "track_map_inferred",
                     {"r4_column": r4_col, "track_map": track_map,
                      "heuristic": "story-like level -> STO, else TT-R"})
    unmapped = [lv for lv in levels if track_map.get(lv) not in {"STO", "TT-R"}]
    if unmapped:
        log_decision(log_path, "fail_and_diagnose", {"reason": f"R4 levels unmapped: {unmapped}"})
        sys.exit(f"ERROR (fail-and-diagnose): R4 levels not mapped to a track: {unmapped}")

    track_of = df[r4_col].map(lambda x: track_map.get(str(x)))
    paths = {"STO": data_dir / "stories.parquet", "TT-R": data_dir / "reels_tiktok.parquet"}
    tracks = {}
    # SINGLE-TRACK DEPLOYS (eda.methodology): the tracks are those PRESENT in
    # the R4 levels. A track with zero rows is a LOGGED ABSENCE (the deploy simply has no
    # such content — e.g. a TikTok+Reels-only dataset has no Stories), NOT a failure; its
    # parquet is not written and downstream blocks skip its workers. Only ZERO tracks fail.
    for tk in ("STO", "TT-R"):
        sub = df[track_of == tk].reset_index(drop=True)
        if len(sub) == 0:
            log_decision(log_path, "track_absent_on_deploy",
                         {"track": tk, "reason": "no R4 level maps to this track / 0 rows",
                          "note": "single-track deploy — downstream workers for this track are skipped"})
            continue
        sub.to_parquet(paths[tk], index=False)
        kpi_avail = sorted({role_map[c] for c in sub.columns
                            if role_map.get(c, "").startswith("R7")
                            and 100 * sub[c].notna().mean() > KPI_AVAIL_MIN_PCT})
        tracks[tk] = {"path": f"pipeline-data/output/data/{paths[tk].name}",
                      "row_count": int(len(sub)), "columns": list(sub.columns),
                      "kpi_roles_available": kpi_avail}
    if not tracks:
        log_decision(log_path, "fail_and_diagnose", {"reason": "every track is empty after the split"})
        sys.exit("ERROR (fail-and-diagnose): no track has any rows")

    # split reconciliation over the PRESENT tracks (own guard; the gate re-checks)
    if sum(t["row_count"] for t in tracks.values()) != len(df):
        log_decision(log_path, "fail_and_diagnose", {"reason": "split rows do not reconcile"})
        sys.exit("ERROR (fail-and-diagnose): sum of present tracks != input rows")

    std = {
        "name_standardization": name_map,
        "temporal_consolidation": temporal,
        "platform_flag_derivation": platform,
        "anomalies_noted": anomalies,
        "role_map": role_map,
        "split": {"rule": "R4 content-type discriminator", "executed": True,
                  "r4_levels_to_track": track_map},
        "input_row_count": int(len(df)),
        "tracks": tracks,
        "kpi_availability_threshold_pct": KPI_AVAIL_MIN_PCT,
    }
    Path(args.std_out).parent.mkdir(parents=True, exist_ok=True)
    Path(args.std_out).write_text(yaml.safe_dump(std, sort_keys=False, allow_unicode=True))
    log_decision(log_path, "split_executed",
                 {"r4_column": r4_col, "track_totals": {k: tracks[k]["row_count"] for k in tracks},
                  "input_rows": int(len(df)), "std_out": str(args.std_out)})
    parts = " + ".join(f"{tk}={tracks[tk]['row_count']}" for tk in tracks)
    print(f"Split: {parts} == {len(df)} | parquet -> {data_dir} | std -> {args.std_out}")


if __name__ == "__main__":
    main()
