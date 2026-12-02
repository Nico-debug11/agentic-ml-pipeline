#!/usr/bin/env python3
"""inventory_videos.py — raw-video inventory + R1 linkage for the DATA block (`data-3`).

DATA does NOT extract video features (that is FE). It only (1) inventories the
raw video files and (2) checks how well they LINK to the table via the R1 key.

Writes the CONTRACT artifact DATA_video_linkage.md (markdown, folded into
DATA_context.md §3 by the summary worker) plus a .json sidecar consumed by the
summary emitter. The R1 column is resolved BY ROLE upstream and passed in here.

  - video folder absent  -> conditional-skip + log (NOT a failure).
  - videos present but 0% R1 linkage -> structural break -> fail-and-diagnose.

Usage:
  python inventory_videos.py --videos <dir> --r1-col <name-of-R1-key> \
      --dataset <tabular-file> --out DATA_video_linkage.md \
      --json-out video_linkage_DATA.json --decision-log decision_log_DATA.jsonl
"""
import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

VIDEO_EXTS = {".mp4", ".mov", ".avi", ".mkv", ".m4v", ".webm"}


def log_decision(log_path: Path, kind: str, detail: dict):
    rec = {"ts": datetime.now(timezone.utc).isoformat(), "block": "DATA",
           "worker": "data-3", "kind": kind, **detail}
    with open(log_path, "a") as f:
        f.write(json.dumps(rec, ensure_ascii=False) + "\n")


def load_keys(dataset: Path, r1_col: str):
    import pandas as pd
    suf = dataset.suffix.lower()
    if suf in {".xlsx", ".xlsm", ".xls"}:
        df = pd.read_excel(dataset, sheet_name=0)
    elif suf in {".parquet", ".pq"}:
        df = pd.read_parquet(dataset)
    else:
        df = pd.read_csv(dataset, low_memory=False)
    if r1_col not in df.columns:
        sys.exit(f"ERROR (fail-and-diagnose): R1 column '{r1_col}' not in {dataset}")
    keys = df[r1_col].dropna().astype(str)
    return set(keys), int(keys.is_unique), int(df[r1_col].duplicated().sum())


def render_md(report: dict) -> str:
    L = ["# DATA_video_linkage.md", "",
         f"<!-- data-3 worker, {datetime.now(timezone.utc).date().isoformat()} -->", ""]
    if report["status"] == "skipped":
        L += [f"- **skipped**: {report['reason']} (optional source — conditional-skip + log)", ""]
        return "\n".join(L)
    lk = report["linkage"]
    L += ["| Metric | Value |", "|--------|-------|",
          f"| R1 column | `{report['r1_col']}` |",
          f"| Join-key unique | {bool(report['join_key_unique'])} (dup rows: {report['n_duplicate_keys']}) |",
          f"| Total video files in corpus | {report['n_videos']} |",
          f"| Unique dataset keys (R1) | {report['n_dataset_keys']} |",
          f"| Rows with matching video | {lk['n_matched']} ({lk['coverage_pct']}%) |",
          f"| Rows without video | {lk['n_rows_unmatched']} |",
          f"| Orphan videos (not in table) | {lk['n_videos_orphaned']} |", "",
          "Counts are reported, never silently dropped. The video corpus is immutable input.", ""]
    return "\n".join(L)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--videos", required=True)
    ap.add_argument("--dataset", required=True)
    ap.add_argument("--r1-col", required=True,
                    help="name of the R1 key column (resolved BY ROLE upstream)")
    ap.add_argument("--out", required=True, help="DATA_video_linkage.md (contract artifact)")
    ap.add_argument("--json-out", required=True, help="video_linkage_DATA.json sidecar")
    ap.add_argument("--decision-log", required=True)
    ap.add_argument("--match-stem", action="store_true",
                    help="force matching the dataset key against the file STEM (no extension)")
    ap.add_argument("--match-name", action="store_true",
                    help="force matching against the full file name (with extension)")
    args = ap.parse_args()

    log_path = Path(args.decision_log)
    log_path.parent.mkdir(parents=True, exist_ok=True)
    vdir = Path(args.videos)

    if not vdir.exists():
        report = {"status": "skipped", "reason": f"video folder absent: {vdir}",
                  "n_videos": 0, "linkage": None}
        Path(args.json_out).write_text(json.dumps(report, indent=2, ensure_ascii=False))
        Path(args.out).write_text(render_md(report))
        log_decision(log_path, "conditional_skip", {"reason": report["reason"]})
        print(f"SKIP (logged): no video folder at {vdir}")
        return

    videos = [f for f in vdir.rglob("*") if f.suffix.lower() in VIDEO_EXTS]
    stem_keys = {f.stem for f in videos}
    name_keys = {f.name for f in videos}
    keys, unique, n_dup = load_keys(Path(args.dataset), args.r1_col)

    # Choose the match mode. Forcing wins; otherwise auto-pick the higher-coverage
    # mode (the R1 key may or may not carry the file extension) and log it — this
    # prevents a false fail-and-diagnose from merely guessing the wrong mode.
    cov_stem = len(keys & stem_keys)
    cov_name = len(keys & name_keys)
    if args.match_stem:
        mode = "stem"
    elif args.match_name:
        mode = "filename"
    else:
        mode = "stem" if cov_stem >= cov_name else "filename"
        log_decision(log_path, "match_mode_autopicked",
                     {"mode": mode, "matched_stem": cov_stem, "matched_name": cov_name})
    video_keys = stem_keys if mode == "stem" else name_keys

    matched = keys & video_keys
    coverage = round(100 * len(matched) / len(keys), 2) if keys else 0.0
    report = {
        "status": "ok", "videos_dir": str(vdir), "r1_col": args.r1_col,
        "join_key_unique": unique, "n_duplicate_keys": n_dup,
        "n_videos": len(videos), "n_dataset_keys": len(keys),
        "match_mode": mode,
        "linkage": {
            "n_matched": len(matched), "coverage_pct": coverage,
            "n_rows_unmatched": len(keys - video_keys),
            "n_videos_orphaned": len(video_keys - keys),
            "sample_rows_unmatched": sorted(keys - video_keys)[:10],
            "sample_videos_orphaned": sorted(video_keys - keys)[:10],
        },
    }
    Path(args.json_out).write_text(json.dumps(report, indent=2, ensure_ascii=False))
    Path(args.out).write_text(render_md(report))
    log_decision(log_path, "video_linkage",
                 {"n_videos": len(videos), "n_dataset_keys": len(keys),
                  "coverage_pct": coverage, "match_mode": report["match_mode"]})
    print(f"Videos: {len(videos)} | coverage {coverage}% "
          f"({len(matched)}/{len(keys)} rows) -> {args.out}")
    if coverage == 0.0 and videos:
        log_decision(log_path, "fail_and_diagnose",
                     {"reason": "videos present but 0% R1 linkage — check R1 / --match-stem"})
        print("ERROR (fail-and-diagnose): videos present but 0% linkage.", file=sys.stderr)
        sys.exit(2)


if __name__ == "__main__":
    main()
