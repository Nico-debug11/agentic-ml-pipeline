#!/usr/bin/env python3
"""emit_ba_insights.py — ba-insights (stage B): deterministic BA_insights.md emitter
with a gate-mirroring self-check that REFUSES TO WRITE on failure.

Folds ba_insights.json into the EXACT BA contract:
  - frontmatter (block/stage/generated_for/source);
  - a fenced ```yaml `insights:` block (the schema business.methodology mandates,
    each record carrying `evidence`), plus `recommended_action` (terse, for the
    HTML) and `action_kind`;
  - a fenced ```yaml `model_validation:` block (per-unit diagnostics + ALL plot
    paths) so ba-design can start from the diagnostics while reading ONLY this file;
  - a fenced ```yaml `meta:` block;
  - prose: Executive summary + per-unit usability table + Model validation +
    per-track insight sections (STO / TT-R Reels / TT-R TikTok) + cross-cutting caveats.

Self-check MIRRORS the BA gate (business.methodology "Validation gate"):
  1. frontmatter has the required keys;
  2. every insight parses with the required schema keys + `evidence`;
  3. every `evidence.unit` exists in the covered units; a SHAP-driver insight's
     `plot` path exists (file or unit plots dir);
  4. NO `actionable: true` on a unit whose `methodology_ok == false`;
  5. model_validation present for every covered unit.
On any failure it refuses to write (fail-and-diagnose) — the bug-killer.
"""
import argparse
import json
import os
import sys

import yaml

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import ba_common as C

REQUIRED_FM = ("block", "stage", "generated_for", "source")
# `shap` is required on driver insights only; variable-importance insights carry `vi`
# (vi_global: selected_features + global rows; vi_industry: ranking rows) instead.
INSIGHT_KEYS = ("id", "unit", "track", "platform_segment", "industry", "target", "driver",
                "direction", "actionable", "implication", "evidence", "confidence")
SHAP_KEYS = ("mean", "ci_low", "ci_high", "pct_positive", "significant", "sign_stable")
VI_GLOBAL_ROW_KEYS = ("feature", "perm_qwk_drop_mean", "perm_qwk_drop_std",
                      "perm_significant", "impurity_fhmax")
VI_RANK_ROW_KEYS = ("driver", "mean_abs_shap", "ci_low", "ci_high")
EVIDENCE_KEYS = ("model_context_section", "unit", "industry", "feature", "plot")


def self_check(fm, insights, model_validation, meta, data_root):
    problems = []
    for k in REQUIRED_FM:
        if k not in fm:
            problems.append(f"frontmatter missing required key '{k}'")

    units_covered = set(meta.get("units_covered", []))
    mv_units = {m["id"] for m in model_validation}
    methodology_ok = {m["id"]: bool(m.get("methodology_ok")) for m in model_validation}
    for uid in units_covered:
        if uid not in mv_units:
            problems.append(f"model_validation missing for covered unit '{uid}'")

    # variable-importance coverage (mirrors the gate): a unit carrying VI data must
    # surface one vi_global insight + per-industry vi_industry insights
    for m in model_validation:
        if (m.get("variable_importance") or {}).get("global"):
            uid = m["id"]
            if not any(i.get("insight_type") == "vi_global" and i.get("unit") == uid for i in insights):
                problems.append(f"unit {uid}: variable_importance present but no vi_global insight")
            if m.get("per_industry") and not any(i.get("insight_type") == "vi_industry"
                                                 and i.get("unit") == uid for i in insights):
                problems.append(f"unit {uid}: no vi_industry insights despite per-industry diagnostics")

    for i, ins in enumerate(insights):
        itype = ins.get("insight_type", "driver")
        for k in INSIGHT_KEYS:
            if k not in ins:
                problems.append(f"insight #{i} ({ins.get('id','?')}): missing key '{k}'")
        ev = ins.get("evidence") or {}
        for k in EVIDENCE_KEYS:
            if k not in ev:
                problems.append(f"insight {ins.get('id','?')}: evidence missing '{k}'")
        if itype == "driver":
            sh = ins.get("shap") or {}
            for k in SHAP_KEYS:
                if k not in sh:
                    problems.append(f"insight {ins.get('id','?')}: shap missing '{k}'")
        elif itype == "vi_global":
            vi = ins.get("vi") or {}
            if not vi.get("selected_features"):
                problems.append(f"insight {ins.get('id','?')}: vi_global missing vi.selected_features")
            rows = vi.get("global") or []
            if not rows:
                problems.append(f"insight {ins.get('id','?')}: vi_global missing vi.global rows")
            elif not all(k in rows[0] for k in VI_GLOBAL_ROW_KEYS):
                problems.append(f"insight {ins.get('id','?')}: vi.global rows missing required keys")
        elif itype == "vi_industry":
            rows = (ins.get("vi") or {}).get("ranking") or []
            if not rows:
                problems.append(f"insight {ins.get('id','?')}: vi_industry missing vi.ranking rows")
            elif not all(k in rows[0] for k in VI_RANK_ROW_KEYS):
                problems.append(f"insight {ins.get('id','?')}: vi.ranking rows missing required keys")
        else:
            problems.append(f"insight {ins.get('id','?')}: unknown insight_type '{itype}'")
        # evidence.unit must exist in covered units
        if ev.get("unit") not in units_covered:
            problems.append(f"insight {ins.get('id','?')}: evidence.unit '{ev.get('unit')}' not in units[]")
        # SHAP-driver insight -> plot path must exist (file or dir)
        plot = ev.get("plot")
        if plot:
            ap = C.to_abs(plot, data_root)
            if not (os.path.isfile(ap) or os.path.isdir(ap)):
                problems.append(f"insight {ins.get('id','?')}: referenced plot missing: {plot}")
        # NO actionable claim on a methodology_ok==false unit
        if ins.get("actionable") and not methodology_ok.get(ins.get("unit"), False):
            problems.append(f"insight {ins.get('id','?')}: actionable=true on a unit with methodology_ok=false")
        # an actionable insight must not be a caveat
        if ins.get("actionable") and ins.get("confidence") != "validated":
            problems.append(f"insight {ins.get('id','?')}: actionable=true but confidence!='validated'")
    return problems


def _robust_qwk_str(metrics):
    """Display the split-robust Test QWK as 'mean ± sd (R splits)'; fall back to the single value."""
    rm = metrics.get("test_qwk_robust_mean")
    if rm is None:
        return str(metrics.get("test_qwk"))
    sd = metrics.get("test_qwk_robust_sd", 0.0)
    n = metrics.get("robust_n_splits", 1)
    return f"{rm:.3f} ± {sd:.3f} ({n} splits)"


def _yaml_block(key, obj):
    dumped = yaml.safe_dump({key: obj}, sort_keys=False, allow_unicode=True, width=120).strip()
    return "```yaml\n" + dumped + "\n```"


def prose(insights, model_validation, meta):
    L = []
    n_act = meta["n_actionable"]
    n_cav = meta["n_caveat"]
    n_driver = sum(1 for i in insights if i.get("insight_type", "driver") == "driver")
    n_vi = len(insights) - n_driver
    L.append("## Executive summary\n")
    L.append(f"{len(model_validation)} model unit(s) were interpreted under the diagnostic gate "
             f"(acceptable Test-QWK ≥ {meta['min_test_qwk']}). {n_driver} significant & sign-stable SHAP "
             f"drivers plus {n_vi} variable-importance insights (model composition: global + per-industry "
             f"ranking) were surfaced ({n_act} actionable, {n_cav} caveat), stratified by **industry (R8)** "
             f"and sectioned by track. All ordinal classes are **industry-relative**. Every number traces to "
             f"`MODEL_context.md` §2-§4 / a SHAP-CI or variable-importance plot — no invented fact.\n")

    L.append("### Per-unit usability and target meaning\n")
    L.append("| Unit | Track | Segment | Target rate | Test QWK | Overfit | Usable for actionable |")
    L.append("|------|-------|---------|-------------|----------|---------|-----------------------|")
    for m in model_validation:
        tq = _robust_qwk_str(m["metrics"])
        L.append(f"| {m['id']} | {m['track']} | {m['platform_segment']} | {m['rate_short']} "
                 f"({m['target']['formula']}) | {tq} | {m['overfit']['severity']} "
                 f"(gap {m['overfit']['gap']}) | {m['usable_for_actionable']} |")
    L.append("")

    L.append("## Model validation (diagnostics — read by `ba-design` for the PDF)\n")
    for m in model_validation:
        L.append(f"### {m['id']} — {m['track']}"
                 f"{('/' + m['platform_segment']) if m['platform_segment'] not in ('none', None) else ''}, "
                 f"{m['rate_short']} = {m['target']['formula']}, K={m['target']['n_classes']}\n")
        mt = m["metrics"]
        L.append(f"- **Generalization (robust, {mt.get('robust_n_splits', 1)} splits):** "
                 f"Test QWK {_robust_qwk_str(mt)} (the honest, reproducible measure) → robust overfit gap "
                 f"{m['overfit']['gap']} (**{m['overfit']['severity']}**); methodology_ok = {m['methodology_ok']}."
                 + (f" Single-split (canonical seed): {mt['test_qwk']}." if mt.get('test_qwk') is not None else ""))
        mch = m.get("methodology_checks") or {}
        if mch:
            L.append(f"- **Leak-free checks:** creator overlap {mch.get('creator_overlap','?')}; "
                     f"encoder+bounds {mch.get('encoder_bounds_train_only','?')}; "
                     f"sibling exclusion: {mch.get('sibling_exclusion','?')}.")
        if m["per_industry"]:
            rows = ", ".join(f"{d['industry']} (n={d['n_test']}, QWK={d['test_qwk']}"
                             f"{', sparse' if d['sparse'] else ''})" for d in m["per_industry"])
            L.append(f"- **Per-industry generalization:** {rows}.")
        sel = m.get("selected_features") or []
        if sel:
            L.append(f"- **Model composition:** {len(sel)} features enter the model — "
                     + ", ".join(f"`{f}`" for f in sel) + ".")
        plots = m["plots"]
        pl = []
        for key in ("confusion", "per_industry", "qwk_gap", "shap_combined", "vi_global"):
            if plots.get(key):
                pl.append(f"{key}=`{plots[key]}`")
        if plots.get("shap_by_industry"):
            pl.append(f"shap_by_industry={len(plots['shap_by_industry'])} per-industry plot(s)")
        if plots.get("vi_by_industry"):
            pl.append(f"vi_by_industry={len(plots['vi_by_industry'])} per-industry plot(s)")
        if pl:
            L.append(f"- **Diagnostic plots:** " + "; ".join(pl) + ".")
        for c in m["caveats"]:
            L.append(f"- _Caveat:_ {c}")
        L.append("")

    def section(title, predicate):
        sub = [i for i in insights if predicate(i)]
        if not sub:
            return
        L.append(f"## {title}\n")
        # model composition first (the vi_global insight), then the per-industry groups
        for i in [x for x in sub if x.get("insight_type") == "vi_global"]:
            L.append("### Model composition (global variable importance)\n")
            L.append(f"- `{i['driver']}` (top driver, {i['action_kind']}) — {i['implication']}"
                     + (f" _Recommended action: {i['recommended_action']}_" if i.get("recommended_action") else "")
                     + f" _Evidence: §3 variable_importance, {i['unit']}, plot `{i['evidence']['plot']}`._\n")
        sub = [x for x in sub if x.get("insight_type") != "vi_global"]
        for ind in sorted({i["industry"] for i in sub}):
            ins = [i for i in sub if i["industry"] == ind]
            act = [i for i in ins if i["actionable"]]
            cav = [i for i in ins if not i["actionable"]]
            L.append(f"### {ind}\n")
            if act:
                L.append("**Actionable drivers (significant, sign-stable, validated unit):**\n")
                for i in act:
                    L.append(f"- `{i['driver']}` ({i['direction']}, {i['action_kind']}) — {i['implication']} "
                             f"_Recommended action: {i['recommended_action']}_ "
                             f"_Evidence: §3, {i['unit']}, plot `{i['evidence']['plot']}`._")
                L.append("")
            if cav:
                L.append("**Caveats (significant & sign-stable, but gating fails — directional only):**\n")
                for i in cav:
                    L.append(f"- `{i['driver']}` ({i['direction']}) — {i['implication']} "
                             f"_Evidence: §3, {i['unit']}._")
                L.append("")

    # Prose sections derived dynamically from the (track, segment) pairs actually present
    # in the insights — dataset-agnostic: no hard-coded tracks, segment levels or formulas
    # (the machine block stays authoritative; this prose mirrors it).
    mv_by_unit = {m["id"]: m for m in model_validation}
    for track, seg in sorted({(i["track"], i.get("platform_segment") or "none") for i in insights}):
        first = next(i for i in insights
                     if i["track"] == track and (i.get("platform_segment") or "none") == seg)
        mu = mv_by_unit.get(first["unit"], {})
        formula = (mu.get("target") or {}).get("formula") or ""
        rate = mu.get("rate_short") or ""
        head = track + (f" / {seg}" if seg != "none" else "")
        if rate and formula:
            head += f" ({rate} = {formula})"
        section(head, lambda i, _t=track, _s=seg:
                i["track"] == _t and (i.get("platform_segment") or "none") == _s)

    L.append("## Cross-cutting caveats (carry through to deliverables)\n")
    seen = set()
    for m in model_validation:
        for c in m["caveats"]:
            key = c.split("(")[0]
            if key in seen:
                continue
            seen.add(key)
            L.append(f"- **{m['id']}:** {c}")
    L.append("- **Ordinal classes are industry-relative** — never compare class labels across industries.")
    L.append("")
    return "\n".join(L)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--insights", required=True, help="ba_insights.json (from extract_insights.py)")
    ap.add_argument("--out", required=True, help="BA_insights.md output path")
    ap.add_argument("--data-root", required=True)
    ap.add_argument("--decision-log", required=True)
    args = ap.parse_args()

    log = C.DecisionLog(args.decision_log, "ba-insights")
    data = json.load(open(args.insights, encoding="utf-8"))
    insights = data["insights"]
    model_validation = data["model_validation"]
    meta = data["meta"]

    fm = {"block": "BA", "stage": "insights", "generated_for": "ba-design",
          "source": meta.get("source", "pipeline-data/output/findings/MODEL_context.md")}

    problems = self_check(fm, insights, model_validation, meta, args.data_root)
    if problems:
        log.add("emit_refused", problems=problems)
        log.flush()
        print("SELF-CHECK FAILED — BA_insights.md NOT written (fail-and-diagnose):", file=sys.stderr)
        for p in problems:
            print(f"  - {p}", file=sys.stderr)
        sys.exit(2)

    md = []
    md.append("---")
    md.append(yaml.safe_dump(fm, sort_keys=False).strip())
    md.append("---\n")
    md.append("# BA Insights — evidence-bound, diagnostic-gated (handoff to `ba-design`)\n")
    md.append("> Produced by `ba-insights`. EVIDENCE-BOUND: every insight carries an `evidence` field "
              "pointing to an exact source in `MODEL_context.md` / a plot. No claim without evidence. "
              f"Actionable iff significant & sign-stable & unit `methodology_ok` & Test-QWK ≥ "
              f"{meta['min_test_qwk']} (runtime-chosen, logged). `model_validation` carries the upstream "
              "diagnostics + plot paths so `ba-design` starts from them while reading ONLY this file.\n")
    md.append(_yaml_block("meta", meta) + "\n")
    md.append(_yaml_block("insights", insights) + "\n")
    md.append(_yaml_block("model_validation", model_validation) + "\n")
    md.append(prose(insights, model_validation, meta))

    os.makedirs(os.path.dirname(args.out) or ".", exist_ok=True)
    with open(args.out, "w", encoding="utf-8") as f:
        f.write("\n".join(md))

    log.add("emit_ok", out=args.out, n_insights=len(insights), n_actionable=meta["n_actionable"],
            n_caveat=meta["n_caveat"], self_check="passed")
    log.flush()
    print(json.dumps({"out": args.out, "n_insights": len(insights),
                      "n_actionable": meta["n_actionable"], "n_caveat": meta["n_caveat"],
                      "self_check": "passed"}, indent=2))


if __name__ == "__main__":
    main()
