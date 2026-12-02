#!/usr/bin/env python3
"""explore_eda.py — descriptive per-track stats aid for the EDA explorers.

COMPREHENSION AID (used by eda-tabular and eda-video to GROUND their findings
prose). Descriptive only: no roles assigned, no values fitted, nothing imputed.
Computes, full-dataset and per track (STO / TT-R): shape + duplicate counts,
missingness map, numeric KPI distributions (median/skew — KPIs are heavily
right-skewed so median + Spearman are the robust statistics), categorical
breakdowns, Spearman correlations vs the R7-awareness role, and the R9 media
features' distributions + missingness. The worker reads this JSON and writes
EDA_tabular_findings.md / EDA_video_findings.md from it — never the reverse.

Roles are resolved BY ROLE from the inherited role_map (suffix-encoded, e.g.
R7-awareness). It reads the ORIGINAL tabular file by role and derives the track
from R4 itself — it runs in PARALLEL with the split (DAG: depends_on []), so it
does not depend on the standardized parquet.

Usage:
  python explore_eda.py --input <tabular-file> --role-map <role_map.json> \
      [--track-map track_map.json] --out eda_stats.json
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

TRACK_COL = "__track__"


def norm_role_map(raw):
    return {str(c): (v if isinstance(v, str) else (v or {}).get("role")) for c, v in raw.items()}


def load_table(path: Path):
    suf = path.suffix.lower()
    if suf in {".xlsx", ".xlsm", ".xls"}:
        return pd.read_excel(path, sheet_name=0)
    if suf in {".parquet", ".pq"}:
        return pd.read_parquet(path)
    return pd.read_csv(path, low_memory=False)


def infer_track(level: str) -> str:
    s = str(level).lower()
    return "STO" if ("story" in s or "stories" in s) else "TT-R"


def num_summary(s):
    s = pd.to_numeric(s, errors="coerce").dropna()
    if not len(s):
        return None
    return {"n": int(len(s)), "median": float(np.median(s)),
            "mean": float(s.mean()), "skew": float(s.skew()) if len(s) > 2 else None,
            "max": float(s.max())}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--input", required=True, help="the single tabular DATA file (original names)")
    ap.add_argument("--role-map", required=True)
    ap.add_argument("--track-map", default=None)
    ap.add_argument("--out", required=True)
    args = ap.parse_args()

    df = load_table(Path(args.input))
    rm = norm_role_map(json.loads(Path(args.role_map).read_text()))
    role_of = {c: rm.get(c) for c in df.columns}

    # derive the track from R4 (the explorer runs in parallel with the split)
    r4 = next((c for c in df.columns if role_of.get(c) == "R4"), None)
    if not r4:
        sys.exit("ERROR (fail-and-diagnose): no R4 column to derive tracks")
    track_map = (json.loads(Path(args.track_map).read_text()) if args.track_map
                 else {str(lv): infer_track(lv) for lv in df[r4].dropna().unique()})
    df[TRACK_COL] = df[r4].map(lambda x: track_map.get(str(x), "TT-R"))

    def cols(pred):
        return [c for c in df.columns if c != TRACK_COL and pred(role_of.get(c))]

    awareness = cols(lambda r: r == "R7-awareness")
    kpis = cols(lambda r: (r or "").startswith("R7"))
    r9 = cols(lambda r: r == "R9")
    cats = cols(lambda r: r in {"R3", "R4", "R8", "R8-brand", "R8-industry"})

    out = {"full": {}, "by_track": {}}

    def block(frame):
        b = {"n_rows": int(len(frame)),
             "dup_rows": int(frame.drop(columns=[TRACK_COL], errors="ignore").duplicated().sum()),
             "missingness": {c: round(100 * frame[c].isna().mean(), 2)
                             for c in frame.columns if c != TRACK_COL and frame[c].isna().any()},
             "kpi_distributions": {c: num_summary(frame[c]) for c in kpis},
             "r9_distributions": {c: num_summary(frame[c]) for c in r9},
             "categorical_breakdowns": {c: {str(k): int(v) for k, v in
                                            frame[c].value_counts().head(10).items()} for c in cats}}
        # Spearman vs awareness (robust to right-skew)
        corr = {}
        for aw in awareness:
            a = pd.to_numeric(frame[aw], errors="coerce")
            row = {}
            for c in df.columns:
                if c in (aw, TRACK_COL):
                    continue
                x = pd.to_numeric(frame[c], errors="coerce")
                pair = pd.concat([a, x], axis=1).dropna()
                if len(pair) > 2 and pair.iloc[:, 1].std():
                    r = pair.corr(method="spearman").iloc[0, 1]
                    if pd.notna(r):
                        row[c] = round(float(r), 3)
            corr[aw] = dict(sorted(row.items(), key=lambda kv: abs(kv[1]), reverse=True))
        b["spearman_vs_awareness"] = corr
        return b

    out["full"] = block(df)
    for tk in ("STO", "TT-R"):
        sub = df[df[TRACK_COL] == tk]
        if len(sub):
            out["by_track"][tk] = block(sub)

    Path(args.out).write_text(json.dumps(out, indent=2, ensure_ascii=False, default=str))
    print(f"EDA stats: full n={out['full']['n_rows']}, tracks={list(out['by_track'])}, "
          f"awareness={awareness}, #kpi={len(kpis)}, #r9={len(r9)} -> {args.out}")


if __name__ == "__main__":
    main()
