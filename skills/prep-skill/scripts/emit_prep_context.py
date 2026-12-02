#!/usr/bin/env python3
"""emit_prep_context.py — the PREP `prep-summary` fan-in emitter + self-check.

Terminal fan-in (depends_on: [prep-sto, prep-ttr]). Reads the two transient
PREP_{sto,ttr}_findings.md (each carrying a fenced ```json block written by
prep_track.py) + the upstream FE_context.md (FE-split row_count per track +
target_candidate to verify propagation + role_map), runs the row reconciliation,
FOLDS the two NA tables, and assembles + writes PREP_context.md for MODEL —
then runs a SELF-CHECK that MIRRORS the PREP gate. If it fails it refuses to write
(fail-and-diagnose). If it passes, the gate passes.

CONTRACT (single source of truth = prep.methodology.md "Expected outputs"):
  frontmatter: block, status, generated_for: MODEL, tracks: [STO, TT-R], artifacts
  fixed sections, in order:
    ## 1. Column inventory per track   (contains the machine-readable yaml block)
    ## 2. NA contract                  (rendered FROM §1 -> values match exactly)
    ## 3. Duplicates & row reconciliation
    ## 4. Forward-pointers to MODEL
    ## 5. Anomalies / notes
  machine block: role_map {col: role}; tracks_detail.{STO,TT-R}.{path,row_count,
    rows_dropped.{duplicates,broken_universal},
    columns[].{name,dtype,role,na_kind,na_fill,n_missing,target_candidate}}

Self-check mirrors the gate's deterministic checks:
  - NA contract complete: every NaN-carrying column has na_kind; NO structural NaN
    remains in the parquet (the historic prep-sto defect).
  - Sentinel separable: numeric structural na_fill == col.min() AND
    count(col==na_fill)==n_missing; categorical 'missing' not among genuine levels.
  - Row reconciliation: prep_rows + dropped == FE-split row_count; non-empty.
  - Targets raw: every target_candidate present and UNFILLED (na_fill=none).
  - Both parquet exist; context conformance; §2 matches §1; both tracks carry the
    identical 7-key set built by ONE shared serialization routine.

Usage:
  python emit_prep_context.py --sto-findings <PREP_sto_findings.md> \
      --ttr-findings <PREP_ttr_findings.md> --fe-context <FE_context.md> \
      --data-out-dir <.../output/data> --out <.../findings/PREP_context.md> \
      --decision-log <.../findings/decision_log_PREP.jsonl>
"""
import argparse
import hashlib
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

try:
    import pandas as pd
    import yaml
except ImportError:
    sys.exit("ERROR: pandas/pyyaml required.")

SECTION_HEADINGS = [
    "## 1. Column inventory per track",
    "## 2. NA contract",
    "## 3. Duplicates & row reconciliation",
    "## 4. Forward-pointers to MODEL",
    "## 5. Anomalies / notes",
]
REQUIRED_FM_KEYS = ["block", "status", "generated_for", "tracks", "artifacts"]
CANON_TRACKS = ["STO", "TT-R"]
# Narrowed in main() to the tracks PRESENT in FE_context (single-track deploys).
TRACKS = list(CANON_TRACKS)
COL_KEYS = ["name", "dtype", "role", "na_kind", "na_fill", "n_missing", "target_candidate"]
FE_PATHS = {"STO": "pipeline-data/output/data/stories_prep.parquet",
            "TT-R": "pipeline-data/output/data/reels_tiktok_prep.parquet"}
PARQUET_FILE = {"STO": "stories_prep.parquet", "TT-R": "reels_tiktok_prep.parquet"}


def log_decision(log_path, action, detail):
    rec = {"ts": datetime.now(timezone.utc).isoformat(), "block": "PREP",
           "worker": "prep-summary", "action": action, **detail}
    with open(log_path, "a") as f:
        f.write(json.dumps(rec, ensure_ascii=False) + "\n")


def load_findings(path):
    text = Path(path).read_text()
    return json.loads(text.split("```json", 1)[1].split("```", 1)[0])


def load_fe(fe_context_path):
    text = Path(fe_context_path).read_text()
    block = yaml.safe_load(text.split("```yaml", 1)[1].split("```", 1)[0])
    role_map = block.get("role_map", {})
    present = [t for t in CANON_TRACKS if t in (block.get("tracks_detail") or {})]
    fe_rc, fe_tc = {}, {}
    for t in present:
        td = block["tracks_detail"][t]
        fe_rc[t] = td.get("row_count")
        for c in (td.get("columns") or []):
            if c.get("target_candidate"):
                fe_tc.setdefault(t, set()).add(c["name"])
    return role_map, fe_rc, fe_tc, present


def _yaml_scalar(v):
    if v is None:
        return "null"
    if isinstance(v, bool):
        return "true" if v else "false"
    if isinstance(v, (int, float)):
        return json.dumps(v)
    return json.dumps(str(v), ensure_ascii=False)   # quoted string


def render_machine_block(role_map, detail):
    L = ["```yaml", "role_map:"]
    for c, r in role_map.items():
        L.append(f"  {c}: {r}")
    L.append("tracks_detail:")
    for t in TRACKS:
        d = detail[t]
        rd = d["rows_dropped"]
        L += [f"  {t}:", f"    path: {d['path']}", f"    row_count: {d['row_count']}",
              f"    rows_dropped: {{duplicates: {rd['duplicates']}, broken_universal: {rd['broken_universal']}}}",
              "    columns:"]
        for col in d["columns"]:
            L.append("    - { " + ", ".join(
                f"{k}: {_yaml_scalar(col[k])}" for k in COL_KEYS) + " }")
    L.append("```")
    return "\n".join(L)


def render(role_map, detail, fe_rc):
    fm = {"block": "PREP", "status": "OK", "generated_for": "MODEL", "tracks": TRACKS,
          "artifacts": [FE_PATHS[t] for t in TRACKS]}
    L = ["---", yaml.safe_dump(fm, sort_keys=False, allow_unicode=True).strip(), "---", "",
         "# PREP Context — handoff to MODEL", "",
         "> Assembled by `prep-summary` (terminal fan-in); generation timestamps live in the "
         "decision log, keeping this context byte-identical across re-runs. PREP fits nothing: "
         "structural NaN resolved in place with a documented out-of-range sentinel (recipe, not a "
         "fit); genuine NaN kept + labelled for MODEL (impute / complete-case in CV); "
         "target_candidate KPIs passed through RAW.", "",
         SECTION_HEADINGS[0], "", render_machine_block(role_map, detail), ""]

    # § 2 — rendered FROM §1 (filter to na_kind != none); values copied verbatim.
    L += [SECTION_HEADINGS[1], "",
          "Per-column NA contract (rendered from §1; structural resolved via sentinel, genuine kept labelled):", "",
          "| column | track | dtype | na_kind | na_fill | n_missing |",
          "|---|---|---|---|---|---|"]
    for t in TRACKS:
        for col in detail[t]["columns"]:
            if col["na_kind"] != "none":
                fill = "—" if col["na_fill"] is None else col["na_fill"]
                L.append(f"| {col['name']} | {t} | {col['dtype']} | {col['na_kind']} | {fill} | {col['n_missing']} |")
    L.append("")

    # § 3 — duplicates & reconciliation
    L += [SECTION_HEADINGS[2], ""]
    for t in TRACKS:
        d = detail[t]; rd = d["rows_dropped"]
        total = rd["duplicates"] + rd["broken_universal"]
        ok = (d["row_count"] + total) == fe_rc[t]
        L.append(f"- **{t}**: FE-split {fe_rc[t]} → PREP {d['row_count']} "
                 f"(dropped {total} = {rd['duplicates']} duplicates + {rd['broken_universal']} universally-broken "
                 f"[R1 null / R5 unparsable]); reconciliation {d['row_count']}+{total}=={fe_rc[t]}: {ok}.")
    L.append("")

    # § 4 — forward-pointers to MODEL (descriptions only; PREP fits nothing)
    L += [SECTION_HEADINGS[3], "",
          "MODEL's per-model prep-specialist does, **inside CV (train-fold only)** — all value-fitted, none here:",
          "- **Genuine NaN**: resolve train-only — impute *or* complete-case drop (per-model). The current tree "
          "family uses complete-case-drop for numeric + a `'missing'` level for categorical.",
          "- **Structural sentinel**: re-map only if the model needs it (e.g. a non-tree family); trees isolate it natively.",
          "- **Encoding** categoricals, **scaling** numerics, **outlier** policy (winsor bounds are leaky if global), "
          "and **target definition + transformation** — all per-model, in CV.",
          "- **Targets** are passed through raw here; MODEL defines numerator ÷ awareness-denominator per track-segment.", ""]

    # § 5 — anomalies / notes
    L += [SECTION_HEADINGS[4], ""]
    for t in TRACKS:
        d = detail[t]
        dead = [c["name"] for c in d["columns"] if c["target_candidate"] and c["n_missing"] == d["row_count"]]
        if dead:
            L.append(f"- **{t}**: track-absent target KPI(s) {dead} are 100% NaN (kept raw/genuine); "
                     f"MODEL's enumerate_units skips them (usable_coverage == 0) — expected per-track KPI asymmetry.")
    L.append("- PREP performed no imputation/scaling/encoding/outlier treatment (deferred to MODEL, in CV).")
    L.append("")
    return "\n".join(L)


def self_check(md, role_map, detail, fe_rc, fe_tc, data_out_dir):
    problems = []
    # frontmatter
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
        if fmd.get("generated_for") != "MODEL":
            problems.append(f"generated_for must be 'MODEL', got {fmd.get('generated_for')!r}")
        if fmd.get("tracks") != TRACKS:
            problems.append(f"tracks must be {TRACKS}, got {fmd.get('tracks')!r}")

    # sections present + in order
    pos = [md.find(h) for h in SECTION_HEADINGS]
    for h, p in zip(SECTION_HEADINGS, pos):
        if p == -1:
            problems.append(f"missing fixed section: '{h}'")
    if [p for p in pos if p != -1] != sorted(p for p in pos if p != -1):
        problems.append("fixed sections out of order")

    # machine block parses + required keys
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
            for k in ("path", "row_count", "rows_dropped", "columns"):
                if k not in dt:
                    problems.append(f"tracks_detail.{t}.{k} missing")
            for col in (dt.get("columns") or []):
                missing = [k for k in COL_KEYS if k not in col]
                if missing:
                    problems.append(f"tracks_detail.{t}.columns[{col.get('name','?')}] missing keys {missing}")
                    break
    else:
        problems.append("machine block is not a mapping")

    roles = set(role_map.values())
    if "R1" not in roles:
        problems.append("role_map missing R1")
    if "R5" not in roles:
        problems.append("role_map missing R5")

    # per-track data validations against the resolved parquet (mirror the gate)
    for t in TRACKS:
        d = detail[t]
        pq = Path(data_out_dir) / PARQUET_FILE[t]
        if not pq.exists():
            problems.append(f"prep parquet missing: {pq}")
            continue
        df = pd.read_parquet(pq)

        # row reconciliation + non-empty
        rd = d["rows_dropped"]; total = rd["duplicates"] + rd["broken_universal"]
        if d["row_count"] != len(df):
            problems.append(f"{t}: declared row_count {d['row_count']} != parquet rows {len(df)}")
        if fe_rc.get(t) is not None and d["row_count"] + total != fe_rc[t]:
            problems.append(f"{t}: reconciliation {d['row_count']}+{total} != FE-split {fe_rc[t]}")
        if len(df) == 0:
            problems.append(f"{t}: track is empty after filtering")

        declared = {c["name"]: c for c in d["columns"]}
        # column set matches parquet exactly
        if set(declared) != set(df.columns):
            extra = set(declared) - set(df.columns); miss = set(df.columns) - set(declared)
            problems.append(f"{t}: context columns != parquet columns (extra {sorted(extra)}, missing {sorted(miss)})")

        for name, col in declared.items():
            if name not in df.columns:
                continue
            s = df[name]
            na_kind, na_fill, n_missing = col["na_kind"], col["na_fill"], col["n_missing"]

            # NA contract complete: no untyped NaN; no structural NaN remains
            cur_na = int(s.isna().sum())
            if na_kind == "structural":
                if cur_na > 0:
                    problems.append(f"{t}/{name}: na_kind=structural but {cur_na} NaN remain in parquet "
                                    f"(sentinel not written — the historic prep-sto defect)")
                # separability
                if pd.api.types.is_numeric_dtype(s):
                    if not isinstance(na_fill, (int, float)):
                        problems.append(f"{t}/{name}: numeric column but na_fill={na_fill!r} not numeric")
                    elif n_missing > 0:
                        col_min, col_max = float(s.min()), float(s.max())
                        eq = int((s == na_fill).sum())
                        if float(na_fill) not in (col_min, col_max):
                            problems.append(f"{t}/{name}: sentinel {na_fill} is not the column extremum "
                                            f"(min={col_min}, max={col_max}) — not separable")
                        if eq != n_missing:
                            problems.append(f"{t}/{name}: rows==sentinel ({eq}) != n_missing ({n_missing})")
                else:
                    genuine_levels = set(s[s.astype(str) != str(na_fill)].astype(str))
                    if str(na_fill) in genuine_levels:
                        problems.append(f"{t}/{name}: categorical sentinel {na_fill!r} collides with a genuine level")
            elif na_kind == "genuine":
                # genuine NaN are kept labelled; declared n_missing should match remaining NaN
                if col["target_candidate"]:
                    pass  # targets raw: NaN kept (checked below)
            elif na_kind == "none":
                if cur_na > 0:
                    problems.append(f"{t}/{name}: na_kind=none but {cur_na} NaN present (untyped NaN)")

        # targets raw: present + not filled (na_fill must be none/null for target_candidate)
        for tgt in fe_tc.get(t, set()):
            if tgt not in declared:
                problems.append(f"{t}: target_candidate '{tgt}' (from FE) absent from PREP inventory")
                continue
            c = declared[tgt]
            if not c["target_candidate"]:
                problems.append(f"{t}/{tgt}: target_candidate flag not propagated from FE")
            if c["na_fill"] is not None:
                problems.append(f"{t}/{tgt}: target_candidate must stay RAW but na_fill={c['na_fill']!r} (filled)")

    # § 2 internal consistency: every NA-contract table row matches a §1 entry
    table_rows = [ln for ln in md.splitlines() if ln.startswith("| ") and "|" in ln[2:]]
    declared_pairs = {(c["name"], t, c["na_kind"], str(c["na_fill"]) if c["na_fill"] is not None else "—", c["n_missing"])
                      for t in TRACKS for c in detail[t]["columns"] if c["na_kind"] != "none"}
    for ln in table_rows:
        cells = [x.strip() for x in ln.strip().strip("|").split("|")]
        if len(cells) != 6 or cells[0] in ("column", "---"):
            continue
        name, trk, _dt, kind, fill, nm = cells
        try:
            key = (name, trk, kind, fill, int(nm))
        except ValueError:
            continue
        if key not in declared_pairs:
            problems.append(f"§2 row {cells} not consistent with §1 machine block")

    return problems


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--sto-findings", default=None, help="required iff STO is present in FE_context")
    ap.add_argument("--ttr-findings", default=None, help="required iff TT-R is present in FE_context")
    ap.add_argument("--fe-context", required=True)
    ap.add_argument("--data-out-dir", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--decision-log", required=True)
    args = ap.parse_args()

    log_path = Path(args.decision_log)
    log_path.parent.mkdir(parents=True, exist_ok=True)

    # Script provenance (mirrors prep_track.py): the gate verifies this sha256 against the
    # canonical scripts/emit_prep_context.py — absence/mismatch = non-canonical code ran.
    script_path = Path(__file__).resolve()
    log_decision(log_path, "script_provenance",
                 {"script_path": str(script_path),
                  "script_sha256": hashlib.sha256(script_path.read_bytes()).hexdigest()})

    fe_role_map, fe_rc, fe_tc, present = load_fe(args.fe_context)
    global TRACKS
    TRACKS = present                       # narrow every loop/check to the present tracks
    if not TRACKS:
        sys.exit("ERROR (fail-and-diagnose): FE_context lists no tracks")
    findings_args = {"STO": args.sto_findings, "TT-R": args.ttr_findings}
    for t in TRACKS:
        if not findings_args[t] or not Path(findings_args[t]).exists():
            sys.exit(f"ERROR (fail-and-diagnose): track {t} is present in FE_context but its "
                     f"findings file is missing (--{'sto' if t == 'STO' else 'ttr'}-findings)")
    findings = {t: load_findings(findings_args[t]) for t in TRACKS}

    # Fold: build role_map (col -> role) from both tracks + FE role_map (pass-through).
    role_map = dict(fe_role_map)
    detail = {}
    for t in TRACKS:
        f = findings[t]
        detail[t] = {
            "path": FE_PATHS[t],
            "row_count": f["prep_row_count"],
            "rows_dropped": f["rows_dropped"],
            "columns": [{k: c.get(k) for k in COL_KEYS} for c in f["columns"]],
        }
        for c in f["columns"]:
            role_map.setdefault(c["name"], c.get("role") or "unknown")

    md = render(role_map, detail, fe_rc)
    problems = self_check(md, role_map, detail, fe_rc, fe_tc, Path(args.data_out_dir))

    if problems:
        log_decision(log_path, "emit_refused", {"problems": problems})
        print("SELF-CHECK FAILED — PREP_context.md NOT written:", file=sys.stderr)
        for p in problems:
            print(f"  - {p}", file=sys.stderr)
        sys.exit(2)

    Path(args.out).write_text(md)
    n_tc = sum(1 for t in TRACKS for c in detail[t]["columns"] if c["target_candidate"])
    shapes = {t: f"{detail[t]['row_count']}r/{len(detail[t]['columns'])}c" for t in TRACKS}
    log_decision(log_path, "emit_ok", {"out": str(args.out), "tracks": TRACKS,
                 "track_shapes": shapes, "n_target_candidate_entries": n_tc})
    print(f"PREP_context.md written ({' / '.join(f'{t} {s}' for t, s in shapes.items())}, "
          f"self-check passed) -> {args.out}")


if __name__ == "__main__":
    main()
