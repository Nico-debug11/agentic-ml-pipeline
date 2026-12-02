#!/usr/bin/env python3
"""emit_eda_context.py — the EDA `eda-plot` fan-in emitter + self-check.

The bug-killer for EDA. The terminal `eda-plot` worker NEVER free-hands the
context file: it FOLDS the upstream artifacts —
  - EDA_standardization.yaml   (eda-standard-split) -> frontmatter + § 1 + § 2
  - EDA_tabular_findings.md     (eda-tabular)         -> § 3
  - EDA_video_findings.md       (eda-video)           -> § 4
  - plot_manifest.json + observations (eda-plot)      -> § 5
into the EXACT contract of eda.methodology.md "Expected outputs", then runs a
SELF-CHECK that mirrors the EDA gate. If the self-check fails it refuses to write
(orchestrator fail-and-diagnoses). If it passes, the gate passes.

CONTRACT (single source of truth = eda.methodology.md):
  frontmatter: block, status, generated_for: FE, tracks: [STO, TT-R], artifacts
  fixed sections (stable headings, in order):
    ## 1. Split & tracks         (contains the machine-readable yaml block)
    ## 2. Standardization
    ## 3. Tabular exploration
    ## 4. Video exploration
    ## 5. Plots & observations
  machine block keys: role_map {col: role}, split.{executed,r4_levels_to_track},
    input_row_count, tracks.{STO,TT-R}.{path,row_count,columns,kpi_roles_available},
    name_standardization

Usage:
  python emit_eda_context.py --standardization EDA_standardization.yaml \
      --tabular-findings EDA_tabular_findings.md --video-findings EDA_video_findings.md \
      --plots-dir <.../output/plots> --data-dir <.../output/data> \
      [--observations observations.md] --status OK \
      --out <.../output/findings/EDA_context.md> --decision-log <.../decision_log_EDA.jsonl>
"""
import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

try:
    import yaml
except ImportError:
    sys.exit("ERROR: pyyaml required.")

SECTION_HEADINGS = [
    "## 1. Split & tracks",
    "## 2. Standardization",
    "## 3. Tabular exploration",
    "## 4. Video exploration",
    "## 5. Plots & observations",
]
REQUIRED_FM_KEYS = ["block", "status", "generated_for", "tracks", "artifacts"]
REQUIRED_ROLES = {"R1", "R2", "R4", "R5", "R8-brand", "R8-industry"}
TRACKS = ["STO", "TT-R"]      # canonical order; a deploy may carry a SUBSET (single-track)


def present_tracks(std):
    """The tracks actually present on this deploy (eda.methodology: the split
    produces the tracks present in the R4 levels; an absent track is a logged condition,
    not a failure). Canonical order preserved."""
    have = std.get("tracks") or {}
    return [t for t in TRACKS if t in have]
ARTIFACTS = ["pipeline-data/output/data/stories.parquet",
             "pipeline-data/output/data/reels_tiktok.parquet",
             "pipeline-data/output/plots/"]


def log_decision(log_path: Path, kind: str, detail: dict):
    rec = {"ts": datetime.now(timezone.utc).isoformat(), "block": "EDA",
           "worker": "eda-plot", "kind": kind, **detail}
    with open(log_path, "a") as f:
        f.write(json.dumps(rec, ensure_ascii=False) + "\n")


def demote(md: str) -> str:
    """Strip a leading frontmatter and a single leading H1 title, then demote every
    remaining ATX heading one level — so embedded findings nest under the fixed H2
    sections and never introduce a competing H1/H2 (keeps EXACTLY the 5 fixed H2s)."""
    text = md.lstrip()
    if text.startswith("---"):
        parts = text.split("---", 2)
        if len(parts) == 3:
            text = parts[2]
    lines = text.lstrip("\n").splitlines()
    # drop one leading H1 title (its own document title)
    while lines and not lines[0].strip():
        lines.pop(0)
    if lines and lines[0].lstrip().startswith("# "):
        lines.pop(0)
    out = []
    for ln in lines:
        s = ln.lstrip()
        if s.startswith("#"):
            h = len(s) - len(s.lstrip("#"))
            if 0 < h < 6:
                ln = "#" + s
        out.append(ln)
    return "\n".join(out).strip()


def render_machine_block(std: dict) -> str:
    L = ["```yaml", "role_map:"]
    for col, role in std["role_map"].items():
        L.append(f"  {col}: {role}")
    sp = std["split"]
    L += ["split:", f"  rule: {sp.get('rule')}", f"  executed: {str(bool(sp.get('executed'))).lower()}",
          "  r4_levels_to_track:"]
    for lv, tk in sp["r4_levels_to_track"].items():
        L.append(f"    {lv}: {tk}")
    L.append(f"input_row_count: {std['input_row_count']}")
    L.append("tracks:")
    for tk in present_tracks(std):
        t = std["tracks"][tk]
        L += [f"  {tk}:", f"    path: {t['path']}", f"    row_count: {t['row_count']}",
              "    columns:"]
        for c in t["columns"]:
            L.append(f"      - {c}")
        L.append("    kpi_roles_available: " + json.dumps(t["kpi_roles_available"]))
    L.append("name_standardization:")
    for old, new in std["name_standardization"].items():
        L.append(f"  {json.dumps(old)}: {new}")
    L.append("```")
    return "\n".join(L)


def render_standardization(std: dict) -> str:
    L = ["### 2.1 Name standardization (original → standardized)", "",
         "Naming only — whitespace stripped, spaces/dashes → `_`, lowercased. No value "
         "changes; authoritative cleaning is PREP.", "",
         "| Original | Standardized |", "|---|---|"]
    for old, new in std["name_standardization"].items():
        L.append(f"| `{old}` | `{new}` |")
    tc = std.get("temporal_consolidation")
    L += ["", "### 2.2 Temporal consolidation", ""]
    L.append(f"- {tc['original_columns']} (R5) → `{tc['consolidated_column']}` (R5), "
             f"{tc.get('n_parsed','?')} parsed." if tc else "- none applied.")
    pf = std.get("platform_flag_derivation")
    L += ["", "### 2.3 Platform flag", ""]
    L.append(f"- `{pf['derived_column']}` derived from `{pf['source_column']}` (R2): "
             f"{pf.get('rule')}. Distribution: {pf.get('distribution')}." if pf else "- none applied.")
    an = std.get("anomalies_noted") or std.get("anomalies_handled") or {}
    L += ["", "### 2.4 Anomalies handled (dtype only; imputation deferred to PREP)", ""]
    if an:
        for col, d in an.items():
            L.append(f"- `{col}`: {d.get('description')} — {d.get('action')}"
                     + (f" (newly nulled: {d.get('newly_nulled')})" if d.get('newly_nulled') is not None else ""))
    else:
        L.append("- none.")
    return "\n".join(L)


def render(std, tab_md, vid_md, manifest, observations_md, status):
    pres = present_tracks(std)
    fm = {"block": "EDA", "status": status, "generated_for": "FE", "tracks": pres,
          "artifacts": ARTIFACTS}
    L = ["---", yaml.safe_dump(fm, sort_keys=False, allow_unicode=True,
                               default_flow_style=False).strip(), "---", "",
         "# EDA Context — handoff to FE", "",
         f"> Assembled by `eda-plot` (terminal fan-in) on "
         f"{datetime.now(timezone.utc).date().isoformat()}. Transient intermediates "
         f"(EDA_standardization.yaml, EDA_tabular_findings.md, EDA_video_findings.md) folded here. "
         f"role_map is exact pass-through from EDA_standardization.yaml — no role re-inferred.", ""]

    # § 1 (split verification over the PRESENT tracks; absent tracks are noted)
    counts = {tk: std["tracks"][tk]["row_count"] for tk in pres}
    total = sum(counts.values())
    parts = " | ".join(f"{tk}: {n}" for tk, n in counts.items())
    absent = [tk for tk in TRACKS if tk not in pres]
    L += [SECTION_HEADINGS[0], "", render_machine_block(std), "",
          "**Split verification:**",
          f"- input rows: {std['input_row_count']} | {parts} | "
          f"sum check: {' + '.join(str(n) for n in counts.values())} = {total} "
          f"{'== OK' if total == std['input_row_count'] else '!! MISMATCH'}"
          + (f" | absent on this deploy: {', '.join(absent)} (single-track run)" if absent else ""), ""]

    # § 2
    L += [SECTION_HEADINGS[1], "", render_standardization(std), ""]

    # § 3 / § 4 — embed findings prose
    L += [SECTION_HEADINGS[2], "",
          demote(tab_md) if tab_md.strip() else "*[no tabular findings provided]*", ""]
    L += [SECTION_HEADINGS[3], "",
          demote(vid_md) if vid_md.strip() else "*[no video findings provided]*", ""]

    # § 5 — plot index + observations
    L += [SECTION_HEADINGS[4], "", "### 5.1 Plot index", ""]
    ok = [m for m in manifest if m.get("status") == "ok"]
    if ok:
        for m in ok:
            L.append(f"- `{Path(m['path']).name}` — {m.get('id')} "
                     f"[{m.get('track','')}] ({m.get('kind')})")
    else:
        L.append("- *[no plots rendered]*")
    L.append("")
    L.append("All plots saved under `pipeline-data/output/plots/`; not embedded in the wiki.")
    if observations_md and observations_md.strip():
        L += ["", "### 5.2 Observations, candidate FE ideas & anomalies", "", demote(observations_md)]
    L.append("")
    return "\n".join(L)


def self_check(md, std, data_dir):
    problems = []
    # 1. frontmatter
    if not md.startswith("---"):
        problems.append("missing YAML frontmatter")
    else:
        try:
            fm = yaml.safe_load(md.split("---", 2)[1]) or {}
        except Exception as e:
            fm = {}; problems.append(f"frontmatter not valid YAML: {e}")
        for k in REQUIRED_FM_KEYS:
            if k not in fm:
                problems.append(f"frontmatter missing key '{k}'")
        if fm.get("generated_for") != "FE":
            problems.append(f"frontmatter generated_for must be 'FE', got {fm.get('generated_for')!r}")
        if fm.get("tracks") != present_tracks(std):
            problems.append(f"frontmatter tracks must be {present_tracks(std)} (the present tracks), "
                            f"got {fm.get('tracks')!r}")

    # 2. five sections, in order
    pos = [md.find(h) for h in SECTION_HEADINGS]
    for h, p in zip(SECTION_HEADINGS, pos):
        if p == -1:
            problems.append(f"missing fixed section heading: '{h}'")
    present = [p for p in pos if p != -1]
    if present != sorted(present):
        problems.append("fixed sections out of order")

    # 3. machine block parses + required keys
    try:
        mr = yaml.safe_load(md.split("```yaml", 1)[1].split("```", 1)[0])
    except Exception as e:
        mr = None; problems.append(f"machine block does not parse: {e}")
    if isinstance(mr, dict):
        if not isinstance(mr.get("role_map"), dict):
            problems.append("role_map must be a mapping {col: role}")
        sp = mr.get("split") or {}
        if sp.get("executed") is not True:
            problems.append("split.executed must be true")
        if not isinstance(sp.get("r4_levels_to_track"), dict):
            problems.append("split.r4_levels_to_track missing")
        if "input_row_count" not in mr:
            problems.append("input_row_count missing")
        for tk in present_tracks(std):
            t = (mr.get("tracks") or {}).get(tk)
            if not isinstance(t, dict):
                problems.append(f"tracks.{tk} missing"); continue
            for k in ("path", "row_count", "columns", "kpi_roles_available"):
                if k not in t:
                    problems.append(f"tracks.{tk}.{k} missing")
    else:
        problems.append("machine block is not a mapping")

    # 4. required roles bound (R7 both ends), from the authoritative std dict
    roles = set(std["role_map"].values())
    for r in REQUIRED_ROLES:
        if r not in roles:
            problems.append(f"required role not bound: {r}")
    if "R7-awareness" not in roles:
        problems.append("no R7-awareness (rate denominator) in role_map")
    if not ({"R7-engagement", "R7-conversion"} & roles):
        problems.append("no R7-engagement/R7-conversion (rate numerator) in role_map")

    # 5. split reconciliation + non-empty + per-track KPI both-ends — over the PRESENT tracks
    #    (a single-track deploy is legitimate: an absent track was logged by the split, not failed)
    t = std["tracks"]
    pres = present_tracks(std)
    if not pres:
        problems.append("no track present in the standardization block")
    if sum(t[tk]["row_count"] for tk in pres) != std["input_row_count"]:
        problems.append("split rows (present tracks) do not reconcile with input_row_count")
    for tk in pres:
        if t[tk]["row_count"] <= 0:
            problems.append(f"track {tk} is empty")
        kpis = set(t[tk]["kpi_roles_available"])
        if "R7-awareness" not in kpis:
            problems.append(f"track {tk}: no R7-awareness denominator available")
        if not ({"R7-engagement", "R7-conversion"} & kpis):
            problems.append(f"track {tk}: no R7-engagement/conversion numerator available")

    # 6. the present tracks' parquet exist
    for tk in pres:
        fn = Path(t[tk]["path"]).name
        if not (Path(data_dir) / fn).exists():
            problems.append(f"split parquet missing on disk: {data_dir}/{fn}")

    return problems


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--standardization", required=True)
    ap.add_argument("--tabular-findings", required=True)
    ap.add_argument("--video-findings", required=True)
    ap.add_argument("--plots-dir", required=True)
    ap.add_argument("--data-dir", required=True)
    ap.add_argument("--observations", default=None)
    ap.add_argument("--status", default="OK")
    ap.add_argument("--out", required=True)
    ap.add_argument("--decision-log", required=True)
    args = ap.parse_args()

    log_path = Path(args.decision_log)
    log_path.parent.mkdir(parents=True, exist_ok=True)

    std = yaml.safe_load(Path(args.standardization).read_text())
    tab_md = Path(args.tabular_findings).read_text() if Path(args.tabular_findings).exists() else ""
    vid_md = Path(args.video_findings).read_text() if Path(args.video_findings).exists() else ""
    obs_md = (Path(args.observations).read_text()
              if args.observations and Path(args.observations).exists() else "")
    manifest_path = Path(args.plots_dir, "plot_manifest.json")
    manifest = json.loads(manifest_path.read_text()) if manifest_path.exists() else []

    md = render(std, tab_md, vid_md, manifest, obs_md, args.status)
    problems = self_check(md, std, args.data_dir)

    if problems:
        log_decision(log_path, "emit_refused", {"problems": problems})
        print("SELF-CHECK FAILED — EDA_context.md NOT written:", file=sys.stderr)
        for p in problems:
            print(f"  - {p}", file=sys.stderr)
        sys.exit(2)

    Path(args.out).write_text(md)
    log_decision(log_path, "emit_ok",
                 {"out": str(args.out), "n_plots": sum(1 for m in manifest if m.get("status") == "ok"),
                  "tracks": present_tracks(std)})
    print(f"EDA_context.md written (self-check passed) -> {args.out}")


if __name__ == "__main__":
    main()
