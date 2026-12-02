#!/usr/bin/env python3
"""model_common.py — shared helpers for the MODEL block skill.

Single source of truth for the *contract* parsing every MODEL script depends on:
the inherited role_map + per-track NA/target contract from `PREP_context.md`
(machine-readable §1 block) — OR a plain `{col: role}` JSON. Plus role resolution,
the decision-log helper, and the unit-id convention. No hard-coded column names:
everything is resolved BY ROLE from the inherited contract (CLAUDE §7).

The PREP_context machine block (the authoritative inherited contract) is:

    role_map: {<col>: <role-with-suffix>}        # e.g. reach: R7-awareness
    tracks_detail:
      <TRACK>:
        row_count: <int>
        columns:
          - {name, dtype, role, na_kind, na_fill, n_missing, target_candidate}

This module never restates domain rules; it only parses the contract and resolves
roles. When this code and `model.methodology.md` disagree, the methodology wins.
"""
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

try:
    import yaml
except ImportError:
    yaml = None

# R7 sub-roles (suffix-encoded in the role_map — never the bare bucket "R7").
R7_NUMERATOR_ROLES = {"R7-engagement", "R7-conversion"}   # rate numerator candidates
R7_DENOMINATOR_ROLE = "R7-awareness"                       # rate denominator (exposure)
# Declared awareness tie-break order (methodology: highest coverage, ties by this order).
AWARENESS_ORDER = ["reach", "impressions", "views"]


def _parse_yaml_fence(text):
    """Return the first ```yaml ...``` fenced block parsed as a dict (or None)."""
    if "```yaml" not in text:
        return None
    blk = text.split("```yaml", 1)[1].split("```", 1)[0]
    if yaml is None:
        sys.exit("ERROR: pyyaml required to parse the PREP_context machine block.")
    return yaml.safe_load(blk)


def load_prep_context(path):
    """Load the inherited contract.

    Returns (role_map, tracks_detail):
      role_map      : {col: role}  (pass-through, roles carry their R7/R8 suffix)
      tracks_detail : {track: {row_count, columns: {col: {role,na_kind,na_fill,
                      n_missing,target_candidate,dtype}}}}  (empty if a plain JSON role_map)
    Accepts either PREP_context.md (machine block) or a {col: role} JSON.
    """
    p = Path(path)
    if not p.exists():
        sys.exit(f"ERROR (fail-and-diagnose): inherited handoff missing: {path}")
    if p.suffix.lower() == ".json":
        rm = json.loads(p.read_text())
        # tolerate {col: role} or {col: {role: ...}}
        role_map = {c: (v if isinstance(v, str) else v.get("role")) for c, v in rm.items()}
        return role_map, {}
    block = _parse_yaml_fence(p.read_text())
    if not isinstance(block, dict) or "role_map" not in block:
        sys.exit(f"ERROR (fail-and-diagnose): {path} has no parseable role_map machine block.")
    role_map = dict(block["role_map"])
    tracks_detail = {}
    for tr, d in (block.get("tracks_detail") or {}).items():
        cols = {}
        for c in d.get("columns", []):
            cols[c["name"]] = {k: c.get(k) for k in
                               ("role", "na_kind", "na_fill", "n_missing",
                                "target_candidate", "dtype")}
        tracks_detail[tr] = {"row_count": d.get("row_count"),
                             "path": d.get("path"), "columns": cols}
    return role_map, tracks_detail


def resolve_path(path_str, data_root):
    """Resolve a (possibly relative, possibly 'pipeline-data/...'-prefixed) artifact
    path against a data root, trying a few sensible bases. Returns the first that
    exists, else the most plausible absolute path."""
    from pathlib import Path as _P
    if not path_str:
        return None
    p = _P(path_str)
    if p.is_absolute() and p.exists():
        return str(p)
    root = _P(data_root)
    cands = []
    # Upstream blocks write logical paths with the canonical 'pipeline-data/' prefix whatever the
    # workspace folder is called: resolve those inside data_root FIRST, so a sibling folder that
    # happens to be named 'pipeline-data' is never read by mistake.
    if _P(path_str).parts[:1] == ("pipeline-data",):
        cands.append(root / _P(*_P(path_str).parts[1:]))
    cands += [root / path_str, root.parent / path_str]
    # strip a leading 'pipeline-data/' if data_root already points inside it
    parts = _P(path_str).parts
    if parts and parts[0] == root.name:
        cands.append(root.parent / path_str)
        cands.append(root / _P(*parts[1:]))
    for c in cands:
        if c.exists():
            return str(c)
    return str(cands[0])


def cols_for_role(role_map, role):
    """All columns bound to exactly `role`."""
    return [c for c, r in role_map.items() if r == role]


def cols_for_role_prefix(role_map, prefix):
    """All columns whose role starts with `prefix` (e.g. 'R7', 'R8')."""
    return [c for c, r in role_map.items() if str(r).startswith(prefix)]


def numerator_candidates(role_map):
    """Columns eligible as a rate numerator (R7 engagement/conversion)."""
    return [c for c, r in role_map.items() if r in R7_NUMERATOR_ROLES]


def awareness_candidates(role_map):
    """Columns eligible as the rate denominator (R7-awareness)."""
    return cols_for_role(role_map, R7_DENOMINATOR_ROLE)


def log_decision(log_path, kind, detail, worker="model"):
    """Append one JSON record per line to the MODEL decision log."""
    rec = {"ts": datetime.now(timezone.utc).isoformat(), "block": "MODEL",
           "worker": worker, "kind": kind, **detail}
    Path(log_path).parent.mkdir(parents=True, exist_ok=True)
    with open(log_path, "a") as f:
        f.write(json.dumps(rec, ensure_ascii=False) + "\n")


def utc_now_iso():
    return datetime.now(timezone.utc).isoformat()
