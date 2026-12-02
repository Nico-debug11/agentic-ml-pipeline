#!/usr/bin/env python3
"""render_eda_overview.py — self-contained themed HTML companion for the EDA plots.

Reads plot_manifest.json (written by plot_eda.py) + the PNGs it points to and
assembles ONE self-contained `eda_overview.html` using the SAME design tokens as
the BA dashboard (skills/_shared/viz_theme.py) — cards, stats, per-chart panels,
STO/TT-R variants side by side. Purely deterministic: content = the manifest;
no judgement, no numbers invented. PNGs are embedded base64 so the file travels.

Usage:
  python render_eda_overview.py --manifest <plots/plot_manifest.json> \
      --out <findings/eda_overview.html> [--title "..."]
"""
import argparse
import base64
import html
import json
import re
import sys
from collections import OrderedDict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "_shared"))
import viz_theme as T



def b64(path):
    p = Path(path)
    if not p.is_file():
        return None
    return "data:image/png;base64," + base64.b64encode(p.read_bytes()).decode()


def md2html(md):
    """Tiny deterministic markdown -> HTML for the agents' interpretation docs:
    headings, bold/italic/code, bullet & numbered lists, tables, paragraphs."""
    out, in_ul, in_ol, in_tb = [], False, False, False

    def close_lists():
        nonlocal in_ul, in_ol, in_tb
        if in_ul: out.append("</ul>"); in_ul = False
        if in_ol: out.append("</ol>"); in_ol = False
        if in_tb: out.append("</tbody></table>"); in_tb = False

    def inline(s):
        s = html.escape(s)
        s = re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", s)
        s = re.sub(r"(?<!\*)\*([^*]+)\*(?!\*)", r"<i>\1</i>", s)
        s = re.sub(r"`([^`]+)`", r"<code>\1</code>", s)
        return s

    lines = md.splitlines()
    # skip a leading YAML frontmatter block
    if lines and lines[0].strip() == "---":
        try:
            lines = lines[lines.index("---", 1) + 1:]
        except ValueError:
            pass
    for ln in lines:
        s = ln.rstrip()
        if re.match(r"^#{1,6}\s", s):
            close_lists()
            lvl = min(len(s) - len(s.lstrip("#")), 4)
            out.append(f"<h{lvl + 2}>{inline(s.lstrip('#').strip())}</h{lvl + 2}>")
        elif s.strip().startswith("|"):
            cells = [inline(c.strip()) for c in s.strip().strip("|").split("|")]
            if set("".join(cells)) <= set("-: "):
                continue
            if not in_tb:
                close_lists()
                out.append("<table><tbody>"); in_tb = True
            out.append("<tr>" + "".join(f"<td>{c}</td>" for c in cells) + "</tr>")
        elif re.match(r"^\s*[-*]\s+", s):
            if in_tb: out.append("</tbody></table>"); in_tb = False
            if not in_ul: out.append("<ul>"); in_ul = True
            item = re.sub(r"^\s*[-*]\s+", "", s)
            out.append(f"<li>{inline(item)}</li>")
        elif re.match(r"^\s*\d+\.\s+", s):
            if in_tb: out.append("</tbody></table>"); in_tb = False
            if not in_ol: out.append("<ol>"); in_ol = True
            item = re.sub(r"^\s*\d+\.\s+", "", s)
            out.append(f"<li>{inline(item)}</li>")
        elif not s.strip():
            close_lists()
        else:
            close_lists()
            out.append(f"<p>{inline(s.strip())}</p>")
    close_lists()
    return "\n".join(out)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--manifest", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--title", default="Exploratory data overview")
    ap.add_argument("--findings-dir", default=None,
                    help="folder with the agents' interpretation docs (EDA_observations.md, "
                         "EDA_{tabular,video}_findings.md); default: the --out folder")
    args = ap.parse_args()

    manifest = json.loads(Path(args.manifest).read_text())
    base = Path(args.manifest).resolve().parent
    ok = [m for m in manifest if m.get("status") == "ok"]
    n_skip = sum(1 for m in manifest if m.get("status") != "ok")

    # group by chart id, keeping the manifest order; each group holds its track variants
    groups = OrderedDict()
    for m in ok:
        groups.setdefault(m["id"], []).append(m)

    tracks = sorted({m.get("track") for m in ok if m.get("track")})
    cards = []
    for cid, variants in groups.items():
        title = variants[0].get("title") or cid
        kind = variants[0].get("kind", "")
        cols = ", ".join(variants[0].get("columns", []))
        imgs = []
        for v in sorted(variants, key=lambda x: x.get("track") or ""):
            p = Path(v["path"])
            src = b64(p if p.is_absolute() else base / p.name)
            if src:
                imgs.append(f'<img alt="{html.escape(title)}" src="{src}">')
        if not imgs:
            continue
        cards.append(
            f'<div class="card"><div class="hd"><b>{html.escape(title)}</b>'
            f'<span>{html.escape(kind)} · {html.escape(cols)}</span></div>'
            + "".join(imgs) + "</div>")

    chips = "".join(f'<span class="chip acc">{html.escape(t)}</span>' for t in tracks)

    # optional logos (single source: skills/_shared/assets; none ship with the repository)
    logos = []
    for path in T.logo_paths():
        h = 42
        src = b64(Path(path))
        if src:
            logos.append(f'<img src="{src}" alt="" style="height:{h}px;width:auto">')
    logo_html = "".join(logos)

    # the agents' written interpretations of the charts (trace of what was read INTO them)
    findings_dir = Path(args.findings_dir) if args.findings_dir else Path(args.out).resolve().parent
    interp_cards = []
    for fn, title, sub in (
            ("EDA_observations.md", "Key observations, candidate ideas & anomalies",
             "assembled at the exploration fan-in — the substantive readings of the charts"),
            ("EDA_tabular_findings.md", "Tabular exploration findings",
             "distributions, KPI statistics, categorical breakdowns, two-track differences"),
            ("EDA_video_findings.md", "Video / media exploration findings",
             "media-feature distributions, missingness, correlations with reach")):
        p = findings_dir / fn
        if not p.exists():
            continue
        interp_cards.append(
            f'<div class="card" style="grid-column:1/-1"><div class="hd"><b>{html.escape(title)}</b>'
            f'<span>{html.escape(sub)}</span></div>'
            f'<div style="padding:var(--s4) var(--s5);font-size:var(--t-sm)">{md2html(p.read_text())}</div></div>')
    interp_html = ""
    if interp_cards:
        interp_html = (
            "<h2>Agent interpretations</h2>\n"
            '<p class="lead">What the exploration phase read into these charts — the analysts\' '
            "written findings, embedded verbatim so the interpretation that guided the later "
            "phases travels with the charts.</p>\n" + "".join(interp_cards))

    page = f"""<!DOCTYPE html><html lang="en"><head>
<meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>{html.escape(args.title)}</title>
<style>{T.BASE_CSS}
.topbar img{{display:inline-block;margin-right:var(--s3)}}
table{{border-collapse:collapse;margin:var(--s3) 0;font-size:var(--t-xs)}}
td{{border:1px solid var(--border);padding:4px 8px}}
h3,h4,h5{{margin:var(--s4) 0 var(--s1)}}
</style></head><body><div class="wrap">
<div class="topbar">{logo_html}<div class="title"><b>{html.escape(args.title)}</b>
<span>Exploratory data overview · same visual identity as the analytics dashboard</span></div>
<div class="meta">Charts are descriptive (exploration), not model evidence.<br>
Generated from the chart manifest — one panel per chart, track variants side by side.</div></div>
<div class="stats">
  <div class="stat"><div class="n">{len(groups)}</div><div class="l">charts</div></div>
  <div class="stat"><div class="n">{len(ok)}</div><div class="l">rendered panels</div></div>
  <div class="stat"><div class="n">{len(tracks)}</div><div class="l">tracks</div></div>
  <div class="stat"><div class="n">{n_skip}</div><div class="l">skipped</div></div>
</div>
<div>{chips}</div>
<h2>Charts</h2>
<p class="lead">Distributions, relationships and correlations explored on the two content
tracks before any modelling. Heavy-tailed measures are shown on a log scale (noted on the
chart); medians are annotated on distributions.</p>
<div class="grid">{''.join(cards)}</div>
{interp_html}
<footer>Exploratory data overview. Self-contained file;
charts and interpretations embedded.</footer>
</div></body></html>"""

    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(page)
    print(f"eda_overview.html written ({out.stat().st_size} bytes, {len(groups)} charts) -> {out}")


if __name__ == "__main__":
    main()
