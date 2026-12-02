#!/usr/bin/env python3
"""enumerate_units.py — MODEL manager helper: enumerate the model units.

A model unit = (chosen target_candidate numerator ÷ awareness denominator) × R4
platform segment × registry family. The manager runs this off the inherited
`PREP_context.md` to materialize the per-unit prep-spec/model-agent/diagnosis chains
into the plan (CLAUDE §9). It does NOT fit anything.

Per `model.methodology.md`:
  - Targets are the `target_candidate` columns inherited from PREP (R7
    engagement/conversion sub-roles). The denominator is the R7-awareness KPI
    (tie-break: highest coverage, then reach > impressions > views).
  - A track whose R4 column has >1 level is **segmented** by R4 into one unit per
    level (e.g. TT-R → reel / tiktok); a single-level track yields one unit
    (platform_segment = none).
  - A numerator that is **structurally dead on a track** (100% NA or 100% sentinel
    na_fill) is **skipped + logged** (by design — e.g. STO likes/comments, TT-R
    total_clicks).
  - Current scope models ONE numerator per track-segment (the canonical one for the
    family), with the tie-break logged; `--max-numerators-per-segment` widens scope.
  - If no unit survives at all → structural break (caller fail-and-diagnoses).

Resolves everything BY ROLE — no hard-coded column names. Numerator tie-break is a
declared, overridable, LOGGED scope choice (CLAUDE §7: names illustrative).

Usage:
  python enumerate_units.py --prep-context <PREP_context.md|role_map.json> \
    --data-root <pipeline-data dir> [--tracks-json '{"STO":"...","TT-R":"..."}'] \
    --families fhrf --numerator-priority likes,total_clicks,comments \
    [--max-numerators-per-segment 1] [--unit-id-map '{"reel":"reels",...}'] \
    --out model_units.json --decision-log <decision_log_MODEL.jsonl>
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
from model_common import (load_prep_context, resolve_path, cols_for_role,
                          numerator_candidates, awareness_candidates,
                          AWARENESS_ORDER, log_decision)


def _slug(s):
    return re.sub(r"_+", "_", re.sub(r"[^a-z0-9]+", "_", str(s).lower())).strip("_")


def usable_coverage(series, na_fill):
    """Fraction of finite, non-sentinel values."""
    s = series.copy()
    if na_fill not in (None, "none", "None", ""):
        try:
            s = s.replace(na_fill, np.nan)
        except Exception:
            pass
    s = pd.to_numeric(s, errors="coerce")
    return float(np.isfinite(s).mean()) if len(s) else 0.0


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--prep-context", required=True)
    ap.add_argument("--data-root", default=".")
    ap.add_argument("--tracks-json", default=None,
                    help='optional {"TRACK":"parquet"} override; else derived from PREP_context paths')
    ap.add_argument("--families", default="fhrf")
    ap.add_argument("--numerator-priority", default="likes,total_clicks,comments,shares,saves",
                    help="tie-break order (by name) among alive same-track numerators; logged scope choice")
    ap.add_argument("--max-numerators-per-segment", type=int, default=1)
    ap.add_argument("--unit-id-map", default=None,
                    help='optional {"R4-LEVEL":"slug"} for friendly unit ids; else generic sanitized slug')
    ap.add_argument("--out", required=True)
    ap.add_argument("--decision-log", required=True)
    args = ap.parse_args()

    role_map, tracks_detail = load_prep_context(args.prep_context)
    if not tracks_detail:
        sys.exit("ERROR (fail-and-diagnose): PREP_context has no tracks_detail "
                 "(needed for per-track NA/target contract).")
    families = [f.strip() for f in args.families.split(",") if f.strip()]
    num_priority = [c.strip() for c in args.numerator_priority.split(",") if c.strip()]
    id_map = json.loads(args.unit_id_map) if args.unit_id_map else {}
    track_paths = json.loads(args.tracks_json) if args.tracks_json else {}

    r4_cols = cols_for_role(role_map, "R4")
    if not r4_cols:
        sys.exit("ERROR (fail-and-diagnose): no R4 (content-type) role in role_map — "
                 "cannot determine platform segmentation.")
    r4_col = r4_cols[0]
    num_cands_all = numerator_candidates(role_map)
    awareness_all = awareness_candidates(role_map)
    if not num_cands_all:
        sys.exit("ERROR (fail-and-diagnose): no R7 engagement/conversion numerator in role_map.")
    if not awareness_all:
        sys.exit("ERROR (fail-and-diagnose): no R7-awareness denominator in role_map.")

    units, skipped = [], []
    for track, td in tracks_detail.items():
        ppath = track_paths.get(track) or resolve_path(td.get("path"), args.data_root)
        if not ppath or not Path(ppath).exists():
            sys.exit(f"ERROR (fail-and-diagnose): track '{track}' parquet not found "
                     f"(declared: {td.get('path')}, resolved: {ppath}).")
        df = pd.read_parquet(ppath)
        colmeta = td.get("columns", {})

        # target_candidate numerators present in this track's contract
        track_numerators = [c for c in num_cands_all
                            if colmeta.get(c, {}).get("target_candidate")]
        # R4 segmentation: >1 level → one segment per level; else single "none"
        levels = sorted(df[r4_col].dropna().astype(str).unique().tolist()) if r4_col in df else []
        segments = [(lvl, df[df[r4_col].astype(str) == lvl]) for lvl in levels] if len(levels) > 1 \
            else [("none", df)]

        # pick the awareness denominator for this track (highest coverage; tie by order)
        den_scored = []
        for d in awareness_all:
            if d in df.columns:
                cov = usable_coverage(df[d], colmeta.get(d, {}).get("na_fill"))
                if cov > 0:
                    rank = AWARENESS_ORDER.index(d) if d in AWARENESS_ORDER else len(AWARENESS_ORDER)
                    den_scored.append((-cov, rank, d))
        if not den_scored:
            skipped.append({"track": track, "reason": "no alive R7-awareness denominator"})
            log_decision(args.decision_log, "skip_track", {"track": track,
                         "reason": "no alive awareness denominator"}, worker="enumerate_units")
            continue
        den_scored.sort()
        denominator = den_scored[0][2]
        den_role = role_map[denominator]

        for seg_level, df_seg in segments:
            # alive numerators on this segment (non-sentinel-finite coverage > 0)
            alive = []
            for c in track_numerators:
                if c not in df_seg.columns:
                    continue
                cov = usable_coverage(df_seg[c], colmeta.get(c, {}).get("na_fill"))
                if cov <= 0:
                    skipped.append({"track": track, "segment": seg_level, "target": c,
                                    "reason": "structurally dead (100% NA/sentinel on track-segment)"})
                    log_decision(args.decision_log, "skip_dead_target",
                                 {"track": track, "segment": seg_level, "target": c,
                                  "role": role_map[c], "coverage": cov}, worker="enumerate_units")
                else:
                    alive.append((c, cov))
            if not alive:
                continue
            # tie-break: numerator-priority order first, then coverage desc
            def keyfn(t):
                c, cov = t
                pr = num_priority.index(c) if c in num_priority else len(num_priority)
                return (pr, -cov)
            alive.sort(key=keyfn)
            chosen = alive[:max(1, args.max_numerators_per_segment)]
            log_decision(args.decision_log, "numerator_tiebreak",
                         {"track": track, "segment": seg_level,
                          "alive_numerators": [{"col": c, "role": role_map[c], "coverage": round(cov, 3)} for c, cov in alive],
                          "chosen": [c for c, _ in chosen],
                          "rule": f"priority={num_priority} then coverage; scope={args.max_numerators_per_segment}/segment"},
                         worker="enumerate_units")

            for num_col, num_cov in chosen:
                for fam in families:
                    if seg_level == "none":
                        base = _slug(track)
                    else:
                        base = id_map.get(seg_level) or _slug(f"{track}_{seg_level}")
                    uid = f"{base}_{fam}"
                    units.append({
                        "id": uid, "track": track, "parquet": ppath,
                        "platform_segment": seg_level, "r4_col": r4_col,
                        "family": fam,
                        "numerator_col": num_col, "numerator_role": role_map[num_col],
                        "denominator_col": denominator, "denominator_role": den_role,
                        "formula": f"{num_col} / {denominator}",
                        "n_rows": int(len(df_seg)),
                        "numerator_coverage": round(num_cov, 3),
                    })

    out = {"n_units": len(units), "families": families,
           "tracks": list(tracks_detail.keys()),
           "r4_col": r4_col, "role_map": role_map,
           "units": units, "skipped": skipped}
    Path(args.out).parent.mkdir(parents=True, exist_ok=True)
    Path(args.out).write_text(json.dumps(out, indent=2, ensure_ascii=False))
    log_decision(args.decision_log, "enumerate_done",
                 {"n_units": len(units), "unit_ids": [u["id"] for u in units],
                  "n_skipped": len(skipped), "out": args.out}, worker="enumerate_units")

    if not units:
        sys.exit("ERROR (fail-and-diagnose): no surviving model unit (all targets dead/absent).")
    print(f"Enumerated {len(units)} unit(s); skipped {len(skipped)} -> {args.out}")
    for u in units:
        print(f"  unit {u['id']}: {u['track']}/{u['platform_segment']} "
              f"target={u['formula']} ({u['numerator_role']}÷{u['denominator_role']}) rows={u['n_rows']}")
    for s in skipped:
        print(f"  skip: {s.get('target','*')} [{s.get('track')}/{s.get('segment','*')}] — {s['reason']}")


if __name__ == "__main__":
    main()
