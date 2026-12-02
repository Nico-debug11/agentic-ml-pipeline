#!/usr/bin/env python3
"""inherit_and_target.py — role_map pass-through + the single target_candidate fn.

THE BUG-KILLER. `target_candidate` has exactly ONE definition here, with a
built-in self-test. No block re-derives it. The historic bug (marking an
R7-awareness denominator like `reach` as a target) cannot recur because:
  1. this is the only place the rule lives, and
  2. --selftest asserts the rule before any output is produced.

CONTRACT: role values carry their R7 sub-role suffix VERBATIM, exactly as DATA
inferred and EDA passed through — `R7-awareness`, `R7-engagement`,
`R7-conversion` (NOT a bare `R7` + a separate sub-role field). So the rule is a
pure function of the single role string:

    target_candidate(role) == role in {"R7-engagement", "R7-conversion"}

`R7-awareness` (the rate denominator, e.g. reach) and every non-R7 role are
False. NEVER use role.startswith("R7") — that wrongly flags awareness.

Usage:
    python inherit_and_target.py --eda-context <EDA_context.md|role_map.json> \
        --out fe_targets.json [--selftest]
"""
import argparse
import json
import sys
from pathlib import Path

R7_TARGET_ROLES = {"R7-engagement", "R7-conversion"}


def target_candidate(role: str) -> bool:
    """THE definition. True iff R7-engagement or R7-conversion; else False."""
    return role in R7_TARGET_ROLES


def _selftest():
    cases = [
        ("R7-awareness", False),   # the exact historic bug -> must be False
        ("R7-engagement", True),
        ("R7-conversion", True),
        ("R7", False),             # a bare bucket (should not occur) is not a target
        ("R1", False), ("R4", False), ("R5", False),
        ("R8-brand", False), ("R8-industry", False),
        ("temporal", False), ("flag", False), ("text", False), ("rolling", False),
    ]
    for role, expected in cases:
        got = target_candidate(role)
        assert got == expected, f"SELFTEST FAILED: target_candidate({role!r})={got}, want {expected}"
    print(f"target_candidate self-test: PASSED ({len(cases)}/{len(cases)})")


def load_role_map(path: Path) -> dict:
    """Return {col: role}. Accept a role_map.json ({col: role} or {col: {role}})
    OR an EDA_context.md / DATA_context.md — lifting the `role_map:` mapping from
    its fenced machine-readable yaml block (no re-bind)."""
    if path.suffix.lower() == ".json":
        raw = json.loads(path.read_text())
        return {c: (v if isinstance(v, str) else (v or {}).get("role")) for c, v in raw.items()}
    import yaml
    text = path.read_text()
    if "```yaml" not in text:
        return {}
    block = yaml.safe_load(text.split("```yaml", 1)[1].split("```", 1)[0]) or {}
    rm = block.get("role_map", {})
    return rm if isinstance(rm, dict) else {}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--eda-context", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--selftest", action="store_true")
    args = ap.parse_args()

    if args.selftest:
        _selftest()  # aborts via AssertionError if the rule is ever broken

    role_map = load_role_map(Path(args.eda_context))
    if not role_map:
        sys.exit("ERROR (fail-and-diagnose): empty/unreadable role_map from EDA_context")

    out = {name: {"role": role, "target_candidate": target_candidate(role)}
           for name, role in role_map.items()}
    Path(args.out).write_text(json.dumps(out, indent=2, ensure_ascii=False))
    n_t = sum(1 for v in out.values() if v["target_candidate"])
    print(f"Wrote {len(out)} columns, {n_t} target_candidate=true -> {args.out}")


if __name__ == "__main__":
    main()
