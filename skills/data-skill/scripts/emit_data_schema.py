#!/usr/bin/env python3
"""emit_data_schema.py — deterministic role-annotated schema for the DATA block.

This is the `data-2` worker's emitter. Given the single tabular file and the
binding the agent inferred (role_map_DATA.json, where each column's `role`
ALREADY carries its sub-role suffix for R7/R8), it computes — fully
deterministically — the recognized schema, the recognized split basis (R4
levels -> tracks + differential KPI availability), and the recognized anomalies,
and writes them to DATA_schema.yaml (the transient `data-2` artifact that the
`summary` worker folds into DATA_context.md §2). A .json sidecar is written for
the summary emitter so it never has to re-read the dataset.

CONTRACT (single source of truth = data.methodology.md "Expected outputs"):
  role_map        : { real_column: role }      role carries the R7/R8 suffix
  row_count       : int
  join_key        : the R1 column
  join_key_unique : bool
  columns[]       : { name, role, dtype, non_null }   (+ optional anomalies)
  anomalies[]     : recognized, NOT fixed here (handed to PREP)
  split_basis     : { r4_column, levels, track_map, track_totals, kpi_availability }

role_map_DATA.json shape (one entry per dataset column):
  { "<column>": { "role": "R1".."R10" | "R7-awareness|engagement|conversion"
                          | "R8-brand|industry",
                  "meaning": "<one-line referent from wiki/ domain context>",
                  "implies": ["<inter-column implications>"] } }   # implies optional

Usage:
  python emit_data_schema.py --input <tabular-file> --role-map role_map_DATA.json \
      [--track-map track_map.json] --out DATA_schema.yaml \
      --json-out DATA_schema.json --decision-log decision_log_DATA.jsonl
"""
import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

try:
    import pandas as pd
    import numpy as np
    import yaml
except ImportError:
    sys.exit("ERROR: pandas/numpy/pyyaml required.")

# Roles are validated WITH their sub-role suffix, exactly as the recipe encodes them.
BASE_ROLES = {f"R{i}" for i in range(1, 11)}
VALID_ROLES = BASE_ROLES | {"R7-awareness", "R7-engagement", "R7-conversion",
                            "R8-brand", "R8-industry"}
R7_AWARENESS = "R7-awareness"
R7_NUMERATORS = {"R7-engagement", "R7-conversion"}


def load_table(path: Path) -> "pd.DataFrame":
    suf = path.suffix.lower()
    if suf in {".xlsx", ".xlsm", ".xls"}:
        return pd.read_excel(path, sheet_name=0)
    if suf in {".parquet", ".pq"}:
        return pd.read_parquet(path)
    return pd.read_csv(path, low_memory=False)


def log_decision(log_path: Path, kind: str, detail: dict):
    rec = {"ts": datetime.now(timezone.utc).isoformat(), "block": "DATA",
           "worker": "data-2", "kind": kind, **detail}
    with open(log_path, "a") as f:
        f.write(json.dumps(rec, ensure_ascii=False) + "\n")


def infer_track(level: str) -> str:
    """Recognized (not executed) track of an R4 level. STO = story-like, else TT-R.
    The split itself is executed in EDA (split-rule); DATA only recognizes the basis."""
    s = str(level).lower()
    return "STO" if ("story" in s or "stories" in s) else "TT-R"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--input", required=True)
    ap.add_argument("--role-map", required=True)
    ap.add_argument("--track-map", default=None,
                    help="optional JSON {r4_level: 'STO'|'TT-R'} overriding the heuristic")
    ap.add_argument("--out", required=True, help="DATA_schema.yaml")
    ap.add_argument("--json-out", required=True, help="DATA_schema.json sidecar")
    ap.add_argument("--decision-log", required=True)
    args = ap.parse_args()

    log_path = Path(args.decision_log)
    log_path.parent.mkdir(parents=True, exist_ok=True)

    p = Path(args.input)
    if not p.exists() or p.is_dir():
        log_decision(log_path, "fail_and_diagnose", {"reason": f"no single tabular file at {p}"})
        sys.exit(f"ERROR (fail-and-diagnose): no single tabular file at {p}")

    df = load_table(p)
    role_map_in = json.loads(Path(args.role_map).read_text())

    # ── role_map mapping {col: role}; validate roles (with suffix) ──────────────
    role_map = {}
    problems = []
    for col in df.columns:
        col = str(col)
        entry = role_map_in.get(col)
        role = (entry or {}).get("role") if isinstance(entry, dict) else entry
        if role is None:
            problems.append(f"column '{col}' has no role in role_map (unmapped)")
            log_decision(log_path, "unmapped_column", {"column": col})
            continue
        if role not in VALID_ROLES:
            problems.append(f"column '{col}': invalid role '{role}' "
                            f"(valid: {sorted(VALID_ROLES)})")
            continue
        role_map[col] = role
        log_decision(log_path, "binding", {"column": col, "role": role,
                                           "meaning": (entry or {}).get("meaning", "")})
    # names in role_map not present in the table
    for col in role_map_in:
        if col not in set(map(str, df.columns)):
            problems.append(f"role_map name '{col}' not present in the dataset")

    if problems:
        log_decision(log_path, "fail_and_diagnose", {"problems": problems})
        print("SCHEMA EMIT FAILED (fail-and-diagnose):", file=sys.stderr)
        for pr in problems:
            print(f"  - {pr}", file=sys.stderr)
        sys.exit(2)

    def role_of(col):
        return role_map[str(col)]

    # ── join key (R1) ──────────────────────────────────────────────────────────
    r1_cols = [c for c in df.columns if role_of(c) == "R1"]
    join_key = str(r1_cols[0]) if r1_cols else None
    join_key_unique = bool(df[join_key].is_unique) if join_key else False

    # ── R4 + recognized split basis ─────────────────────────────────────────────
    r4_cols = [c for c in df.columns if role_of(c) == "R4"]
    r4_col = str(r4_cols[0]) if r4_cols else None
    split_basis = None
    track_of_row = None
    if r4_col:
        levels = {str(k): int(v) for k, v in df[r4_col].value_counts().items()}
        if args.track_map:
            track_map = json.loads(Path(args.track_map).read_text())
        else:
            track_map = {lv: infer_track(lv) for lv in levels}
            log_decision(log_path, "track_map_inferred",
                         {"r4_column": r4_col, "track_map": track_map,
                          "heuristic": "story-like level -> STO, else TT-R"})
        track_totals = {"STO": 0, "TT-R": 0}
        for lv, cnt in levels.items():
            track_totals[track_map.get(lv, "TT-R")] += cnt
        track_of_row = df[r4_col].map(lambda x: track_map.get(str(x), "TT-R"))

        # differential KPI availability across tracks (R6/R2/R7-* columns)
        kpi_roles = {"R6"} | {"R7-awareness", "R7-engagement", "R7-conversion"}
        kpi_avail = []
        for c in df.columns:
            if role_of(c) in kpi_roles or role_of(c) == "R2":
                sto_nn = int(df.loc[track_of_row == "STO", c].notna().sum())
                ttr_nn = int(df.loc[track_of_row == "TT-R", c].notna().sum())
                kpi_avail.append({"column": str(c), "role": role_of(c),
                                  "STO_non_null": sto_nn, "TT-R_non_null": ttr_nn})
        split_basis = {"r4_column": r4_col, "levels": levels, "track_map": track_map,
                       "track_totals": track_totals, "kpi_availability": kpi_avail}

    # ── per-column schema + anomalies ────────────────────────────────────────────
    columns = []
    anomalies = []
    for c in df.columns:
        s = df[c]
        non_null = int(s.notna().sum())
        dtype = str(s.dtype)
        role = role_of(c)
        col_entry = {"name": str(c), "role": role, "dtype": dtype, "non_null": non_null}
        col_anoms = []

        # mixed-type: object column whose non-null values are mostly numeric
        if dtype == "object" and non_null:
            nn = s.dropna()
            frac_num = float(pd.to_numeric(nn, errors="coerce").notna().mean())
            if 0.5 <= frac_num < 1.0:
                msg = (f"{c}: mixed-type (object dtype, "
                       f"{int(frac_num*len(nn))}/{len(nn)} values numeric) — hand to PREP for coercion")
                col_anoms.append(msg)
                anomalies.append(msg)

        # track-dependent NULL pattern (present in one track, absent in the other)
        if track_of_row is not None:
            sto_nn = int(s[track_of_row == "STO"].notna().sum())
            ttr_nn = int(s[track_of_row == "TT-R"].notna().sum())
            sto_tot = int((track_of_row == "STO").sum())
            ttr_tot = int((track_of_row == "TT-R").sum())
            if sto_nn == 0 and ttr_nn > 0:
                anomalies.append(f"{c} ({role}): absent for STO ({sto_tot} rows), "
                                 f"present for TT-R — track-dependent, expected")
            elif ttr_nn == 0 and sto_nn > 0:
                anomalies.append(f"{c} ({role}): absent for TT-R ({ttr_tot} rows), "
                                 f"present for STO — track-dependent, expected")
            else:
                # within-track genuine missingness on a KPI-ish column
                if role in {"R7-awareness", "R7-engagement", "R7-conversion"}:
                    if 0 < sto_nn < sto_tot:
                        anomalies.append(f"{c} ({role}): within-STO genuine missingness "
                                         f"({sto_nn}/{sto_tot}) — flag for EDA/PREP")
                    if 0 < ttr_nn < ttr_tot:
                        anomalies.append(f"{c} ({role}): within-TT-R genuine missingness "
                                         f"({ttr_nn}/{ttr_tot}) — flag for EDA/PREP")
        # optional R9 partial gap
        if role == "R9" and non_null < len(s):
            anomalies.append(f"{c} (R9 optional): {len(s)-non_null} missing "
                             f"({non_null}/{len(s)}) — imputation deferred to PREP")

        if col_anoms:
            col_entry["anomalies"] = col_anoms
        columns.append(col_entry)

    schema = {
        "role_map": role_map,
        "row_count": int(len(df)),
        "join_key": join_key,
        "join_key_unique": join_key_unique,
        "columns": columns,
        "anomalies": anomalies,
        "split_basis": split_basis,
    }

    Path(args.json_out).write_text(json.dumps(schema, indent=2, ensure_ascii=False))
    Path(args.out).write_text(yaml.safe_dump(schema, sort_keys=False, allow_unicode=True))
    log_decision(log_path, "schema_emitted",
                 {"out": str(args.out), "json": str(args.json_out),
                  "n_columns": len(columns), "join_key": join_key,
                  "join_key_unique": join_key_unique,
                  "track_totals": (split_basis or {}).get("track_totals")})
    print(f"DATA_schema written ({len(columns)} cols, join_key={join_key}, "
          f"unique={join_key_unique}) -> {args.out} (+ {args.json_out})")


if __name__ == "__main__":
    main()
