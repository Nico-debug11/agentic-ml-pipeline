#!/usr/bin/env python3
"""profile_dataset.py — deterministic schema/NaN profiler for the DATA block.

DESCRIPTIVE ONLY. This script never assigns roles and never fits anything.
It grounds the agent's comprehension in facts: for the tabular input it reports,
per column, name, dtype, missingness, cardinality, sample values and cheap
structural hints. The agent then reasons about meaning / role / implications /
NaN-semantics (see SKILL.md) and writes the binding into role_map_DATA.json.

This is a COMPREHENSION AID (used by the DATA manager / data-2), not a contract
artifact: its output (profile_DATA.json) is transient and is NOT the schema
handed to EDA — that is DATA_schema.yaml (emit_data_schema.py) folded into
DATA_context.md §2 by the summary worker.

Usage:
    python profile_dataset.py --input <tabular-file> --out profile_DATA.json
Accepts a single .xlsx / .csv / .parquet file (the one tabular DATA input).
"""
import argparse
import json
import sys
from pathlib import Path

try:
    import pandas as pd
    import numpy as np
except ImportError:
    sys.exit("ERROR: pandas/numpy required.")


def load_table(path: Path) -> "pd.DataFrame":
    suf = path.suffix.lower()
    if suf in {".xlsx", ".xlsm", ".xls"}:
        return pd.read_excel(path, sheet_name=0)
    if suf in {".parquet", ".pq"}:
        return pd.read_parquet(path)
    return pd.read_csv(path, low_memory=False)


def _jsonable(v):
    if v is None or (isinstance(v, float) and np.isnan(v)):
        return None
    if isinstance(v, (np.integer,)):
        return int(v)
    if isinstance(v, (np.floating,)):
        return float(v)
    if isinstance(v, (np.bool_,)):
        return bool(v)
    s = str(v)
    return s if len(s) <= 120 else s[:117] + "..."


def profile_column(s: "pd.Series") -> dict:
    n = len(s)
    n_missing = int(s.isna().sum())
    non_null = s.dropna()
    n_unique = int(non_null.nunique())
    dtype = str(s.dtype)

    hints = []
    if n_unique == n and n_missing == 0 and n > 0:
        hints.append("id-like")
    if 0 < n_unique <= 2:
        hints.append("binary")
    if 2 < n_unique <= max(20, int(0.05 * n)):
        hints.append("categorical")
    if pd.api.types.is_numeric_dtype(s):
        hints.append("numeric")
    if pd.api.types.is_datetime64_any_dtype(s):
        hints.append("datetime")
    elif len(non_null):
        sample = non_null.head(50)
        if sample.map(lambda x: isinstance(x, str)).all():
            import warnings
            with warnings.catch_warnings():
                warnings.simplefilter("ignore")
                parsed = pd.to_datetime(sample, errors="coerce")
            if parsed.notna().mean() > 0.8:
                hints.append("datetime-like")
    # mixed-type hint: object column where most non-null values are numeric
    if dtype == "object" and len(non_null):
        num = pd.to_numeric(non_null, errors="coerce")
        frac_num = float(num.notna().mean())
        if 0.5 <= frac_num < 1.0:
            hints.append("mixed-type-numeric")

    out = {
        "name": str(s.name),
        "dtype": dtype,
        "n_rows": n,
        "n_missing": n_missing,
        "non_null": n - n_missing,
        "pct_missing": round(100 * n_missing / n, 2) if n else 0.0,
        "n_unique": n_unique,
        "hints": hints,
        "sample_values": [_jsonable(v) for v in non_null.head(5).tolist()],
    }
    if pd.api.types.is_numeric_dtype(s) and len(non_null):
        out["min"] = _jsonable(non_null.min())
        out["max"] = _jsonable(non_null.max())
    if "categorical" in hints or "binary" in hints:
        vc = non_null.value_counts().head(10)
        out["top_values"] = {str(_jsonable(k)): int(v) for k, v in vc.items()}
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--input", required=True, help="the single tabular DATA file (.xlsx/.csv/.parquet)")
    ap.add_argument("--out", required=True)
    args = ap.parse_args()

    p = Path(args.input)
    if not p.exists() or p.is_dir():
        # structural break: DATA expects ONE tabular file; caller fail-and-diagnoses
        sys.exit(f"ERROR (fail-and-diagnose): expected a single tabular file at {p}")

    df = load_table(p)
    report = {
        "file": str(p),
        "n_rows": int(len(df)),
        "n_cols": int(df.shape[1]),
        "columns": [profile_column(df[c]) for c in df.columns],
    }
    Path(args.out).write_text(json.dumps(report, indent=2, ensure_ascii=False))
    print(f"Profiled {report['n_cols']} columns, {report['n_rows']} rows -> {args.out}")


if __name__ == "__main__":
    main()
