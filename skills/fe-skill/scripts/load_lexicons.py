#!/usr/bin/env python3
"""load_lexicons.py — verbatim lexicon loader with sha256 hash-guard.

The FE domain lexicons live in `fe.lexicons.md` (in `wiki/`) as **Python
set/list literals inside code fences** — `sponsored_tags = { '#ad', ... }`
(set-membership blacklist) and `cta_keywords_it = [ r'...', ... ]` (regex
patterns). They are RECIPE, used VERBATIM (CLAUDE §7) and never silently
mutated. This loader extracts every quoted string literal from each named block
(comment lines carry no quoted tokens, so they are ignored) and writes a sha256
lockfile; on a later run a changed hash STOPS — a lexicon change is a deliberate
methodology edit, not something FE absorbs quietly.

Output JSON: { "sponsored_tags": [...], "cta_keywords_it": [...] }. Usage:
sponsored_tags is set-membership over extracted '#\\w+' hashtags;
cta_keywords_it is joined with '|' for re.findall (regex). The loader does NOT
interpret them — it preserves them verbatim for the text builder.

Usage:
    python load_lexicons.py --lexicons <wiki/.../fe.lexicons.md> \
        --out fe_lexicons.json --lockfile fe_lexicons.lock \
        [--names sponsored_tags,cta_keywords_it]
"""
import argparse
import hashlib
import json
import re
import sys
from pathlib import Path

DEFAULT_NAMES = ["sponsored_tags", "cta_keywords_it"]


def extract_block(text: str, name: str) -> str:
    """Return the source slice of `name = { ... }` or `name = [ ... ]`,
    balancing the opening/closing bracket so we capture the whole literal."""
    m = re.search(rf"{re.escape(name)}\s*=\s*([\{{\[])", text)
    if not m:
        return ""
    open_ch = m.group(1)
    close_ch = "}" if open_ch == "{" else "]"
    i = m.end() - 1
    depth = 0
    for j in range(i, len(text)):
        if text[j] == open_ch:
            depth += 1
        elif text[j] == close_ch:
            depth -= 1
            if depth == 0:
                return text[i:j + 1]
    return ""


def _strip_comment(line: str) -> str:
    """Truncate a Python line at the first '#' that is NOT inside a string literal,
    so commented-out (inactive) entries are excluded — entries keep their in-quote
    '#' (e.g. '#ad')."""
    q = None
    for i, ch in enumerate(line):
        if q:
            if ch == q and line[i - 1] != "\\":
                q = None
        elif ch in "'\"":
            q = ch
        elif ch == "#":
            return line[:i]
    return line


def extract_literals(block: str) -> list:
    """Every quoted string literal, in order, VERBATIM (no de-dup, so a list stays
    faithful; a set naturally collapses dups anyway). Comment lines are skipped.
    Handles '...', \"...\", and r'...'/r\"...\" prefixes."""
    out = []
    pat = re.compile(r"[rR]?'((?:[^'\\]|\\.)*)'|[rR]?\"((?:[^\"\\]|\\.)*)\"")
    for line in block.splitlines():
        code = _strip_comment(line)
        for m in pat.finditer(code):
            out.append(m.group(1) if m.group(1) is not None else m.group(2))
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--lexicons", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--lockfile", required=True)
    ap.add_argument("--names", default=",".join(DEFAULT_NAMES))
    args = ap.parse_args()

    p = Path(args.lexicons)
    if not p.exists():
        sys.exit(f"ERROR (conditional-skip candidate): lexicon file absent: {p} "
                 "(skip text-from-lexicon features and log)")
    raw = p.read_bytes()
    digest = hashlib.sha256(raw).hexdigest()

    lock = Path(args.lockfile)
    if lock.exists() and lock.read_text().strip() != digest:
        sys.exit(f"ERROR (fail-and-diagnose): lexicon hash changed.\n"
                 f"  was: {lock.read_text().strip()}\n  now: {digest}\n"
                 "Lexicons must be verbatim. If intentional, update the methodology "
                 "and remove the lockfile deliberately.")

    text = raw.decode("utf-8", errors="replace")
    lex = {}
    for name in [n.strip() for n in args.names.split(",") if n.strip()]:
        block = extract_block(text, name)
        if not block:
            sys.exit(f"ERROR (fail-and-diagnose): lexicon '{name}' not found in {p}")
        lex[name] = extract_literals(block)

    Path(args.out).write_text(json.dumps(lex, indent=2, ensure_ascii=False))
    lock.write_text(digest + "\n")
    print(f"Loaded { {k: len(v) for k, v in lex.items()} }, sha256={digest[:12]}… -> {args.out}")


if __name__ == "__main__":
    main()
