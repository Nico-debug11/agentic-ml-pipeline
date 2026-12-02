#!/usr/bin/env python3
"""extract_insights.py — ba-insights (stage A): evidence-bound, diagnostic-gated
extraction from MODEL_context.md.

EVIDENCE-BOUND / NO-INVENTION: every insight number/driver/direction is read from
MODEL_context.md (§1 units[] + role_map, §2 per-industry, §3 shap_by_industry, §4
methodology checks); nothing is fabricated. The authoritative sources are the
MACHINE blocks (units[] for test_qwk/methodology_ok, shap_by_industry for the
signed drivers) — NOT the prose "Units at a glance" regex.

GATE (an insight is `actionable: true` only when ALL hold):
  - the driver is `significant` AND `sign_stable` (inherited from MODEL §3 — not
    recomputed here);
  - the unit has `methodology_ok == true` (units[] machine block);
  - the unit's Test-QWK >= --min-test-qwk (runtime-chosen floor, logged);
  - the per-(industry) bootstrap is NOT degenerate (ci_low == ci_high == mean).
Otherwise the insight is kept with `confidence: caveat` (sparse industry / weak /
unvalidated / degenerate). A non-significant or non-sign-stable driver is excluded
(counted in the gating summary, never reported as a fabricated claim).

Also emits a `model_validation[]` block (per unit: metrics, overfit gap+severity,
per-industry QWK, methodology checks, and ALL diagnostic plot paths) so that the
downstream ba-design can START FROM THE DIAGNOSTICS while reading ONLY
BA_insights.md (methodology boundary honoured).

Output: ba_insights.json (consumed by emit_ba_insights.py).
"""
import argparse
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import ba_common as C


def build():
    ap = argparse.ArgumentParser()
    ap.add_argument("--model-context", required=True, help="path to MODEL_context.md")
    ap.add_argument("--data-root", required=True, help="absolute path to the pipeline-data dir")
    ap.add_argument("--out", required=True, help="ba_insights.json output path")
    ap.add_argument("--decision-log", required=True)
    ap.add_argument("--min-test-qwk", type=float, default=0.20,
                    help="acceptable Test-QWK floor for an actionable claim (logged)")
    ap.add_argument("--sparse-n", type=int, default=20,
                    help="per-industry n_test below which generalization is flagged unreliable")
    ap.add_argument("--overfit-threshold", type=float, default=0.50,
                    help="Train-CV QWK gap (cross-validation) at/above which a unit is flagged SEVERELY overfit")
    args = ap.parse_args()

    log = C.DecisionLog(args.decision_log, "ba-insights")

    raw = open(args.model_context, encoding="utf-8").read()
    if not raw.strip():
        log.add("fail_and_diagnose", reason="MODEL_context.md empty"); log.flush()
        raise SystemExit("MODEL_context.md empty")
    try:
        mc = C.ModelContext(raw)
    except C.ContractError as e:
        log.add("fail_and_diagnose", reason=str(e)); log.flush()
        raise SystemExit(f"MODEL_context.md non-conformant: {e}")

    # role resolution — BY ROLE, never by literal name
    bindings = {r: mc.roles_for(r) for r in
                ("R8-industry", "R7-engagement", "R7-conversion", "R7-awareness", "R4", "R3", "R2")}
    for role, cols in bindings.items():
        log.add("binding_used", role=role, resolved_columns=cols)
    if not bindings["R8-industry"]:
        log.add("fail_and_diagnose", reason="no R8-industry role in inherited role_map"); log.flush()
        raise SystemExit("R8-industry unresolved")

    # fail-and-diagnose: at least one validated unit (methodology_ok from units[])
    validated = [u for u in mc.units if u.get("methodology_ok") is True]
    if not validated:
        log.add("fail_and_diagnose", reason="no unit with methodology_ok==true"); log.flush()
        raise SystemExit("no validated unit")

    # fail-and-diagnose: §3 variable_importance present for every unit (model.methodology
    # The validation gate requires it for fitted units — the model-composition section depends on it)
    vi_missing = [u["id"] for u in mc.units if not (mc.variable_importance.get(u["id"]) or {}).get("global")]
    if vi_missing:
        log.add("fail_and_diagnose",
                reason=f"variable_importance block missing/empty in MODEL_context §3 for: {vi_missing}")
        log.flush()
        raise SystemExit(f"variable_importance missing for {vi_missing}")

    # fail-and-diagnose: declared plot artifacts must exist
    for u in mc.units:
        pdir = C.to_abs(u["artifacts"]["plots_path"], args.data_root)
        if not os.path.isdir(pdir):
            log.add("fail_and_diagnose", reason=f"declared plots_path missing for {u['id']}: {pdir}")
            log.flush()
            raise SystemExit(f"missing plots dir {pdir}")

    log.add("tuned_parameter", name="min_test_qwk", value=args.min_test_qwk,
            rationale="QWK>0 is above-chance ordinal agreement; this floor separates an actionable "
                      "directional claim from a caveat. Runtime-chosen, not frozen methodology.")
    log.add("tuned_parameter", name="sparse_n", value=args.sparse_n,
            rationale="per-industry n_test below this -> per-industry generalization unreliable; "
                      "the response CI (model-level) stays the actionability evidence, a 'sparse' caveat is attached.")
    log.add("tuned_parameter", name="overfit_threshold", value=args.overfit_threshold,
            rationale="Train-CV QWK gap (cross-validation) at/above this -> unit flagged SEVERELY overfit "
                      "(coherent with diagnosis.py; present as ordinal signal).")

    insights = []
    model_validation = []
    iid = 0
    n_actionable = 0

    for u in mc.units:
        uid = u["id"]
        track = u["track"]
        seg_raw = u.get("platform_segment", "none")
        num_role = u["target"]["numerator_role"]
        den_role = u["target"]["denominator_role"]
        n_classes = u["target"].get("n_classes")
        cv_qwk = u["metrics"].get("cv_qwk")
        train_qwk = u["metrics"].get("train_qwk")
        test_qwk_single = u["metrics"].get("test_qwk")   # canonical-seed split (the shipped artifact's own)
        # A — the AUTHORITATIVE generalization metric is the split-robust mean ± sd (de-randomized);
        # the floor + overfit gate read THIS, not the single-split lottery. Fallback for old contracts.
        test_qwk = u["metrics"].get("test_qwk_robust_mean", test_qwk_single)
        test_qwk_sd = u["metrics"].get("test_qwk_robust_sd", 0.0)
        train_qwk_rob = u["metrics"].get("train_qwk_robust_mean", train_qwk)
        cv_qwk_rob = u["metrics"].get("cv_qwk_robust_mean", cv_qwk)
        robust_n = u["metrics"].get("robust_n_splits", 1)
        methodology_ok = u.get("methodology_ok") is True
        # "severe overfit" = ROBUST Train−CV gap (coherent with diagnosis.py — not a single-split artifact).
        gap = (train_qwk_rob - cv_qwk_rob) if (train_qwk_rob is not None and cv_qwk_rob is not None) else None
        severe = bool(gap is not None and gap >= args.overfit_threshold)
        severity = ("SEVERE" if severe else "MODERATE" if (gap is not None and gap >= args.overfit_threshold * 0.6)
                    else "OK")
        test_ok = bool(test_qwk is not None and test_qwk >= args.min_test_qwk)
        # borderline = robust mean clears the floor but its spread (mean − sd) dips below it
        borderline = bool(test_ok and (test_qwk - test_qwk_sd) < args.min_test_qwk)
        usable = bool(methodology_ok and test_ok)

        industries = [d["industry"] if isinstance(d, dict) else d
                      for d in mc.per_industry.get(uid, [])] or list(mc.shap_by_industry.get(uid, {}).keys())
        plot_res = C.resolve_unit_plots(C.to_abs(u["artifacts"]["plots_path"], args.data_root),
                                        list(mc.shap_by_industry.get(uid, {}).keys()), args.data_root)

        rate = C.rate_name(num_role)
        content = C.content_label(track, seg_raw)

        # ---- per-industry generalization detail (§2) ----
        per_ind = {d["industry"]: d for d in mc.per_industry.get(uid, [])}
        per_ind_out = []
        for d in mc.per_industry.get(uid, []):
            per_ind_out.append({**d, "sparse": bool(d["n_test"] is not None and d["n_test"] < args.sparse_n)})

        # ---- unit-level caveats (derived from data, not string-scanned) ----
        unit_caveats = []
        if severe:
            unit_caveats.append(f"SEVERELY overfit (robust Train-CV QWK gap {gap:.3f} >= {args.overfit_threshold}); "
                                f"present predictions as ordinal class signals, not precise probabilities.")
        if borderline:
            unit_caveats.append(f"borderline generalization: robust Test-QWK {test_qwk:.3f} ± {test_qwk_sd:.3f} "
                                f"clears the {args.min_test_qwk} floor on average but its spread dips below it — "
                                f"treat actionable drivers as provisional, confirm on more data.")
        sparse_inds = [d["industry"] for d in per_ind_out if d["sparse"]]
        if sparse_inds:
            unit_caveats.append(f"sparse industries (n_test < {args.sparse_n}): {', '.join(sparse_inds)} — "
                                f"per-industry generalization unreliable.")
        weak_inds = [d["industry"] for d in per_ind_out
                     if d["test_qwk"] is not None and d["test_qwk"] <= 0]
        if weak_inds:
            unit_caveats.append(f"near-zero/negative per-industry QWK in: {', '.join(weak_inds)} — "
                                f"flag for qualitative review.")
        if not test_ok:
            unit_caveats.append(f"unit robust Test-QWK {round(test_qwk,3)} ± {round(test_qwk_sd,3)} below "
                                f"acceptable floor {args.min_test_qwk} — drivers reported as caveats only.")

        model_validation.append({
            "id": uid, "track": track, "platform_segment": seg_raw,
            "target": {"numerator_role": num_role, "denominator_role": den_role,
                       "formula": u["target"].get("formula"), "n_classes": n_classes},
            "rate_name": rate, "rate_short": C.rate_short(num_role),
            "metrics": {"cv_qwk": cv_qwk, "train_qwk": train_qwk, "test_qwk": test_qwk_single,
                        "test_qwk_robust_mean": round(test_qwk, 4) if test_qwk is not None else None,
                        "test_qwk_robust_sd": round(test_qwk_sd, 4),
                        "train_qwk_robust_mean": round(train_qwk_rob, 4) if train_qwk_rob is not None else None,
                        "cv_qwk_robust_mean": round(cv_qwk_rob, 4) if cv_qwk_rob is not None else None,
                        "robust_n_splits": robust_n},
            "overfit": {"gap": round(gap, 4) if gap is not None else None, "severity": severity},
            "test_qwk_acceptable": test_ok, "borderline": borderline,
            "methodology_ok": methodology_ok,
            "methodology_checks": mc.method_checks.get(uid, {}),
            "per_industry": per_ind_out,
            "usable_for_actionable": usable,
            "plots": plot_res,
            "caveats": unit_caveats,
            "selected_features": u.get("selected_features", []),
            "variable_importance": {"global": (mc.variable_importance.get(uid) or {}).get("global", []),
                                    "params": (mc.variable_importance.get(uid) or {}).get("params", {})},
        })
        log.add("model_validation", unit=uid, test_qwk_robust_mean=test_qwk, test_qwk_robust_sd=test_qwk_sd,
                methodology_ok=methodology_ok, robust_overfit_gap=gap, severity=severity,
                usable_for_actionable=usable, borderline=borderline,
                source="units[] machine block (§1, robust mean) + §2 per-industry + §4 checks")
        log.add("target_interpretation", unit=uid, numerator_role=num_role, denominator_role=den_role,
                rate=rate, formula=u["target"].get("formula"),
                commercial_meaning=f"a driver moving the {rate} changes the within-industry ordinal class; "
                                   f"classes are industry-relative.")

        # ---- driver insights (gated) ----
        kept = excluded = 0
        for industry, drivers in mc.shap_by_industry.get(uid, {}).items():
            info = per_ind.get(industry, {})
            n_test = info.get("n_test")
            sparse = bool(n_test is not None and n_test < args.sparse_n)
            shap_plot = C.shap_plot_for(plot_res, industry, uid)
            for drv in drivers:
                feat = drv["driver"]
                sig = bool(drv["significant"])
                stable = bool(drv["sign_stable"])
                if not (sig and stable):
                    excluded += 1
                    continue
                mean, cl, ch = float(drv["mean"]), float(drv["ci_low"]), float(drv["ci_high"])
                pct = float(drv["pct_positive"])
                direction = drv["direction"]
                degenerate = (cl == ch == mean)
                actionable = bool(usable and not degenerate)
                confidence = "validated" if actionable else "caveat"
                kind = C.feature_action_kind(feat, mc.role_map)

                kept += 1
                iid += 1
                if actionable:
                    n_actionable += 1

                stat_lbl = {"delta": "Δφ(x=1)−φ(x=0)", "corr": "corr(x, φ)"}.get(
                    drv.get("stat") or "", "response")
                strength = (f"response {stat_lbl} = {mean:+.4f}, 95% CI [{cl:.4f}, {ch:.4f}], "
                            f"{int(round(pct * 100))}% sign-consistent")
                up_down = "raises" if direction == "up" else "lowers"

                caveat_bits = []
                if not methodology_ok:
                    caveat_bits.append("unit not methodology-validated")
                if not test_ok:
                    caveat_bits.append(f"unit robust Test-QWK {round(test_qwk,3)} below floor {args.min_test_qwk}")
                if degenerate:
                    caveat_bits.append(f"degenerate bootstrap (n_test={n_test}) — directional suggestion only")
                if sparse and not degenerate:
                    caveat_bits.append(f"sparse industry (n_test={n_test}<{args.sparse_n}) — "
                                       f"per-industry generalization unreliable")
                if severe:
                    caveat_bits.append("unit SEVERELY overfit — present as ordinal signal, not precise prediction")

                # descriptive managerial implication (PDF) — verb resolved BY ROLE
                impl = managerial_implication(industry, track, seg_raw, feat, kind, direction,
                                              rate, content, strength, actionable, caveat_bits)
                # terse recommended action (HTML) — only for actionable
                rec = recommended_action(industry, feat, kind, direction, content) if actionable else None

                insights.append({
                    "id": f"BA-{iid:03d}",
                    "insight_type": "driver",
                    "unit": uid, "track": track,
                    # pass-through of the MODEL units[] R4 segment level (dataset-agnostic):
                    # the level passes as-is
                    "platform_segment": (seg_raw or "none"),
                    "industry": industry,
                    "target": {"numerator_role": num_role, "denominator_role": den_role},
                    "driver": feat,
                    "shap": {"mean": mean, "ci_low": cl, "ci_high": ch, "pct_positive": pct,
                             "significant": sig, "sign_stable": stable,
                             "stat": drv.get("stat"), "coverage": drv.get("coverage")},
                    "direction": direction,
                    "action_kind": kind,
                    "actionable": actionable,
                    "implication": impl,
                    "recommended_action": rec,
                    "evidence": {"model_context_section": "§3", "unit": uid, "industry": industry,
                                 "feature": feat, "plot": shap_plot},
                    "confidence": confidence,
                })
                log.add("gating_decision", unit=uid, industry=industry, driver=feat, action_kind=kind,
                        significant=sig, sign_stable=stable, actionable=actionable, confidence=confidence,
                        degenerate_bootstrap=degenerate, sparse_industry=sparse, severe_overfit=severe,
                        reason=("actionable: significant & sign-stable on usable unit"
                                if actionable else "caveat: " + "; ".join(caveat_bits or ["gating failed"])))
        log.add("gating_summary", unit=uid, kept_insights=kept, excluded_non_sig_or_unstable=excluded)

        # ---- variable-importance insights (model composition; importance-led) ----
        vi = mc.variable_importance.get(uid) or {}
        vi_global_rows = vi.get("global", [])
        vi_by_ind = vi.get("by_industry", {}) or {}
        feats = u.get("selected_features", [])

        # cross-industry signed direction per feature (significant & sign-stable only)
        dir_summary = {}
        for industry, drivers in mc.shap_by_industry.get(uid, {}).items():
            for drv in drivers:
                if drv["significant"] and drv["sign_stable"]:
                    d = dir_summary.setdefault(drv["driver"], {"up": [], "down": []})
                    d["up" if drv["direction"] == "up" else "down"].append(industry)

        unit_caveat_bits = []
        if not methodology_ok:
            unit_caveat_bits.append("unit not methodology-validated")
        if not test_ok:
            unit_caveat_bits.append(f"unit robust Test-QWK {round(test_qwk,3)} below floor {args.min_test_qwk}")
        if severe:
            unit_caveat_bits.append("unit SEVERELY overfit — present as ordinal signal")

        KIND_WORD = {"lever": "creative lever", "timing": "scheduling signal",
                     "targeting": "targeting/context axis", "selection": "creator-selection signal"}

        # one GLOBAL model-composition insight per unit
        if vi_global_rows:
            top = vi_global_rows[0]
            top3 = vi_global_rows[:3]
            kind_top = C.feature_action_kind(top["feature"], mc.role_map)
            ds_top = dir_summary.get(top["feature"], {"up": [], "down": []})
            lead = (f"The {content} model uses {len(feats)} features: {', '.join(feats)}. "
                    f"Globally the {rate} relies most on " +
                    "; ".join(f"{r['feature']} (QWK drop {r['perm_qwk_drop_mean']:+.3f} ± "
                              f"{r['perm_qwk_drop_std']:.3f} when shuffled"
                              + ("" if r["perm_significant"] else ", not significant") + ")"
                              for r in top3) + ".")
            dir_bits = []
            for r in top3:
                ds = dir_summary.get(r["feature"], {"up": [], "down": []})
                if ds["up"] or ds["down"]:
                    parts = ([f"up in {', '.join(ds['up'])}"] if ds["up"] else []) + \
                            ([f"down in {', '.join(ds['down'])}"] if ds["down"] else [])
                    dir_bits.append(f"{r['feature']}: " + "; ".join(parts))
            dir_txt = (" Direction by industry (significant & sign-stable only) — " + " | ".join(dir_bits) + "."
                       if dir_bits else
                       " No top driver carries a significant, sign-stable direction at industry level.")
            actionable_g = bool(usable and top.get("perm_significant"))
            if ds_top["up"] and not ds_top["down"]:
                rec_g, dir_g = (f"{C.action_verb(kind_top, 'up')} {top['feature']} in {content} — strongest "
                                f"global driver, direction consistent ({', '.join(ds_top['up'])}).", "up")
            elif ds_top["down"] and not ds_top["up"]:
                rec_g, dir_g = (f"{C.action_verb(kind_top, 'down')} {top['feature']} in {content} — strongest "
                                f"global driver, direction consistent ({', '.join(ds_top['down'])}).", "down")
            elif ds_top["up"] and ds_top["down"]:
                rec_g, dir_g = (f"Tune {top['feature']} per industry in {content} — strongest global driver, "
                                f"direction varies (up: {', '.join(ds_top['up'])}; "
                                f"down: {', '.join(ds_top['down'])}).", "mixed")
            else:
                rec_g, dir_g = (f"Track {top['feature']} when planning {content} — strongest global driver; "
                                f"no industry-level direction passed the significance gate.", "mixed")
            if actionable_g:
                impl_g = (lead + dir_txt + f" Managerial implication (global): treat {top['feature']} as the "
                          f"primary {KIND_WORD[kind_top]} for {content}; the remaining top features "
                          f"({', '.join(r['feature'] for r in top3[1:]) or 'none'}) are secondary checks. "
                          f"Importance significance: permutation QWK drop with mean − 2·sd > 0.")
            else:
                bits = unit_caveat_bits + ([] if top.get("perm_significant")
                                           else ["top driver permutation importance not significant"])
                impl_g = (lead + dir_txt + " [caveat] NOT actionable: " + "; ".join(bits) +
                          ". Treat the ranking as descriptive model composition only.")
            iid += 1
            if actionable_g:
                n_actionable += 1
            insights.append({
                "id": f"BA-{iid:03d}",
                "insight_type": "vi_global",
                "unit": uid, "track": track,
                "platform_segment": (seg_raw or "none"),
                "industry": "Global",
                "target": {"numerator_role": num_role, "denominator_role": den_role},
                "driver": top["feature"],
                "vi": {"selected_features": feats, "global": vi_global_rows,
                       "direction_summary": dir_summary, "params": vi.get("params", {})},
                "direction": dir_g,
                "action_kind": kind_top,
                "actionable": actionable_g,
                "implication": impl_g,
                "recommended_action": rec_g if actionable_g else None,
                "evidence": {"model_context_section": "§3 variable_importance", "unit": uid,
                             "industry": "Global", "feature": top["feature"],
                             "plot": plot_res.get("vi_global") or f"pipeline-data/output/plots/{uid}/"},
                "confidence": "validated" if actionable_g else "caveat",
            })
            log.add("gating_decision", unit=uid, industry="Global", driver=top["feature"],
                    insight_type="vi_global", actionable=actionable_g,
                    confidence="validated" if actionable_g else "caveat",
                    reason=("actionable: perm-significant top driver on usable unit" if actionable_g
                            else "caveat: " + "; ".join(unit_caveat_bits or ["top driver not perm-significant"])))

        # one PER-INDUSTRY importance-ranking insight per (unit, industry)
        for industry, rows in vi_by_ind.items():
            if not rows:
                continue
            info = per_ind.get(industry, {})
            n_test = info.get("n_test")
            sparse = bool(n_test is not None and n_test < args.sparse_n)
            ranked = rows[:5]
            top_r = ranked[0]
            signed = {d["driver"]: d for d in mc.shap_by_industry.get(uid, {}).get(industry, [])}
            s_top = signed.get(top_r["driver"])
            degenerate = bool(s_top and float(s_top["ci_low"]) == float(s_top["ci_high"]) == float(s_top["mean"]))
            top_sig = bool(s_top and s_top["significant"] and s_top["sign_stable"])
            actionable_i = bool(usable and top_sig and not degenerate)
            kind_i = C.feature_action_kind(top_r["driver"], mc.role_map)
            direction_i = (s_top or {}).get("direction")
            rank_txt = "; ".join(f"{n + 1}. {r['driver']} (mean |SHAP| {r['mean_abs_shap']:.4f}, "
                                 f"CI [{r['ci_low']:.4f}, {r['ci_high']:.4f}])"
                                 for n, r in enumerate(ranked))
            lead = f"In {industry}, the model weighs the features in this order — {rank_txt}."
            caveat_bits = list(unit_caveat_bits)
            if sparse:
                caveat_bits.append(f"sparse industry (n_test={n_test}<{args.sparse_n})")
            if degenerate:
                caveat_bits.append(f"degenerate bootstrap (n_test={n_test})")
            if not top_sig:
                caveat_bits.append(f"top driver {top_r['driver']} not significant+sign-stable in {industry}")
            if actionable_i:
                stat_lbl_i = {"delta": "Δφ(x=1)−φ(x=0)", "corr": "corr(x, φ)"}.get(
                    (s_top or {}).get("stat") or "", "response")
                strength = (f"response {stat_lbl_i} = {float(s_top['mean']):+.4f}, "
                            f"95% CI [{float(s_top['ci_low']):.4f}, {float(s_top['ci_high']):.4f}]")
                impl_i = (f"{lead} The top-ranked driver {top_r['driver']} also carries a significant, "
                          f"sign-stable direction here ({strength}): it moves the {rate} "
                          f"{'up' if direction_i == 'up' else 'down'}. Managerial implication: "
                          f"{C.action_verb(kind_i, direction_i).lower()} {top_r['driver']} for {content} "
                          f"in {industry}; the rest of the ranking tells where further optimisation "
                          f"effort pays off.")
                if sparse:
                    impl_i += f" Caveat: sparse industry (n_test={n_test}) — directional."
            else:
                impl_i = (f"{lead} [caveat] " + "; ".join(caveat_bits or ["gating failed"]) +
                          ". Treat the ranking as descriptive (where the model looks), not as a "
                          "direction to act on.")
            rec_i = recommended_action(industry, top_r["driver"], kind_i, direction_i, content) \
                if actionable_i else None
            iid += 1
            if actionable_i:
                n_actionable += 1
            insights.append({
                "id": f"BA-{iid:03d}",
                "insight_type": "vi_industry",
                "unit": uid, "track": track,
                "platform_segment": (seg_raw or "none"),
                "industry": industry,
                "target": {"numerator_role": num_role, "denominator_role": den_role},
                "driver": top_r["driver"],
                "vi": {"ranking": ranked},
                "shap": ({"mean": float(s_top["mean"]), "ci_low": float(s_top["ci_low"]),
                          "ci_high": float(s_top["ci_high"]), "pct_positive": float(s_top["pct_positive"]),
                          "significant": bool(s_top["significant"]), "sign_stable": bool(s_top["sign_stable"]),
                          "stat": s_top.get("stat"), "coverage": s_top.get("coverage")}
                         if s_top else None),
                "direction": direction_i,
                "action_kind": kind_i,
                "actionable": actionable_i,
                "implication": impl_i,
                "recommended_action": rec_i,
                "evidence": {"model_context_section": "§3 variable_importance", "unit": uid,
                             "industry": industry, "feature": top_r["driver"],
                             "plot": C.vi_plot_for(plot_res, industry, uid)},
                "confidence": "validated" if actionable_i else "caveat",
            })
            log.add("gating_decision", unit=uid, industry=industry, driver=top_r["driver"],
                    insight_type="vi_industry", actionable=actionable_i,
                    confidence="validated" if actionable_i else "caveat",
                    sparse_industry=sparse, degenerate_bootstrap=degenerate,
                    reason=("actionable: top-ranked driver significant & sign-stable on usable unit"
                            if actionable_i else "caveat: " + "; ".join(caveat_bits or ["gating failed"])))

    meta = {"metric_name": "test_qwk_robust_mean", "min_test_qwk": args.min_test_qwk, "sparse_n": args.sparse_n,
            "overfit_threshold": args.overfit_threshold,
            "n_insights": len(insights), "n_actionable": n_actionable,
            "n_caveat": len(insights) - n_actionable,
            "units_covered": [u["id"] for u in mc.units],
            "industries": sorted({i["industry"] for i in insights
                                  if i.get("insight_type", "driver") != "vi_global"}),
            "insight_types": sorted({i.get("insight_type", "driver") for i in insights}),
            "source": "pipeline-data/output/findings/MODEL_context.md"}

    payload = {"meta": meta, "insights": insights, "model_validation": model_validation}
    os.makedirs(os.path.dirname(args.out) or ".", exist_ok=True)
    with open(args.out, "w", encoding="utf-8") as f:
        json.dump(payload, f, indent=2, ensure_ascii=False)
    log.add("extract_done", out=args.out, n_insights=len(insights), n_actionable=n_actionable,
            n_caveat=len(insights) - n_actionable)
    log.flush()
    print(json.dumps({"out": args.out, "n_insights": len(insights), "n_actionable": n_actionable,
                      "n_caveat": len(insights) - n_actionable,
                      "units": [u["id"] for u in mc.units]}, indent=2))


def managerial_implication(industry, track, seg_raw, feat, kind, direction, rate, content,
                           strength, actionable, caveat_bits):
    """Descriptive, evidence-bound managerial implication paragraph (PDF). The verb
    is resolved by the driver's action-kind so a structural/temporal/selection
    driver is never told to be 'increased/optimized'."""
    seg_txt = f"/{seg_raw}" if seg_raw not in ("none", None) else ""
    up_down = "raises" if direction == "up" else "lowers"
    lead = (f"In {industry} ({track}{seg_txt}), {feat} {up_down} the {rate} "
            f"(within-industry ordinal class).")
    hi_lo = "higher" if direction == "up" else "lower"
    if kind == "lever":
        act = (f"Managerial implication: for {content} aimed at {industry}, "
               f"{'favour higher' if direction == 'up' else 'avoid high'} {feat} — it is associated with a "
               f"{hi_lo} {rate} class.")
    elif kind == "timing":
        act = (f"Managerial implication: treat {feat} as a timing signal for {content} in {industry} — "
               f"the {rate} class tends to be higher when {feat} is {hi_lo}.")
    elif kind == "targeting":
        act = (f"Managerial implication: {feat} is a structural/context axis (not a content knob) — "
               f"in {industry} it is associated with a {hi_lo} {rate} class; use it to set expectations and "
               f"prioritise where to invest, not as a creative lever.")
    else:  # selection
        act = (f"Managerial implication: use {feat} as a creator-selection signal for {content} in {industry} — "
               f"a {hi_lo} {feat} is associated with a {hi_lo} {rate} class.")
    out = f"{lead} {act} Statistically founded ({strength})."
    if not actionable:
        out = (f"{lead} [caveat] {strength}; NOT actionable: " + "; ".join(caveat_bits or ["gating failed"]) +
               ". Treat as a directional indication for qualitative review only.")
    elif caveat_bits:
        out += " Caveat: " + "; ".join(caveat_bits) + "."
    return out


def recommended_action(industry, feat, kind, direction, content):
    """Terse imperative recommended action (HTML only)."""
    verb = C.action_verb(kind, direction)
    if kind in ("lever", "timing", "selection"):
        return f"{verb} {feat} in {content} for {industry}."
    return f"{verb} {industry} on the {feat} axis for {content}."


if __name__ == "__main__":
    build()
