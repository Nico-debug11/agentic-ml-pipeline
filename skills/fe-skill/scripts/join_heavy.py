#!/usr/bin/env python3
"""join_heavy.py — per-track R1 join of a split dataset with the heavy-feature files.

The `fe-join-{sto,ttr}` worker. Left-joins every heavy-feature file onto ONE
split parquet by the **R1 key (resolved by role)** and reconciles, writing the
transient `{stories,reels_tiktok}_joined.parquet` + a join report.

POLICY (fe.methodology.md / CLAUDE §10 — schema contract: fixed names, OPTIONAL
presence):
  - heavy file/folder ABSENT          -> conditional-skip + log (light-only: write the base as _joined).
  - an expected contract column ABSENT -> skip+log (the built feature it feeds will skip).
  - EXTRA / pass-through heavy columns -> carried through (NOT an error — BERT-5, tone, audio,
    similarity, hook, … are pass-through by design).
  - structural breaks -> fail-and-diagnose: R1 missing, R1 not unique on the heavy side (not 1:1),
    join changes the base row count (rows not preserved).

Usage:
  python join_heavy.py --base <.../output/data/stories.parquet> \
      --heavy-dir <.../input/csv/heavy_features> --r1-col <R1-name> \
      --out <.../output/data/stories_joined.parquet> --report join_report_FE_sto.json \
      [--contract heavy_contract.json]
"""
import argparse
import json
import re
import sys
from pathlib import Path

try:
    import pandas as pd
except ImportError:
    sys.exit("ERROR: pandas/pyarrow required.")


def load_any(path: Path):
    suf = path.suffix.lower()
    if suf in {".parquet", ".pq"}:
        return pd.read_parquet(path)
    if suf in {".xlsx", ".xlsm", ".xls"}:
        return pd.read_excel(path, sheet_name=0)
    return pd.read_csv(path, low_memory=False)


def norm_key(v):
    """Canonical string form of an R1 key, robust to dtype drift between base and heavy
    (xlsx reads big numeric ids as float64, csv as int64: 123456789012345.0 vs
    123456789012345 must join). Integral floats collapse to their integer string."""
    if pd.isna(v):
        return None
    if isinstance(v, float) and v.is_integer():
        return str(int(v))
    return str(v).strip()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", required=True, help="ONE split parquet (stories.parquet / reels_tiktok.parquet)")
    ap.add_argument("--heavy-dir", required=True)
    ap.add_argument("--r1-col", required=True, help="the R1 join-key column (resolved by role)")
    ap.add_argument("--out", required=True)
    ap.add_argument("--report", required=True)
    ap.add_argument("--contract", default=None, help="optional heavy_contract.json (expected col names; informational)")
    args = ap.parse_args()

    r1 = args.r1_col
    Path(args.out).parent.mkdir(parents=True, exist_ok=True)
    Path(args.report).parent.mkdir(parents=True, exist_ok=True)
    base = load_any(Path(args.base))
    if r1 not in base.columns:
        sys.exit(f"ERROR (fail-and-diagnose): R1 column '{r1}' not in base {args.base}")
    base_rows = len(base)
    report = {"base_rows": base_rows, "r1_col": r1, "joined_files": [], "skipped_files": [],
              "absent_contract_columns": [], "match_rate": 1.0, "unmatched_rows": 0}

    hdir = Path(args.heavy_dir)
    if not hdir.exists():
        report["skipped_files"].append({"dir": str(hdir), "reason": "heavy folder absent (conditional-skip)"})
        base.to_parquet(args.out, index=False)
        Path(args.report).write_text(json.dumps(report, indent=2, ensure_ascii=False))
        print(f"SKIP (logged): no heavy folder. Light-only base ({base_rows} rows) -> {args.out}")
        return

    contract = json.loads(Path(args.contract).read_text()) if args.contract and Path(args.contract).exists() else {}
    expected_all = {c for cols in contract.values() for c in cols} if contract else set()

    JK = "__r1_join_key__"                     # normalized join key (dtype-safe, see norm_key)
    out = base.copy()
    out[JK] = out[r1].map(norm_key)
    base_keys = set(out[JK].dropna())
    worst_match = 1.0
    n_joined = 0
    heavy_files = [f for f in sorted(hdir.iterdir())
                   if f.suffix.lower() in {".csv", ".parquet", ".pq", ".xlsx"}]
    for hf in heavy_files:
        h = load_any(hf)
        # Normalize heavy column names with the EXACT canonical() rule of the EDA
        # standardization (split_and_standardize.py): strip/lower, whitespace & dashes
        # -> "_", strip every char outside [0-9a-z_], collapse "_". Done BEFORE any
        # comparison: a heavy column that also lives in the (already canonical) base is
        # then recognized and skipped (the base wins — e.g. "Duration (s)" ->
        # "duration_s") instead of re-entering as a near-duplicate. Heavy contract
        # names are already snake_case (no-op for them); renames are reported.
        def _canon(name):
            s = str(name).strip().lower()
            s = re.sub(r"[\s\-]+", "_", s)
            s = re.sub(r"[^0-9a-z_]+", "", s)
            return re.sub(r"_+", "_", s).strip("_") or "unnamed"
        ren = {c: _canon(c) for c in h.columns if _canon(c) != str(c)}
        if ren:
            targets = list(ren.values())
            clash = sorted({t for t in targets
                            if targets.count(t) > 1 or t in (set(map(str, h.columns)) - set(ren))})
            if clash:
                sys.exit(f"ERROR (fail-and-diagnose): heavy column-name normalization "
                         f"collides inside {hf.name}: {clash}")
            h = h.rename(columns=ren)
            report.setdefault("normalized_heavy_columns", {})[hf.name] = ren
        if r1 not in h.columns:
            sys.exit(f"ERROR (fail-and-diagnose): heavy file {hf.name} lacks R1 key '{r1}'")
        h[JK] = h[r1].map(norm_key)
        h = h[h[JK].notna()]                   # null keys can never match a base row
        if h[JK].duplicated().any():
            sys.exit(f"ERROR (fail-and-diagnose): heavy file {hf.name} R1 not unique (join not 1:1)")
        matched = len(base_keys & set(h[JK]))
        # PER-TRACK selection (fe.methodology: heavy files are per-track, joined ON R1). A heavy file
        # with ZERO R1 overlap belongs to ANOTHER track -> skip+log. Joining it would not only add its
        # columns as all-NaN but, sorted-first, SHADOW the matching file's real values for shared column
        # names (c not in out.columns) -> the matching track's heavy features silently NaN-poisoned.
        if matched == 0:
            report["skipped_files"].append({"file": hf.name,
                "reason": "no R1 overlap with this base (other-track heavy file)"})
            continue
        # carry every genuine heavy column (pass-through) but DROP index/junk cols (e.g. 'Unnamed: 0')
        add = [c for c in h.columns if c not in (r1, JK) and c not in out.columns
               and not str(c).lower().startswith("unnamed")]
        worst_match = min(worst_match, matched / base_rows if base_rows else 1.0)
        out = out.merge(h[[JK] + add], on=JK, how="left", validate="m:1")
        if len(out) != base_rows:
            sys.exit(f"ERROR (fail-and-diagnose): join with {hf.name} changed row count {base_rows}->{len(out)}")
        n_joined += 1
        report["joined_files"].append({"file": hf.name, "added_columns": add, "match_in_base": matched})
    if n_joined == 0:                                   # no heavy file matches this base -> light-only
        report["skipped_files"].append({"dir": str(hdir),
            "reason": "no heavy file overlaps this base on R1 (light-only)"})

    if expected_all:
        absent = sorted(expected_all - set(out.columns))
        report["absent_contract_columns"] = absent  # skip+log (their built features skip)

    report["match_rate"] = round(worst_match, 4)
    report["unmatched_rows"] = int(round((1 - worst_match) * base_rows))
    out = out.drop(columns=[JK])
    out.to_parquet(args.out, index=False)
    Path(args.report).write_text(json.dumps(report, indent=2, ensure_ascii=False))
    print(f"Joined {len(report['joined_files'])} heavy file(s); rows preserved at {base_rows}; "
          f"match_rate {report['match_rate']}; absent contract cols: "
          f"{len(report['absent_contract_columns'])} -> {args.out}")


if __name__ == "__main__":
    main()
