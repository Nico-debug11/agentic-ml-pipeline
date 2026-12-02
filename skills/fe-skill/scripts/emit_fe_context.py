#!/usr/bin/env python3
"""emit_fe_context.py — the FE `fe-summary` fan-in emitter + self-check.

The enforcement point of the bug-killer. The terminal `fe-summary` worker reads
the two builders' transient outputs (`{stories,reels_tiktok}_built.parquet`) +
`EDA_context.md` (inherited role_map + EDA-split row counts), runs the congruence
check, **promotes** the frames to the final `*_fe.parquet`, and FOLDS everything
into the exact contract of fe.methodology.md "Expected outputs", then runs a
SELF-CHECK that mirrors the FE gate. If it fails it refuses to write
(fail-and-diagnose). If it passes, the gate passes.

CONTRACT (single source of truth = fe.methodology.md):
  frontmatter: block, status, generated_for: PREP, tracks: [STO, TT-R], artifacts
  fixed sections, in order:
    ## 1. Feature inventory per track   (contains the machine-readable yaml block)
    ## 2. Join & build reconciliation
    ## 3. Missing-value / flag map
    ## 4. Forward-pointers to PREP
    ## 5. Anomalies / notes
  machine block: role_map {col: role}; tracks_detail.{STO,TT-R}.{path,row_count,
    join.{key_role,match_rate,unmatched_rows}, feature_count,
    columns[].{name,origin,dtype,role,target_candidate}}

`target_candidate` is recomputed by the ONE pure function (inherit_and_target)
and a stored R7-awareness=true is a hard self-check failure (the historic bug).

Join reconciliation (match_rate / unmatched_rows) is taken VERBATIM from each
track's join report (fe-join-{sto,ttr}'s `join_report_FE_{sto,ttr}.json`). There
is NO silent perfect-join default: if a report is missing/unreadable, or the
emitted stats diverge from it, the self-check refuses to write — so a fabricated
1.0/0 can never poison the PREP handoff (the integrity bug the FE gate catches).
The report path is the explicit flag, else the canonical `findings/` sibling.

Usage:
  python emit_fe_context.py --sto-built <stories_built.parquet> \
      --ttr-built <reels_tiktok_built.parquet> --eda-context <EDA_context.md> \
      --data-out-dir <.../output/data> \
      [--sto-join-report r.json] [--ttr-join-report r.json]  # else auto-found in findings/ \
      --out <.../output/findings/FE_context.md> \
      --decision-log <.../output/findings/decision_log_FE.jsonl>
"""
import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

try:
    import pandas as pd
    import yaml
except ImportError:
    sys.exit("ERROR: pandas/pyyaml required.")

sys.path.insert(0, str(Path(__file__).resolve().parent))
from inherit_and_target import target_candidate  # the SINGLE definition

SECTION_HEADINGS = [
    "## 1. Feature inventory per track",
    "## 2. Join & build reconciliation",
    "## 3. Missing-value / flag map",
    "## 4. Forward-pointers to PREP",
    "## 5. Anomalies / notes",
]
REQUIRED_FM_KEYS = ["block", "status", "generated_for", "tracks", "artifacts"]
CANON_TRACKS = ["STO", "TT-R"]
# TRACKS is narrowed in main() to the tracks PRESENT in EDA_context (single-track deploys:
# an absent track was a logged condition upstream; its workers were skipped via the plan).
TRACKS = list(CANON_TRACKS)
COL_KEYS = ["name", "origin", "dtype", "role", "target_candidate"]

# FE-built feature name -> family (the recipe FIXES these names; not dataset-dependent).
BUILT_FAMILY = {
    **{n: "flag" for n in ["has_human_face", "has_transcription", "is_holiday", "is_working_hours"]},
    **{n: "temporal" for n in ["hour_of_day", "day_of_week", "month", "quarter", "week_of_year",
                               "is_weekend", "time_slot", "days_to_holiday"]},
    **{n: "rolling" for n in ["creator_posts_last_30d", "brand_stories_last_30d", "brand_posts_last_30d"]},
    **{n: "story-group" for n in ["story_group_id", "position_in_group", "n_stories_in_group",
                                  "is_first_in_group", "is_last_in_group"]},
    **{n: "text" for n in ["num_words", "has_question", "mood_score", "personal_score", "length",
                           "n_of_unique_tags", "n_of_emojis", "n_of_not_adv_hashtags", "cta_count",
                           "has_cta_in_caption", "question_count", "adj_count", "adj_density",
                           "superlative_count"]},
}


def log_decision(log_path, kind, detail):
    rec = {"ts": datetime.now(timezone.utc).isoformat(), "block": "FE",
           "worker": "fe-summary", "kind": kind, **detail}
    with open(log_path, "a") as f:
        f.write(json.dumps(rec, ensure_ascii=False) + "\n")


def load_eda(eda_path: Path):
    text = eda_path.read_text()
    block = yaml.safe_load(text.split("```yaml", 1)[1].split("```", 1)[0])
    role_map = block.get("role_map", {})
    present = [t for t in CANON_TRACKS if t in (block.get("tracks") or {})]
    rc = {t: block["tracks"][t].get("row_count") for t in present}
    return role_map, rc, present


def heavy_columns(report):
    """Columns that arrived from the heavy-feature file for this track — the join
    report's `added_columns` (written by fe-join-{sto,ttr}). A built-FAMILY NAME that
    appears here was precomputed OFFLINE by the team (e.g. the story-group columns,
    `num_words`), so it is `heavy_input`, NOT built by FE on this deploy.

    The join report is the authoritative, STRUCTURED provenance signal — the same one
    the FE gate cross-checks (`column_origin_labeling_*`). The `decision_log` is free
    text and worker-dependent (a run may not log a pass-through note at all), so it is
    NOT a reliable provenance source; `added_columns` is."""
    cols = set()
    if isinstance(report, dict):
        for jf in report.get("joined_files", []) or []:
            for c in (jf.get("added_columns") or []):
                cols.add(c)
    return cols


def classify(col, eda_roles, heavy):
    if col in eda_roles:
        return "inherited_eda", eda_roles[col]
    # A built-family NAME is `built` only if FE actually built it on this deploy.
    # If it arrived from the heavy file (join report's added_columns) it is heavy_input.
    if col in BUILT_FAMILY and col not in heavy:
        return "built", BUILT_FAMILY[col]
    return "heavy_input", "heavy_input"


def build_track(df, eda_roles, heavy):
    cols = []
    for c in df.columns:
        origin, role = classify(c, eda_roles, heavy)
        cols.append({"name": c, "origin": origin, "dtype": str(df[c].dtype),
                     "role": role, "target_candidate": target_candidate(role)})
    return cols


def render_machine_block(role_map, detail):
    L = ["```yaml", "role_map:"]
    for c, r in role_map.items():
        L.append(f"  {c}: {r}")
    L.append("tracks_detail:")
    for t in TRACKS:
        d = detail[t]
        L += [f"  {t}:", f"    path: {d['path']}", f"    row_count: {d['row_count']}",
              "    join:", f"      key_role: {d['join']['key_role']}",
              f"      match_rate: {d['join']['match_rate']}",
              f"      unmatched_rows: {d['join']['unmatched_rows']}",
              f"    feature_count: {d['feature_count']}", "    columns:"]
        for col in d["columns"]:
            L.append("    - { " + ", ".join(
                f"{k}: {json.dumps(col[k], ensure_ascii=False)}" for k in COL_KEYS) + " }")
    L.append("```")
    return "\n".join(L)


def na_map(df, cols):
    struct, genuine = [], []
    for c in df.columns:
        pct = round(100 * df[c].isna().mean(), 1)
        if pct >= 99.9:
            struct.append((c, pct))
        elif pct > 0:
            genuine.append((c, pct))
    return struct, genuine


def render(role_map, detail, frames, eda_rc):
    fm = {"block": "FE", "status": "OK", "generated_for": "PREP", "tracks": TRACKS,
          "artifacts": [detail[t]["path"] for t in TRACKS]}
    L = ["---", yaml.safe_dump(fm, sort_keys=False, allow_unicode=True).strip(), "---", "",
         "# FE Context — handoff to PREP", "",
         "> Assembled by `fe-summary` (terminal fan-in); generation timestamps live in the decision "
         "log, keeping this context byte-identical across re-runs. "
         "`*_built.parquet` promoted to `*_fe.parquet`; transient intermediates folded here. "
         "target_candidate is a pure function of the R7 sub-role (R7-awareness denominator = false).", "",
         SECTION_HEADINGS[0], "", render_machine_block(role_map, detail), ""]

    # § 2
    L += [SECTION_HEADINGS[1], ""]
    for t in TRACKS:
        d = detail[t]
        L.append(f"- **{t}**: {d['row_count']} rows (EDA split: {eda_rc[t]}, "
                 f"match: {d['row_count'] == eda_rc[t]}); join on R1 match_rate "
                 f"{d['join']['match_rate']}, unmatched {d['join']['unmatched_rows']}; "
                 f"{d['feature_count']} columns "
                 f"({sum(1 for c in d['columns'] if c['origin']=='built')} built, "
                 f"{sum(1 for c in d['columns'] if c['origin']=='inherited_eda')} inherited, "
                 f"{sum(1 for c in d['columns'] if c['origin']=='heavy_input')} heavy).")
    L.append("")

    # § 3
    L += [SECTION_HEADINGS[2], ""]
    for t in TRACKS:
        struct, genuine = na_map(frames[t], detail[t]["columns"])
        L.append(f"- **{t}** structural NA (100%): "
                 + (", ".join(f"`{c}`" for c, _ in struct) if struct else "none")
                 + " | genuine/partial NA: "
                 + (", ".join(f"`{c}` ({p}%)" for c, p in genuine) if genuine else "none"))
    L += ["- Built flags (`has_transcription` N, `time_slot` cut, holiday years, story-group "
          "thresholds) and any source-dependent skips are logged in `decision_log_FE.jsonl`.", ""]

    # § 4
    L += [SECTION_HEADINGS[3], "",
          "- Deep \"is the transcription meaningful?\" check — deferred to PREP (FE's `has_transcription` is a word-count proxy).",
          "- Genuine-NA imputation per column, encoding and scaling — PREP / MODEL prep-specialist, fit train-only inside CV (leak-free).",
          "- Leakage exclusions (a target's numerator/denominator/sibling KPIs) — decided by MODEL inside CV; FE only records provenance.",
          "- Outlier observations — described only; no removal in FE.", ""]

    # § 5
    L += [SECTION_HEADINGS[4], ""]
    mism = [t for t in TRACKS if detail[t]["row_count"] != eda_rc[t]]
    L.append(f"- Row-count reconciliation vs EDA split: {'MISMATCH on ' + ','.join(mism) if mism else 'all tracks match'}.")
    L.append("- No encoding/scaling/imputation performed in FE — deterministic feature construction only.")
    L.append("")
    return "\n".join(L)


def self_check(md, role_map, detail, eda_rc, data_out_dir, join_reports):
    problems = []
    if not md.startswith("---"):
        problems.append("missing YAML frontmatter")
    else:
        try:
            fmd = yaml.safe_load(md.split("---", 2)[1]) or {}
        except Exception as e:
            fmd = {}; problems.append(f"frontmatter not valid YAML: {e}")
        for k in REQUIRED_FM_KEYS:
            if k not in fmd:
                problems.append(f"frontmatter missing '{k}'")
        if fmd.get("generated_for") != "PREP":
            problems.append(f"generated_for must be 'PREP', got {fmd.get('generated_for')!r}")
        if fmd.get("tracks") != TRACKS:
            problems.append(f"tracks must be {TRACKS}, got {fmd.get('tracks')!r}")

    pos = [md.find(h) for h in SECTION_HEADINGS]
    for h, p in zip(SECTION_HEADINGS, pos):
        if p == -1:
            problems.append(f"missing fixed section: '{h}'")
    if [p for p in pos if p != -1] != sorted(p for p in pos if p != -1):
        problems.append("fixed sections out of order")

    try:
        mr = yaml.safe_load(md.split("```yaml", 1)[1].split("```", 1)[0])
    except Exception as e:
        mr = None; problems.append(f"machine block does not parse: {e}")
    if isinstance(mr, dict):
        if not isinstance(mr.get("role_map"), dict):
            problems.append("role_map must be a mapping")
        td = mr.get("tracks_detail") or {}
        for t in TRACKS:
            dt = td.get(t)
            if not isinstance(dt, dict):
                problems.append(f"tracks_detail.{t} missing"); continue
            for k in ("path", "row_count", "join", "feature_count", "columns"):
                if k not in dt:
                    problems.append(f"tracks_detail.{t}.{k} missing")
            if isinstance(dt.get("join"), dict) and "key_role" not in dt["join"]:
                problems.append(f"tracks_detail.{t}.join.key_role missing")
            for col in (dt.get("columns") or [])[:1] if isinstance(dt.get("columns"), list) else []:
                if not all(x in col for x in COL_KEYS):
                    problems.append(f"tracks_detail.{t}.columns[] missing required keys")
    else:
        problems.append("machine block is not a mapping")

    roles = set(role_map.values())
    if "R1" not in roles:
        problems.append("role_map missing R1")
    if "R5" not in roles:
        problems.append("role_map missing R5")
    if not any(str(r).startswith("R7") for r in roles):
        problems.append("role_map has no R7 role")

    # the historic bug: NO R7-awareness column may be target_candidate=true; recompute all
    for t in TRACKS:
        for col in detail[t]["columns"]:
            rec = target_candidate(col["role"])
            if rec != col["target_candidate"]:
                problems.append(f"{t}/{col['name']}: target_candidate stored={col['target_candidate']} != recomputed={rec}")
            if col["role"] == "R7-awareness" and col["target_candidate"]:
                problems.append(f"{t}/{col['name']}: R7-awareness marked target_candidate=true (historic bug)")

    # provenance — mirror the FE gate's `column_origin_labeling_*`: a built-family
    # column that appears in this track's join report `added_columns` arrived from the
    # heavy file (heavy_input), so it must NOT be labeled origin=built. A false `built`
    # claim in the authoritative handoff is a structural contract break PREP would inherit.
    for t in TRACKS:
        heavy = heavy_columns((join_reports.get(t) or {}).get("data"))
        for col in detail[t]["columns"]:
            if col["name"] in heavy and col["name"] in BUILT_FAMILY and col["origin"] != "heavy_input":
                problems.append(f"{t}/{col['name']}: origin={col['origin']} but it appears in the "
                                f"join report's added_columns (heavy source → must be heavy_input)")

    # row-count reconciliation vs EDA split
    for t in TRACKS:
        if detail[t]["row_count"] != eda_rc[t]:
            problems.append(f"{t}: row_count {detail[t]['row_count']} != EDA split {eda_rc[t]}")

    # join reconciliation — mirror the FE gate: the emitted match_rate/unmatched_rows MUST come
    # verbatim from the authoritative join report. A missing report or any divergence is a refusal
    # (no fabricated perfect-join default may reach the PREP handoff — the historic-integrity bug).
    for t in TRACKS:
        rep = join_reports.get(t, {}) or {}
        rd = rep.get("data")
        jr = detail[t]["join"]
        if not isinstance(rd, dict) or "match_rate" not in rd or "unmatched_rows" not in rd:
            problems.append(f"{t}: join report not found/parseable at {rep.get('path')!r} — "
                            f"cannot report reconciliation faithfully (no silent perfect-join default)")
            continue
        if jr["match_rate"] != rd["match_rate"]:
            problems.append(f"{t}: emitted match_rate {jr['match_rate']!r} != "
                            f"join report {rd['match_rate']!r} ({rep.get('path')})")
        if jr["unmatched_rows"] != rd["unmatched_rows"]:
            problems.append(f"{t}: emitted unmatched_rows {jr['unmatched_rows']!r} != "
                            f"join report {rd['unmatched_rows']!r} ({rep.get('path')})")

    # the present tracks' promoted parquet exist
    for t in TRACKS:
        fn = Path(detail[t]["path"]).name
        if not (Path(data_out_dir) / fn).exists():
            problems.append(f"promoted parquet missing: {data_out_dir}/{fn}")
    return problems


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--sto-built", default=None, help="required iff the STO track is present in EDA_context")
    ap.add_argument("--ttr-built", default=None, help="required iff the TT-R track is present in EDA_context")
    ap.add_argument("--eda-context", required=True)
    ap.add_argument("--data-out-dir", required=True)
    ap.add_argument("--sto-join-report", default=None)
    ap.add_argument("--ttr-join-report", default=None)
    ap.add_argument("--out", required=True)
    ap.add_argument("--decision-log", required=True)
    args = ap.parse_args()

    log_path = Path(args.decision_log)
    log_path.parent.mkdir(parents=True, exist_ok=True)
    data_dir = Path(args.data_out_dir); data_dir.mkdir(parents=True, exist_ok=True)

    eda_roles, eda_rc, present = load_eda(Path(args.eda_context))
    global TRACKS
    TRACKS = present                       # narrow every loop/check to the present tracks
    if not TRACKS:
        sys.exit("ERROR (fail-and-diagnose): EDA_context lists no tracks")
    built_args = {"STO": args.sto_built, "TT-R": args.ttr_built}
    for t in TRACKS:
        if not built_args[t] or not Path(built_args[t]).exists():
            sys.exit(f"ERROR (fail-and-diagnose): track {t} is present in EDA_context but its "
                     f"_built parquet is missing (--{'sto' if t == 'STO' else 'ttr'}-built)")
    frames = {t: pd.read_parquet(built_args[t]) for t in TRACKS}
    # Authoritative join reconciliation comes ONLY from each track's join report (written by
    # fe-join-{sto,ttr}). Resolve the explicit flag, else the canonical findings path. There is
    # NO silent perfect-join default: a missing/unreadable report is a self-check refusal, never
    # a fabricated 1.0/0 (the historic handoff-integrity bug the FE gate catches downstream).
    findings_dir = Path(args.out).resolve().parent
    canonical = {"STO": findings_dir / "join_report_FE_sto.json",
                 "TT-R": findings_dir / "join_report_FE_ttr.json"}
    report_paths = {"STO": Path(args.sto_join_report) if args.sto_join_report else canonical["STO"],
                    "TT-R": Path(args.ttr_join_report) if args.ttr_join_report else canonical["TT-R"]}
    fe_paths = {"STO": "pipeline-data/output/data/stories_fe.parquet",
                "TT-R": "pipeline-data/output/data/reels_tiktok_fe.parquet"}
    fe_files = {"STO": data_dir / "stories_fe.parquet", "TT-R": data_dir / "reels_tiktok_fe.parquet"}

    detail, role_map, join_reports = {}, {}, {}
    for t in TRACKS:
        # Load the join report FIRST: its `added_columns` is the authoritative provenance
        # signal that tells build_track which built-family names are actually heavy
        # pass-through (heavy_input) on this deploy.
        rp = report_paths[t]
        r = None
        if rp.exists():
            try:
                r = json.loads(rp.read_text())
            except Exception:
                r = None
        join_reports[t] = {"path": str(rp), "data": r}
        cols = build_track(frames[t], eda_roles, heavy_columns(r))
        if isinstance(r, dict) and "match_rate" in r and "unmatched_rows" in r:
            jr = {"key_role": "R1", "match_rate": r["match_rate"], "unmatched_rows": r["unmatched_rows"]}
        else:
            # sentinel — the join self-check below rejects this (fail-and-diagnose, no fabrication)
            jr = {"key_role": "R1", "match_rate": None, "unmatched_rows": None}
        detail[t] = {"path": fe_paths[t], "row_count": int(len(frames[t])), "join": jr,
                     "feature_count": len(cols), "columns": cols}
        for c in cols:
            role_map[c["name"]] = c["role"]

    md = render(role_map, detail, frames, eda_rc)

    # promote built -> fe BEFORE the self-check's parquet-existence assertion. A previous valid
    # output is set aside first, so a refused run puts it back instead of destroying it.
    previous = {}

    def roll_back():  # undo the promotion so a failed run leaves no half-product
        for t in TRACKS:
            try:
                fe_files[t].unlink()
            except FileNotFoundError:
                pass
            if t in previous:
                previous.pop(t).replace(fe_files[t])

    try:
        for t in TRACKS:
            if fe_files[t].exists():
                backup = fe_files[t].with_name(fe_files[t].name + ".previous")
                fe_files[t].replace(backup)
                previous[t] = backup
            frames[t].to_parquet(fe_files[t], index=False)
        problems = self_check(md, role_map, detail, eda_rc, data_dir, join_reports)
    except BaseException:
        roll_back()
        raise
    if problems:
        roll_back()
        log_decision(log_path, "emit_refused", {"problems": problems})
        print("SELF-CHECK FAILED — FE_context.md NOT written:", file=sys.stderr)
        for p in problems:
            print(f"  - {p}", file=sys.stderr)
        sys.exit(2)

    try:
        Path(args.out).write_text(md)
    except BaseException:
        roll_back()
        raise
    for old in previous.values():
        old.unlink()
    n_t = sum(1 for t in TRACKS for c in detail[t]["columns"] if c["target_candidate"])
    counts = {t: detail[t]["feature_count"] for t in TRACKS}
    log_decision(log_path, "emit_ok",
                 {"out": str(args.out), "tracks": TRACKS, "feature_counts": counts,
                  "n_target_candidate": n_t})
    print(f"FE_context.md written ({' / '.join(f'{t} {n}' for t, n in counts.items())} cols, "
          f"self-check passed) -> {args.out}")


if __name__ == "__main__":
    main()
