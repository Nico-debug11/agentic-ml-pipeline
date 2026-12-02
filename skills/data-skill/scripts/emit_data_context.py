#!/usr/bin/env python3
"""emit_data_context.py — deterministic DATA_context.md emitter + self-check (`summary`).

This is the bug-killer. The `summary` fan-in worker NEVER free-hands the context
file: it FOLDS the three upstream worker artifacts —
  - DATA_domain_digest.md   (data-1)  -> § 1
  - DATA_schema.json/.yaml   (data-2)  -> § 2 + § 4 + § 5
  - video_linkage_DATA.json  (data-3)  -> § 3
into the EXACT contract of data.methodology.md "Expected outputs", then runs a
SELF-CHECK that mirrors the DATA gate. If the self-check fails the script refuses
to write and prints why -> the orchestrator fail-and-diagnoses. If it passes, the
gate passes (the self-check is a strict superset of the gate's conformance checks).

CONTRACT (single source of truth = data.methodology.md):
  frontmatter: block, status, generated_for: EDA, artifacts
  fixed sections (stable headings, in order):
    ## 1. Domain digest
    ## 2. Role-annotated schema      (contains the machine-readable yaml block)
    ## 3. Video inventory & linkage
    ## 4. Recognized split basis
    ## 5. Structural notes / anomalies
  machine-readable block keys: role_map {col: role}, row_count, join_key,
    join_key_unique, columns[].{name,dtype,non_null}, anomalies

Usage:
  python emit_data_context.py --domain-digest DATA_domain_digest.md \
      --schema-json DATA_schema.json --video-linkage video_linkage_DATA.json \
      --status OK --out DATA_context.md --decision-log decision_log_DATA.jsonl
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
    "## 1. Domain digest",
    "## 2. Role-annotated schema",
    "## 3. Video inventory & linkage",
    "## 4. Recognized split basis",
    "## 5. Structural notes / anomalies",
]
REQUIRED_FM_KEYS = ["block", "status", "generated_for", "artifacts"]
MACHINE_KEYS = ["role_map", "row_count", "join_key", "join_key_unique", "columns", "anomalies"]
# Required bound roles (mirror of the DATA gate). R7 needs an awareness denominator
# AND at least one engagement/conversion numerator.
REQUIRED_ROLES = {"R1", "R2", "R4", "R5", "R8-brand", "R8-industry"}
DEFAULT_ARTIFACTS = [
    "pipeline-data/output/findings/DATA_domain_digest.md",
    "pipeline-data/output/findings/DATA_schema.yaml",
    "pipeline-data/output/findings/DATA_video_linkage.md",
]


def log_decision(log_path: Path, kind: str, detail: dict):
    rec = {"ts": datetime.now(timezone.utc).isoformat(), "block": "DATA",
           "worker": "summary", "kind": kind, **detail}
    with open(log_path, "a") as f:
        f.write(json.dumps(rec, ensure_ascii=False) + "\n")


def render_machine_block(schema: dict) -> str:
    """Render § 2's fenced yaml block in the recipe's canonical shape (role_map as a
    mapping {col: role}; columns[] with name/role/dtype/non_null)."""
    L = ["```yaml", "role_map:"]
    for col, role in schema["role_map"].items():
        L.append(f"  {col}: {role}")
    L.append(f"row_count: {schema['row_count']}")
    L.append(f"join_key: {schema['join_key']}")
    L.append(f"join_key_unique: {str(bool(schema['join_key_unique'])).lower()}")
    L.append("columns:")
    for c in schema["columns"]:
        L.append(f"  - name: {c['name']}")
        L.append(f"    role: {c['role']}")
        L.append(f"    dtype: {c['dtype']}")
        L.append(f"    non_null: {c['non_null']}")
        if c.get("anomalies"):
            L.append("    anomalies:")
            for a in c["anomalies"]:
                L.append(f"      - {json.dumps(a, ensure_ascii=False)}")
    L.append("anomalies:")
    for a in schema.get("anomalies", []):
        L.append(f"  - {json.dumps(a, ensure_ascii=False)}")
    L.append("```")
    return "\n".join(L)


def embed_digest(digest_md: str) -> str:
    text = digest_md.lstrip()
    # drop a leading YAML frontmatter block (data-1 may emit one) so it does not
    # inject a stray '---' / a competing 'generated_for' into DATA_context.md
    if text.startswith("---"):
        parts = text.split("---", 2)
        if len(parts) == 3:
            text = parts[2]
    lines = text.splitlines()
    # drop a leading H1 (its own title) so § 1 owns the heading level
    while lines and (not lines[0].strip() or lines[0].startswith("# ")):
        if lines[0].startswith("# "):
            lines.pop(0)
            break
        lines.pop(0)
    # demote every ATX heading one level (capped at H6) so the digest's own
    # headings nest UNDER "## 1. Domain digest" and never collide with the five
    # fixed H2 section headings the gate checks for.
    out = []
    for ln in lines:
        if ln.lstrip().startswith("#"):
            stripped = ln.lstrip()
            hashes = len(stripped) - len(stripped.lstrip("#"))
            if 0 < hashes < 6:
                ln = "#" + stripped
        out.append(ln)
    return "\n".join(out).strip() or "[domain digest empty]"


def render(schema, digest_md, vlink, status, artifacts):
    fm = {"block": "DATA", "status": status, "generated_for": "EDA",
          "artifacts": artifacts, "generated": datetime.now(timezone.utc).date().isoformat(),
          "worker": "summary"}
    L = ["---", yaml.safe_dump(fm, sort_keys=False, allow_unicode=True).strip(), "---", "",
         "# DATA_context.md", "",
         "Fan-in context file assembled by the `summary` worker from `data-1` (domain "
         "digest), `data-2` (schema & binding), `data-3` (video linkage). Sole "
         "authoritative input handed to EDA. Observed facts kept distinct from inferences.",
         "", "---", ""]

    # § 1
    L += [SECTION_HEADINGS[0], "", "*Source: DATA_domain_digest.md (data-1)*", "",
          embed_digest(digest_md), "", "---", ""]

    # § 2
    L += [SECTION_HEADINGS[1], "", "*Source: DATA_schema.yaml (data-2), folded in here as the "
          "authoritative schema for EDA.*", "", render_machine_block(schema), "",
          "| Column | Role | Dtype | Non-null |", "|--------|------|-------|----------|"]
    for c in schema["columns"]:
        L.append(f"| {c['name']} | {c['role']} | {c['dtype']} | {c['non_null']} |")
    L += ["", "---", ""]

    # § 3
    L += [SECTION_HEADINGS[2], "", "*Source: DATA_video_linkage.md (data-3)*", ""]
    if not vlink or vlink.get("status") == "skipped":
        L.append(f"- skipped: {(vlink or {}).get('reason', 'no video corpus')}")
    else:
        lk = vlink.get("linkage") or {}
        L += [f"- R1 column: `{vlink.get('r1_col')}` | join-key unique: "
              f"{bool(vlink.get('join_key_unique'))}",
              f"- videos: {vlink.get('n_videos')} | coverage: {lk.get('coverage_pct')}% "
              f"({lk.get('n_matched')}/{vlink.get('n_dataset_keys')} rows) | "
              f"rows without video: {lk.get('n_rows_unmatched')} | "
              f"orphan videos: {lk.get('n_videos_orphaned')}"]
    L += ["", "---", ""]

    # § 4
    L += [SECTION_HEADINGS[3], "",
          "*Derived from data-2 binding; the split is executed in EDA (split-rule), not here.*", ""]
    sb = schema.get("split_basis")
    if sb:
        total = sum(sb["levels"].values()) or 1
        L += [f"- R4 discriminator: `{sb['r4_column']}`", "",
              "| R4 level | Track | Count | Share |", "|----------|-------|-------|-------|"]
        for lv, cnt in sb["levels"].items():
            L.append(f"| {lv} | {sb['track_map'].get(lv)} | {cnt} | {round(100*cnt/total,1)}% |")
        L += ["", f"- STO total: {sb['track_totals'].get('STO')} | "
              f"TT-R total: {sb['track_totals'].get('TT-R')}", "",
              "**Differential KPI availability (structural, not errors):**", "",
              "| Column | Role | STO non-null | TT-R non-null |",
              "|--------|------|--------------|---------------|"]
        for k in sb["kpi_availability"]:
            L.append(f"| {k['column']} | {k['role']} | {k['STO_non_null']} | {k['TT-R_non_null']} |")
    else:
        L.append("- [no R4 discriminator recognized]")
    L += ["", "---", ""]

    # § 5
    L += [SECTION_HEADINGS[4], "",
          "*All anomalies recognized here; none fixed here. Handed to EDA / PREP as labelled.*", ""]
    if schema.get("anomalies"):
        for a in schema["anomalies"]:
            L.append(f"- {a}")
    else:
        L.append("- none recognized")
    _tt = (schema.get("split_basis") or {}).get("track_totals", {})
    _present = [t for t, n in _tt.items() if n > 0] or ["?"]
    L += ["", f"Gate-relevant summary: all required roles bound; join-key unique="
          f"{bool(schema['join_key_unique'])}; R4 levels mapped to tracks "
          f"(non-empty: {', '.join(_present)}; single-track deploys legitimate); "
          f"video corpus reported. Status: {status}.", "",
          "*End of DATA_context.md — summary worker output. Handoff to EDA.*", ""]
    return "\n".join(L)


def self_check(md: str, schema: dict):
    problems = []

    # 1. frontmatter present + required keys + generated_for == EDA
    if not md.startswith("---"):
        problems.append("missing YAML frontmatter")
    else:
        fm_text = md.split("---", 2)[1]
        try:
            fm = yaml.safe_load(fm_text) or {}
        except Exception as e:
            fm = {}
            problems.append(f"frontmatter not valid YAML: {e}")
        for k in REQUIRED_FM_KEYS:
            if k not in fm:
                problems.append(f"frontmatter missing key '{k}'")
        if fm.get("generated_for") != "EDA":
            problems.append(f"frontmatter generated_for must be 'EDA', got {fm.get('generated_for')!r}")

    # 2. five fixed sections, correct headings, in order
    pos = [md.find(h) for h in SECTION_HEADINGS]
    for h, p in zip(SECTION_HEADINGS, pos):
        if p == -1:
            problems.append(f"missing fixed section heading: '{h}'")
    present = [p for p in pos if p != -1]
    if present != sorted(present):
        problems.append("fixed sections are out of order")

    # 3. machine-readable block parses + required keys + correct shapes
    try:
        block = md.split("```yaml", 1)[1].split("```", 1)[0]
        mr = yaml.safe_load(block)
    except Exception as e:
        mr = None
        problems.append(f"machine-readable block does not parse as YAML: {e}")
    if isinstance(mr, dict):
        for k in MACHINE_KEYS:
            if k not in mr:
                problems.append(f"machine block missing key '{k}'")
        if not isinstance(mr.get("role_map"), dict):
            problems.append("role_map must be a mapping {column: role}")
        if not isinstance(mr.get("columns"), list):
            problems.append("columns must be a list")
        else:
            for c in mr["columns"]:
                if not all(x in c for x in ("name", "dtype", "non_null")):
                    problems.append(f"columns[] entry missing name/dtype/non_null: {c}")
                    break
        if not isinstance(mr.get("anomalies"), list):
            problems.append("anomalies must be a list")
    elif mr is not None:
        problems.append("machine-readable block is not a mapping")

    # 4. required roles bound (mirror of the gate); R7 both ends present
    roles = set(schema["role_map"].values())
    for r in REQUIRED_ROLES:
        if r not in roles:
            problems.append(f"required role not bound: {r}")
    if "R7-awareness" not in roles:
        problems.append("no R7-awareness KPI (rate denominator) bound")
    if not ({"R7-engagement", "R7-conversion"} & roles):
        problems.append("no R7-engagement/R7-conversion KPI (rate numerator) bound")

    # 5. join key present + unique
    if not schema.get("join_key"):
        problems.append("no R1 join key")
    elif not schema.get("join_key_unique"):
        problems.append("R1 join key is not unique (report duplicates explicitly)")

    # 6. R4 maps every level to a track; AT LEAST ONE track non-empty (single-track
    #    deploys are legitimate — data.methodology Validation gate:
    #    an empty track is a REPORTED condition, not a failure; only zero tracks fail).
    sb = schema.get("split_basis")
    if not sb:
        problems.append("no recognized split basis (R4)")
    else:
        tt = sb.get("track_totals", {})
        if not any(v > 0 for v in tt.values()):
            problems.append(f"R4 maps to NO non-empty track: {tt}")

    return problems


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--domain-digest", required=True)
    ap.add_argument("--schema-json", required=True)
    ap.add_argument("--video-linkage", default=None)
    ap.add_argument("--status", default="OK")
    ap.add_argument("--artifacts", default=None, help="comma-separated artifact paths for frontmatter")
    ap.add_argument("--out", required=True)
    ap.add_argument("--decision-log", required=True)
    args = ap.parse_args()

    log_path = Path(args.decision_log)
    log_path.parent.mkdir(parents=True, exist_ok=True)

    schema = json.loads(Path(args.schema_json).read_text())
    digest_md = Path(args.domain_digest).read_text() if Path(args.domain_digest).exists() else ""
    if not digest_md.strip():
        log_decision(log_path, "fail_and_diagnose",
                     {"reason": f"domain digest missing/empty: {args.domain_digest}"})
        sys.exit(f"ERROR (fail-and-diagnose): domain digest missing/empty at {args.domain_digest}")
    vlink = (json.loads(Path(args.video_linkage).read_text())
             if args.video_linkage and Path(args.video_linkage).exists() else None)
    artifacts = (args.artifacts.split(",") if args.artifacts else DEFAULT_ARTIFACTS)

    md = render(schema, digest_md, vlink, args.status, artifacts)
    problems = self_check(md, schema)

    if problems:
        log_decision(log_path, "emit_refused", {"problems": problems})
        print("SELF-CHECK FAILED — DATA_context.md NOT written:", file=sys.stderr)
        for p in problems:
            print(f"  - {p}", file=sys.stderr)
        sys.exit(2)

    Path(args.out).write_text(md)
    log_decision(log_path, "emit_ok",
                 {"out": str(args.out), "n_columns": len(schema["columns"]),
                  "n_r7_awareness": sum(1 for r in schema["role_map"].values() if r == "R7-awareness")})
    print(f"DATA_context.md written ({len(schema['columns'])} columns, "
          f"self-check passed) -> {args.out}")


if __name__ == "__main__":
    main()
