#!/usr/bin/env python3
"""render_dashboard.py — ba-design (deliverable 2): the GRAPHICAL HTML dashboard.

Reads ONLY BA_insights.md (+ the plots it references). EVIDENCE-BOUND: renders
nothing not already in BA_insights.md — the design layer (shared design
system) is FORM ONLY.

The HTML is the graphical companion to the written PDF:
  - a "Model validity" gallery embedding ALL diagnostic plots of every unit
    (confusion matrix, per-industry QWK, Train/CV/Test gap, every per-industry
    SHAP-CI) with the headline metrics;
  - the concise "Recommended actions" (terse imperatives) as filterable cards
    (by unit / industry / track / actionable-only), each with its SHAP magnitude bar.
The detailed descriptive managerial implications live in the PDF, not here.

Design: a light academic theme — tinted neutrals (no pure
black/grey), one restrained accent, a modular type scale, a spacing
scale, accessible focus states, reduced-motion support and a print stylesheet.
Self-contained single file (plots, and the optional logos, inlined as base64).
"""
import argparse
import base64
import html
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "_shared"))
import ba_common as C
import decision_narrative as DN
import viz_theme as T



def _rqwk_html(metrics):
    """Split-robust Test QWK 'mean ± sd' for a dashboard chip (fallback to single value)."""
    rm = metrics.get("test_qwk_robust_mean")
    if rm is None:
        return str(metrics.get("test_qwk"))
    return f"{rm:.3f} &plusmn; {metrics.get('test_qwk_robust_sd', 0.0):.3f}"


def b64_file(path):
    if not path or not os.path.isfile(path):
        return None
    with open(path, "rb") as f:
        return "data:image/png;base64," + base64.b64encode(f.read()).decode("ascii")


def fig_block(rel_path, caption, data_root):
    uri = b64_file(C.to_abs(rel_path, data_root))
    cap = html.escape(caption)
    if uri:
        return f'<figure><img loading="lazy" src="{uri}" alt="{cap}"/><figcaption>{cap}</figcaption></figure>'
    # missing plot: silently omitted, never announced with a placeholder — the same
    # policy the report applies (business.methodology, "Prose, plots and placeholders")
    return ""


def validity_section(ba, data_root):
    blocks = []
    for m in ba.model_validation:
        seg = f" / {m['platform_segment']}" if m["platform_segment"] not in ("none", None) else ""
        mt = m["metrics"]
        sev = m["overfit"]["severity"]
        sev_cls = {"SEVERE": "warn", "MODERATE": "note"}.get(sev, "ok")
        pir = "".join(
            f"<tr><td>{html.escape(d['industry'])}</td><td class='num'>{d['n_test']}</td>"
            f"<td class='num'>{d['test_qwk']}</td><td>{'sparse' if d['sparse'] else ''}</td></tr>"
            for d in m["per_industry"])
        figs = []
        for key, cap in (("qwk_gap", "Train / CV / Test QWK"), ("confusion", "Test confusion matrix"),
                         ("per_industry", "Per-industry QWK")):
            if m["plots"].get(key):
                figs.append(fig_block(m["plots"][key], f"{m['id']} — {cap}", data_root))
        if m["plots"].get("shap_combined"):
            figs.append(fig_block(m["plots"]["shap_combined"], f"{m['id']} — SHAP by industry", data_root))
        for ind, p in sorted((m["plots"].get("shap_by_industry") or {}).items()):
            figs.append(fig_block(p, f"{m['id']} — SHAP (95% CI): {ind}", data_root))
        if m["plots"].get("vi_global"):
            figs.append(fig_block(m["plots"]["vi_global"],
                                  f"{m['id']} — global variable importance (permutation + impurity)", data_root))
        for ind, p in sorted((m["plots"].get("vi_by_industry") or {}).items()):
            figs.append(fig_block(p, f"{m['id']} — variable importance (mean |SHAP|, 95% CI): {ind}", data_root))
        sel = m.get("selected_features") or []
        feat_line = (f'<p class="feat"><b>Model features ({len(sel)}):</b> '
                     + ", ".join(f"<code>{html.escape(f)}</code>" for f in sel) + "</p>") if sel else ""
        caveats = "".join(f"<li>{html.escape(c)}</li>" for c in m["caveats"])
        blocks.append(f"""
        <article class="unit">
          <header class="unit-head">
            <h3>{html.escape(m['id'])}</h3>
            <span class="unit-sub">{html.escape(m['track'])}{html.escape(seg)} · {html.escape(m['rate_short'])} = {html.escape(m['target']['formula'])}</span>
          </header>
          <div class="chips">
            <span class="chip">Train QWK&nbsp;<b>{mt['train_qwk']}</b></span>
            <span class="chip">CV QWK&nbsp;<b>{mt['cv_qwk']}</b></span>
            <span class="chip">Test QWK (robust)&nbsp;<b>{_rqwk_html(mt)}</b></span>
            <span class="chip {sev_cls}">overfit {sev} · gap {m['overfit']['gap']}</span>
            <span class="chip {'ok' if m['methodology_ok'] else 'warn'}">diagnostics {'passed' if m['methodology_ok'] else 'failed'}</span>
            <span class="chip {'ok' if m['usable_for_actionable'] else 'warn'}">usable {str(m['usable_for_actionable']).lower()}</span>
          </div>
          <table class="pi"><thead><tr><th>Industry</th><th class="num">n test</th><th class="num">QWK</th><th></th></tr></thead><tbody>{pir}</tbody></table>
          {feat_line}
          {('<ul class="caveats">' + caveats + '</ul>') if caveats else ''}
          <div class="gallery">{''.join(figs)}</div>
        </article>""")
    return "\n".join(blocks)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--insights", required=True, help="BA_insights.md")
    ap.add_argument("--data-root", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--decision-log", required=True)
    args = ap.parse_args()

    log = C.DecisionLog(args.decision_log, "ba-design")
    raw = open(args.insights, encoding="utf-8").read()
    try:
        ba = C.BAInsights(raw)
    except C.ContractError as e:
        log.add("fail_and_diagnose", reason=f"BA_insights.md non-conformant: {e}"); log.flush()
        raise SystemExit(str(e))

    meta = ba.meta
    cards = []
    for i in ba.insights:
        itype = i.get("insight_type", "driver")
        sh = i.get("shap") or {}
        card = {
            "id": i["id"], "type": itype, "unit": i["unit"], "track": i["track"],
            "segment": i.get("platform_segment", "none"), "industry": i["industry"],
            "driver": i["driver"], "direction": i["direction"], "kind": i.get("action_kind", ""),
            "actionable": bool(i["actionable"]),
            "action": i.get("recommended_action") or "",
            "implication": i["implication"],
            "shap_mean": sh.get("mean"), "ci_low": sh.get("ci_low"), "ci_high": sh.get("ci_high"),
            "stat": sh.get("stat"),
        }
        # variable-importance cards carry their ranked mini-table (top 5)
        if itype == "vi_global":
            card["vi_top"] = [{"f": r["feature"], "v": r["perm_qwk_drop_mean"],
                               "sig": bool(r["perm_significant"])}
                              for r in (i.get("vi") or {}).get("global", [])[:5]]
            card["vi_label"] = "QWK drop when shuffled"
        elif itype == "vi_industry":
            card["vi_top"] = [{"f": r["driver"], "v": r["mean_abs_shap"], "sig": True}
                              for r in (i.get("vi") or {}).get("ranking", [])[:5]]
            card["vi_label"] = "mean |SHAP|"
        cards.append(card)
    # escaped for an inline <script>: a '</script>' inside a driver or industry name must not end it
    payload = (json.dumps(cards, ensure_ascii=False).replace("<", "\\u003c").replace(">", "\\u003e")
               .replace("&", "\\u0026").replace("\u2028", "\\u2028").replace("\u2029", "\\u2029"))
    units = sorted({c["unit"] for c in cards})
    inds = sorted({c["industry"] for c in cards})
    tracks = sorted({c["track"] for c in cards})

    page = HTML_TEMPLATE
    repl = {
        "__CSS_ROOT__": T.CSS_ROOT,
        "__LOGOS__": "".join(
            f'<img class="logo" src="{b64_file(p)}" alt=""/><span class="divider"></span>'
            for p in T.logo_paths()),
        "__N_INS__": str(meta.get("n_insights", len(cards))),
        "__N_ACT__": str(meta.get("n_actionable", 0)),
        "__N_CAV__": str(meta.get("n_caveat", 0)),
        "__N_UNITS__": str(len(ba.model_validation)),
        "__MIN_QWK__": str(meta.get("min_test_qwk", "")),
        "__VALIDITY__": validity_section(ba, args.data_root),
        "__UNIT_OPTS__": "".join(f"<option>{html.escape(u)}</option>" for u in units),
        "__IND_OPTS__": "".join(f"<option>{html.escape(i)}</option>" for i in inds),
        "__TRACK_OPTS__": "".join(f"<option>{html.escape(t)}</option>" for t in tracks),
        "__PAYLOAD__": payload,
    }
    for k, v in repl.items():
        page = page.replace(k, v)

    # READER-CLEAN self-check on the VISIBLE text (tags/script/style stripped): a
    # user-facing deliverable must carry no internal-machinery references.
    import re as _re
    visible = _re.sub(r"<script.*?</script>|<style.*?</style>", " ", page, flags=_re.S)
    visible = _re.sub(r"<[^>]+>", " ", visible)
    violations = DN.reader_clean_violations(visible)
    if violations:
        log.add("fail_and_diagnose", reason="reader-clean check failed (dashboard)",
                violations=[f"{t} ({lab}): …{ctx}…" for t, lab, ctx in violations[:20]])
        log.flush()
        print("READER-CLEAN CHECK FAILED — dashboard NOT written:", file=sys.stderr)
        for t, lab, ctx in violations[:20]:
            print(f"  - {t!r} [{lab}]  …{ctx}…", file=sys.stderr)
        raise SystemExit(2)

    os.makedirs(os.path.dirname(args.out) or ".", exist_ok=True)
    with open(args.out, "w", encoding="utf-8") as f:
        f.write(page)
    size = os.path.getsize(args.out)
    log.add("deliverable_produced", artifact=args.out, kind="graphical_html_dashboard",
            size_bytes=size, n_action_cards=len(cards))
    log.flush()
    print(f"dashboard.html written ({size} bytes, {len(cards)} cards) -> {args.out}")


HTML_TEMPLATE = """<!DOCTYPE html><html lang="en"><head>
<meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>Business Analytics Dashboard</title>
<style>
/* ---- design tokens — injected from skills/_shared/viz_theme.py (single source) ---- */
__CSS_ROOT__
*{box-sizing:border-box;margin:0;padding:0}
html{scroll-behavior:smooth}
body{background:var(--bg);color:var(--ink);
  font-family:ui-sans-serif,system-ui,-apple-system,"Helvetica Neue",Arial,sans-serif;
  font-size:15px;line-height:1.55;-webkit-font-smoothing:antialiased;text-rendering:optimizeLegibility}
.num,.mono{font-family:ui-monospace,"SF Mono",Menlo,Consolas,monospace;font-variant-numeric:tabular-nums}
a{color:var(--accent-ink);text-decoration:none}
:focus-visible{outline:2.5px solid var(--accent);outline-offset:2px;border-radius:4px}

/* ---- header ---- */
.topbar{background:var(--surface);border-bottom:1px solid var(--border);
  padding:var(--s4) var(--s6);display:flex;align-items:center;gap:var(--s5)}
.brand{display:flex;align-items:center;gap:var(--s4)}
.brand .logo{height:40px;width:auto;display:block}
.brand .divider{width:1px;height:38px;background:var(--border-strong)}
.brand .title{display:flex;flex-direction:column;line-height:1.2}
.brand .title b{font-size:var(--t-lg);font-weight:700;letter-spacing:-.01em}
.brand .title span{font-size:var(--t-xs);color:var(--muted);text-transform:uppercase;letter-spacing:.08em}
.topbar .meta{margin-left:auto;font-size:var(--t-xs);color:var(--faint);text-align:right;max-width:46ch}
.accent-rule{height:3px;background:linear-gradient(90deg,var(--accent-bar),var(--accent) 60%,transparent)}

nav{position:sticky;top:0;z-index:10;background:rgba(251,251,248,.86);backdrop-filter:saturate(1.4) blur(8px);
  border-bottom:1px solid var(--border);padding:var(--s2) var(--s6);display:flex;gap:var(--s5)}
nav a{color:var(--muted);font-size:var(--t-sm);font-weight:500;padding:var(--s1) var(--s2);border-radius:6px}
nav a:hover{color:var(--ink);background:var(--surface-2)}

main{max-width:1180px;margin:0 auto;padding:var(--s6)}
section{margin-bottom:var(--s8)}
h2{font-size:var(--t-xl);font-weight:700;letter-spacing:-.015em;margin-bottom:var(--s2);
  padding-bottom:var(--s2);border-bottom:2px solid var(--accent-bar);display:inline-block}
.lead{color:var(--muted);font-size:var(--t-sm);margin-bottom:var(--s5);max-width:78ch}

/* ---- stat row ---- */
.stats{display:grid;grid-template-columns:repeat(4,1fr);gap:var(--s4);margin-bottom:var(--s5)}
.stat{background:var(--surface);border:1px solid var(--border);border-radius:var(--radius);
  padding:var(--s4) var(--s5);box-shadow:var(--shadow)}
.stat .n{font-size:var(--t-2xl);font-weight:700;letter-spacing:-.02em;line-height:1}
.stat .l{font-size:var(--t-xs);color:var(--muted);text-transform:uppercase;letter-spacing:.07em;margin-top:var(--s2)}
.stat.act .n{color:var(--up)} .stat.cav .n{color:var(--cav)}
.stat::before{content:"";display:block;width:28px;height:3px;border-radius:2px;background:var(--accent-bar);margin-bottom:var(--s3)}

/* ---- model validity ---- */
.unit{background:var(--surface);border:1px solid var(--border);border-radius:var(--radius);
  padding:var(--s5);margin-bottom:var(--s5);box-shadow:var(--shadow)}
.unit-head{display:flex;align-items:baseline;gap:var(--s3);flex-wrap:wrap;margin-bottom:var(--s3)}
.unit-head h3{font-size:var(--t-lg);font-weight:700}
.unit-sub{color:var(--muted);font-size:var(--t-sm)}
.chips{display:flex;gap:var(--s2);flex-wrap:wrap;margin-bottom:var(--s4)}
.chip{font-family:ui-monospace,Menlo,monospace;font-size:var(--t-xs);color:var(--muted);
  background:var(--surface-2);border:1px solid var(--border);border-radius:999px;padding:3px 10px}
.chip b{color:var(--ink)}
.chip.warn{background:var(--cav-soft);border-color:#E7C98A;color:var(--cav)}
.chip.ok{background:var(--up-soft);border-color:#AED4BE;color:var(--up)}
.chip.note{background:var(--accent-soft);border-color:#B9CFDF;color:var(--accent-ink)}
table.pi{border-collapse:collapse;font-size:var(--t-sm);margin-bottom:var(--s3);min-width:340px}
table.pi th,table.pi td{border-bottom:1px solid var(--border);padding:5px 14px 5px 0;text-align:left}
table.pi thead th{color:var(--muted);font-weight:600;font-size:var(--t-xs);text-transform:uppercase;letter-spacing:.05em}
table.pi td.num,table.pi th.num{text-align:right;font-family:ui-monospace,Menlo,monospace;font-variant-numeric:tabular-nums}
ul.caveats{list-style:none;border-left:3px solid var(--cav);background:var(--cav-soft);
  border-radius:0 var(--radius-sm) var(--radius-sm) 0;padding:var(--s3) var(--s4);margin:var(--s2) 0 var(--s4)}
ul.caveats li{color:var(--cav);font-size:var(--t-sm);margin:2px 0}
.gallery{display:grid;grid-template-columns:repeat(auto-fill,minmax(280px,1fr));gap:var(--s4);margin-top:var(--s4)}
figure{background:var(--surface-2);border:1px solid var(--border);border-radius:var(--radius-sm);padding:var(--s3);margin:0}
figure img{width:100%;height:auto;border-radius:6px;display:block;background:#fff}
figure figcaption{color:var(--muted);font-size:var(--t-xs);margin-top:var(--s2);text-align:center}
figure.missing{padding:var(--s6) var(--s4);text-align:center;color:var(--cav);background:var(--cav-soft)}

/* ---- controls + action cards ---- */
.controls{position:sticky;top:42px;z-index:9;background:var(--surface);border:1px solid var(--border);
  border-radius:var(--radius);padding:var(--s3) var(--s4);display:flex;gap:var(--s4);flex-wrap:wrap;
  align-items:center;margin-bottom:var(--s5);box-shadow:var(--shadow)}
.controls label{font-size:var(--t-xs);color:var(--muted);display:flex;align-items:center;gap:6px;text-transform:uppercase;letter-spacing:.05em}
.controls select{font:inherit;font-size:var(--t-sm);color:var(--ink);background:var(--bg);
  border:1px solid var(--border-strong);border-radius:8px;padding:5px 10px;cursor:pointer}
.controls .count{margin-left:auto;color:var(--faint);font-size:var(--t-xs);text-transform:none}
.cards{display:grid;grid-template-columns:repeat(auto-fill,minmax(340px,1fr));gap:var(--s4)}
.card{background:var(--surface);border:1px solid var(--border);border-radius:var(--radius);
  padding:var(--s4);box-shadow:var(--shadow);transition:transform .15s ease,box-shadow .15s ease}
.card:hover{transform:translateY(-2px);box-shadow:0 6px 22px rgba(20,22,28,.08)}
.card .top{display:flex;align-items:center;gap:var(--s2);flex-wrap:wrap;margin-bottom:var(--s2)}
.card .drv{font-weight:700;font-size:var(--t-md)}
.tag{font-size:var(--t-xs);font-weight:600;border-radius:6px;padding:2px 8px;border:1px solid}
.tag.act{color:var(--up);background:var(--up-soft);border-color:#AED4BE}
.tag.cav{color:var(--cav);background:var(--cav-soft);border-color:#E7C98A}
.tag.vi{color:var(--accent-ink);background:var(--accent-soft);border-color:#B9CFDF}
.feat{font-size:var(--t-sm);color:var(--muted);margin:var(--s2) 0 var(--s3)}
.feat code{background:var(--surface-2);border:1px solid var(--border);border-radius:5px;padding:1px 6px;
  font-size:var(--t-xs);color:var(--ink)}
.virow{display:flex;align-items:center;gap:8px;margin:3px 0}
.virow .vif{flex:0 0 44%;font-size:var(--t-xs);color:var(--ink);overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.virow .bar-track{flex:1;margin:0}
.virow .viv{font-family:ui-monospace,Menlo,monospace;font-size:var(--t-xs);color:var(--muted);min-width:62px;text-align:right}
.kind{font-size:var(--t-xs);color:var(--faint);text-transform:uppercase;letter-spacing:.06em;margin-left:auto}
.loc{color:var(--muted);font-size:var(--t-xs);margin-bottom:var(--s2)}
.bar-track{background:var(--surface-2);height:6px;border-radius:3px;overflow:hidden;margin:var(--s2) 0}
.bar{height:6px;border-radius:3px}
.shapv{font-family:ui-monospace,Menlo,monospace;font-size:var(--t-xs);color:var(--muted)}
.action{margin-top:var(--s3);font-size:var(--t-sm);font-weight:600;color:var(--ink);
  padding-left:var(--s3);border-left:3px solid var(--accent-bar)}
.imp{margin-top:var(--s2);font-size:var(--t-xs);color:var(--muted);border-top:1px solid var(--border);padding-top:var(--s2)}

footer{border-top:1px solid var(--border);margin-top:var(--s7);padding:var(--s6);
  text-align:center;color:var(--faint);font-size:var(--t-xs)}

@media (max-width:720px){.stats{grid-template-columns:repeat(2,1fr)}.topbar .meta{display:none}}
@media (prefers-reduced-motion:reduce){*{transition:none!important;scroll-behavior:auto!important}}
@media print{
  nav,.controls{display:none}body{background:#fff}.card,.unit,.stat{box-shadow:none}
  .card:hover{transform:none}figure img{max-height:340px;object-fit:contain}
}
</style></head><body>
<div class="topbar">
  <div class="brand">
    __LOGOS__
    <span class="title"><b>Business Analytics Dashboard</b><span>Social content performance</span></span>
  </div>
  <div class="meta">Evidence-bound · graphical companion to the written PDF · actionable iff significant &amp; sign-stable &amp; diagnostics passed &amp; Test-QWK ≥ __MIN_QWK__</div>
</div>
<div class="accent-rule"></div>
<nav>
  <a href="#validity">Model validity</a>
  <a href="#actions">Recommended actions</a>
</nav>
<main>
  <section>
    <div class="stats">
      <div class="stat"><div class="n">__N_UNITS__</div><div class="l">Model units</div></div>
      <div class="stat"><div class="n">__N_INS__</div><div class="l">Insights</div></div>
      <div class="stat act"><div class="n">__N_ACT__</div><div class="l">Actionable</div></div>
      <div class="stat cav"><div class="n">__N_CAV__</div><div class="l">Caveats</div></div>
    </div>
  </section>
  <section id="validity">
    <h2>Model validity &amp; diagnostics</h2>
    <p class="lead">All diagnostic and interpretation plots for every model unit — confusion matrix, per-industry QWK, Train/CV/Test gap, every per-industry SHAP-CI, the global variable importance (which features the model relies on, permutation + impurity) and the per-industry variable importance. The feature list of each model is shown under its metrics. The written validation is in the PDF report.</p>
    __VALIDITY__
  </section>
  <section id="actions">
    <h2>Recommended actions</h2>
    <p class="lead">Concise, evidence-bound actions for the validated drivers, plus the variable-importance cards — global model composition and the per-industry importance ranking, each with the recommended action tied to its top driver (the detailed managerial implications are in the PDF). Filter below; the "Global" industry filter shows the model-composition cards.</p>
    <div class="controls">
      <label>Unit <select id="fu"><option value="">all</option>__UNIT_OPTS__</select></label>
      <label>Industry <select id="fi"><option value="">all</option>__IND_OPTS__</select></label>
      <label>Track <select id="ft"><option value="">all</option>__TRACK_OPTS__</select></label>
      <label><input type="checkbox" id="fa" checked> actionable only</label>
      <span id="cnt" class="count"></span>
    </div>
    <div class="cards" id="cards"></div>
  </section>
</main>
<footer>
  <p>Every claim traces to the model evidence base or a SHAP-CI plot; the full machine-readable trail is preserved in the analysis findings folder. Ordinal classes are industry-relative — never compare class labels across industries.</p>
</footer>
<script>
const DATA = __PAYLOAD__;
const cards=document.getElementById('cards'), cnt=document.getElementById('cnt');
const maxAbs = Math.max(0.001, ...DATA.filter(d=>d.shap_mean!=null).map(d=>Math.abs(d.shap_mean)));
const UP='#2F7D5B', DOWN='#B5462F', MIX='#5A6072';
function esc(s){return (s||'').replace(/[&<>]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;'}[c]))}
function render(){
  const u=fu.value,i=fi.value,t=ft.value,a=fa.checked;
  const rows=DATA.filter(d=>(!u||d.unit===u)&&(!i||d.industry===i)&&(!t||d.track===t)&&(!a||d.actionable));
  cards.innerHTML=rows.map(d=>{
    const col=d.direction==='up'?UP:(d.direction==='down'?DOWN:MIX);
    const arrow=d.direction==='up'?'▲':(d.direction==='down'?'▼':'◆');
    const isVI=d.type&&d.type!=='driver';
    const tag=d.actionable?'<span class="tag act">ACTIONABLE</span>':'<span class="tag cav">CAVEAT</span>';
    const viTag=isVI?'<span class="tag vi">VARIABLE IMPORTANCE</span>':'';
    const action=d.actionable?`<div class="action">${esc(d.action)}</div>`:'';
    let evid='';
    if(d.shap_mean!=null){
      const w=Math.min(100,Math.round(Math.abs(d.shap_mean)/maxAbs*100));
      evid=`<div class="bar-track"><div class="bar" style="width:${w}%;background:${col}"></div></div>
      <div class="shapv">Response${d.stat?(' ('+(d.stat==='corr'?'corr':'Δφ')+')'):''} ${d.shap_mean.toFixed(4)} · 95% CI [${d.ci_low.toFixed(4)}, ${d.ci_high.toFixed(4)}]</div>`;
    }
    if(isVI&&d.vi_top&&d.vi_top.length){
      const vmax=Math.max(0.0001,...d.vi_top.map(r=>Math.abs(r.v)));
      evid+=`<div class="shapv" style="margin-top:6px">${esc(d.vi_label||'importance')} — top ${d.vi_top.length}</div>`
        +d.vi_top.map(r=>{
          const w=Math.min(100,Math.round(Math.abs(r.v)/vmax*100));
          const c=r.sig?'var(--accent-ink)':'#C9CDD6';
          return `<div class="virow"><span class="vif">${esc(r.f)}</span>
            <div class="bar-track"><div class="bar" style="width:${w}%;background:${c}"></div></div>
            <span class="viv">${r.v>=0?'+':''}${r.v.toFixed(3)}</span></div>`;
        }).join('');
    }
    return `<div class="card">
      <div class="top"><span class="drv" style="color:${col}">${arrow} ${esc(d.driver)}</span>
        ${viTag}${tag}<span class="kind">${esc(d.kind)}</span></div>
      <div class="loc">${esc(d.unit)} · ${esc(d.industry)} · ${esc(d.track)}${d.segment&&d.segment!=='none'?'/'+esc(d.segment):''}</div>
      ${evid}
      ${action}
      <div class="imp">${esc(d.implication)}</div></div>`;
  }).join('');
  cnt.textContent=rows.length+' / '+DATA.length+' insights';
}
['fu','fi','ft','fa'].forEach(id=>document.getElementById(id).addEventListener('input',render));
render();
</script></body></html>"""


if __name__ == "__main__":
    main()
