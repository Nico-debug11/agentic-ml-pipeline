#!/usr/bin/env python3
"""preflight.py — deterministic, read-only START-CONDITIONS check for a deploy.

Run by the DATA Manager as part of its input inspection (planning aid), BEFORE any
worker is spawned: it certifies that `input/` is launchable and fails FAST with a
human message instead of letting the pipeline crash mid-run. It validates against
`input/DEPLOY_NOTES.md` when its `applies_when` fingerprint matches the input.

Checks (read-only; writes only findings/preflight_report.json):
  HARD (exit 2 — the pipeline cannot start):
    - a tabular BASE file exists in input/csv/ (xlsx/csv, outside heavy_features/)
    - the base has rows
    - every heavy file carries the R1 'filename' key, unique after normalization
  SOFT (reported, never fatal — the pipeline handles them by design):
    - heavy folder absent (light-only run)
    - base<->heavy key overlap estimate (normalized — dtype-proof)
    - expected tracks (DEPLOY_NOTES.tracks_expected) vs the base content-type levels
    - video corpus presence + filename-match estimate

Usage:
  python preflight.py --data-root <pipeline-data> [--out <findings/preflight_report.json>]
"""
import argparse
import json
import re
import sys
from pathlib import Path

try:
    import pandas as pd
    import yaml
except ImportError:
    sys.exit("ERROR: pandas/pyyaml required.")


def norm_key(v):
    if pd.isna(v):
        return None
    if isinstance(v, float) and v.is_integer():
        return str(int(v))
    return str(v).strip()


def load_any(path, nrows=None):
    if path.suffix.lower() in {".xlsx", ".xlsm", ".xls"}:
        return pd.read_excel(path, sheet_name=0, nrows=nrows)
    if path.suffix.lower() == ".parquet":
        df = pd.read_parquet(path)
        return df.head(nrows) if nrows is not None else df
    return pd.read_csv(path, low_memory=False, nrows=nrows)


def find_col(df, candidates):
    low = {str(c).strip().lower().replace(" ", "_"): c for c in df.columns}
    for cand in candidates:
        if cand in low:
            return low[cand]
    return None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--data-root", required=True)
    ap.add_argument("--out", default=None)
    args = ap.parse_args()
    root = Path(args.data_root)
    rep = {"hard_failures": [], "warnings": [], "info": {}}

    # ── base tabular file ──────────────────────────────────────────────────────
    csv_dir = root / "input" / "csv"
    bases = [f for f in (csv_dir.glob("*.xlsx") if csv_dir.exists() else [])] + \
            [f for f in (csv_dir.glob("*.csv") if csv_dir.exists() else [])]
    bases = [f for f in bases if not f.name.startswith(".")]
    if not bases:
        rep["hard_failures"].append("no tabular BASE file (xlsx/csv) in input/csv/ — the pipeline cannot start")
        base = None
    else:
        base_path = sorted(bases)[0]
        if len(bases) > 1:
            rep["warnings"].append(
                f"{len(bases)} base files in input/csv/ ({', '.join(sorted(f.name for f in bases))}) — "
                f"checked only {base_path.name} (first in alphabetical order); keep ONE base file so "
                "DATA has no ambiguity")
        base = load_any(base_path)
        rep["info"]["base_file"] = base_path.name
        rep["info"]["base_rows"] = int(len(base))
        rep["info"]["base_columns"] = [str(c) for c in base.columns]
        if len(base) == 0:
            rep["hard_failures"].append(f"base file {base_path.name} has 0 rows")

    # ── deploy notes fingerprint ───────────────────────────────────────────────
    notes_path = root / "input" / "DEPLOY_NOTES.md"
    notes, applies = None, False
    if notes_path.exists():
        text = notes_path.read_text()
        try:
            notes = yaml.safe_load(text.split("---", 2)[1]) or {}
        except Exception:
            notes = {}
        cond = (notes.get("applies_when") or {})
        want_heavy = cond.get("heavy_file_present")
        heavy_dir = root / "input" / "csv" / "heavy_features"
        applies = bool(want_heavy) and (heavy_dir / str(want_heavy)).exists()
        rep["info"]["deploy_notes"] = {"present": True, "applies": applies,
                                       "deploy": notes.get("deploy")}
        if not applies:
            rep["warnings"].append("DEPLOY_NOTES.md present but its applies_when fingerprint does not "
                                   "match the current input — notes will be ignored (logged)")
    else:
        rep["info"]["deploy_notes"] = {"present": False, "applies": False}

    # ── heavy files: R1 presence + uniqueness + overlap with base ─────────────
    heavy_dir = root / "input" / "csv" / "heavy_features"
    heavies = sorted(heavy_dir.glob("*.csv")) + sorted(heavy_dir.glob("*.parquet")) \
        if heavy_dir.exists() else []
    heavies = [f for f in heavies if not f.name.startswith(".")]
    if not heavies:
        rep["warnings"].append("no heavy-feature file — the run will be light-only (conditional-skip)")
    base_keys = None
    if base is not None:
        fcol = find_col(base, ["filename"])
        rep["info"]["base_filename_column"] = str(fcol) if fcol else None
        if fcol is not None:
            base_keys = set(base[fcol].map(norm_key).dropna())
    rep["info"]["heavy_files"] = []
    for hf in heavies:
        h = load_any(hf)
        entry = {"file": hf.name, "rows": int(len(h)), "columns": int(h.shape[1])}
        if "filename" not in h.columns:
            rep["hard_failures"].append(f"heavy file {hf.name} lacks the R1 'filename' key")
        else:
            keys = h["filename"].map(norm_key).dropna()
            entry["r1_unique"] = bool(keys.is_unique)
            if not keys.is_unique:
                rep["hard_failures"].append(f"heavy file {hf.name}: R1 not unique (join would not be 1:1)")
            if base_keys is not None:
                ov = len(base_keys & set(keys))
                entry["base_overlap_rows"] = ov
                entry["base_overlap_pct"] = round(100 * ov / max(len(base_keys), 1), 1)
        rep["info"]["heavy_files"].append(entry)
    if base_keys is not None and heavies and \
            all((e.get("base_overlap_rows") or 0) == 0 for e in rep["info"]["heavy_files"]):
        rep["warnings"].append("NO heavy file overlaps the base on the normalized R1 key — check that "
                               "base and heavy belong to the same delivery")

    # ── expected tracks vs base content-type levels ────────────────────────────
    if base is not None:
        tcol = find_col(base, ["type_of_content", "content_type", "type"])
        if tcol is not None:
            levels = sorted(str(v) for v in base[tcol].dropna().unique())
            tracks = sorted({"STO" if re.search(r"stor", lv, re.I) else "TT-R" for lv in levels})
            rep["info"]["content_type_levels"] = levels
            rep["info"]["tracks_inferred"] = tracks
            expected = (notes or {}).get("applies_when", {}).get("tracks_expected") if applies else None
            if expected and sorted(expected) != tracks:
                rep["warnings"].append(f"tracks inferred from the base {tracks} differ from "
                                       f"DEPLOY_NOTES tracks_expected {sorted(expected)}")
            if tracks != ["STO", "TT-R"]:
                rep["info"]["single_track"] = True
                rep["warnings"].append(f"single-track deploy detected ({tracks}) — legitimate per "
                                       "eda.methodology; downstream workers of the absent "
                                       "track will be skipped")

    # ── video corpus ───────────────────────────────────────────────────────────
    vdir = root / "input" / "video"
    vids = [f for f in vdir.iterdir() if f.suffix.lower() in {".mp4", ".mov", ".m4v"}] \
        if vdir.exists() else []
    rep["info"]["video_files"] = len(vids)
    if base_keys is not None and vids:
        stems = {f.stem for f in vids}
        match = len(base_keys & {norm_key(s) for s in stems})
        rep["info"]["video_match_estimate"] = match
        if match == 0:
            rep["warnings"].append("no video filename matches the base R1 keys — video linkage will be "
                                   "0 (logged condition; media features still arrive via the heavy file)")
    elif not vids:
        rep["warnings"].append("no video corpus in input/video/ — video linkage skipped (logged)")

    # ── write + verdict ────────────────────────────────────────────────────────
    out = Path(args.out) if args.out else root / "output" / "findings" / "preflight_report.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    rep["verdict"] = "FAIL" if rep["hard_failures"] else "PASS"
    out.write_text(json.dumps(rep, indent=2, ensure_ascii=False))
    print(f"PREFLIGHT {rep['verdict']} -> {out}")
    for w in rep["warnings"]:
        print(f"  ⚠ {w}")
    for h in rep["hard_failures"]:
        print(f"  ✗ {h}", file=sys.stderr)
    if rep["hard_failures"]:
        sys.exit(2)


if __name__ == "__main__":
    main()
