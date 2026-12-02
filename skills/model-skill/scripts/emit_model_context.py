#!/usr/bin/env python3
"""emit_model_context.py — model-summary: terminal fan-in → MODEL_context.md + self-check.

`model.methodology.md` § model-summary / Expected outputs. Folds every unit's machine
artifacts (selected_features / best_params / eval_data / diag_summary in
`models/<unit>/`) + the inherited role_map (pass-through from PREP_context) into the
EXACT contract BA parses, then runs a SELF-CHECK that mirrors the MODEL gate. If it
fails it refuses to write (fail-and-diagnose). If it passes, the gate passes.

CONTRACT (single source of truth = model.methodology.md "Expected outputs"):
  frontmatter: block: MODEL, status: OK, generated_for: BA, tracks, unit_ids, artifacts
  fixed sections, in order:
    ## 1. Model-unit inventory        (machine: role_map {col: role}  +  units[])
    ## 2. Performance & generalization (per unit Train/CV/Test QWK + per-industry;
                                        "Units at a glance" table BA parses)
    ## 3. Interpretation               (machine: shap_by_industry + variable_importance
                                        per unit)
    ## 4. Methodology checks
    ## 5. Forward-pointers to BA / anomalies
  units[] keys: id, track, platform_segment, model_family,
    target.{numerator_role,denominator_role,formula,n_classes}, selected_features,
    hyperparameters_best, metrics.{cv_qwk,train_qwk,test_qwk},
    artifacts.{model_path,plots_path}, methodology_ok
  shap_by_industry: <unit> → <industry> → [{driver,mean,ci_low,ci_high,pct_positive,
    significant,sign_stable,direction,stat,coverage}]  (mean = RESPONSE: Δφ flag / corr continuous)
  variable_importance: <unit> → {selected_features: [...],
    global: [{feature,perm_qwk_drop_mean,perm_qwk_drop_std,perm_significant,impurity_fhmax}],
    by_industry: {<industry>: [{driver,mean_abs_shap,ci_low,ci_high}]}, params: {...}}

role_map is emitted as the pass-through MAPPING {col: role} (roles carry their R7/R8
suffix) — NEVER a list with an invented `r7_subrole` field.

Usage:
  python emit_model_context.py --prep-context <PREP_context.md> \
    --units-json <model_units.json> --models-root <.../output/models> \
    --plots-root <.../output/plots> [--artifact-prefix pipeline-data/output] \
    --out <.../findings/MODEL_context.md> --decision-log <decision_log_MODEL.jsonl>
"""
import argparse
import json
import sys
from pathlib import Path

try:
    import joblib
    import yaml
except ImportError as e:
    sys.exit(f"ERROR: joblib/pyyaml required. Missing: {e}")

sys.path.insert(0, str(Path(__file__).resolve().parent))
from model_common import load_prep_context, log_decision, utc_now_iso

SECTION_HEADINGS = [
    "## 1. Model-unit inventory",
    "## 2. Performance & generalization",
    "## 3. Interpretation",
    "## 4. Methodology checks",
    "## 5. Forward-pointers to BA / anomalies",
]
REQUIRED_FM_KEYS = ["block", "status", "generated_for", "tracks", "unit_ids", "artifacts"]
UNIT_KEYS = ["id", "track", "platform_segment", "model_family", "target",
             "selected_features", "hyperparameters_best", "metrics", "artifacts", "methodology_ok"]
SHAP_KEYS = ["driver", "mean", "ci_low", "ci_high", "pct_positive", "significant", "sign_stable",
             "direction", "stat", "coverage"]
VI_GLOBAL_KEYS = ["feature", "perm_qwk_drop_mean", "perm_qwk_drop_std", "perm_significant", "impurity_fhmax"]
VI_INDUSTRY_KEYS = ["driver", "mean_abs_shap", "ci_low", "ci_high"]


def _metrics_block(ev):
    """units[].metrics — robust mean±sd (A) as the headline generalization, plus the
    canonical-seed values (the shipped artifact's own split). Older artifacts without a
    robust block fall back to the single split."""
    r = ev.get("robust") or {"test_qwk_mean": ev["test_qwk"], "test_qwk_sd": 0.0,
                             "train_qwk_mean": ev["train_qwk"], "cv_qwk_mean": ev["cv_qwk"],
                             "n_splits": 1}
    return {
        "cv_qwk": round(ev["cv_qwk"], 4), "train_qwk": round(ev["train_qwk"], 4),
        "test_qwk": round(ev["test_qwk"], 4),
        "test_qwk_robust_mean": round(r["test_qwk_mean"], 4),
        "test_qwk_robust_sd": round(r["test_qwk_sd"], 4),
        "train_qwk_robust_mean": round(r["train_qwk_mean"], 4),
        "cv_qwk_robust_mean": round(r["cv_qwk_mean"], 4),
        "robust_n_splits": r["n_splits"],
    }


def load_unit(models_root, u, artifact_prefix):
    """Fold one unit's machine artifacts into a units[] record + its shap block."""
    d = Path(models_root) / u["id"]
    sf = joblib.load(d / "selected_features.joblib")
    bp = joblib.load(d / "best_params.joblib")
    ev = joblib.load(d / "eval_data.joblib")
    diag = json.loads((d / "diag_summary.json").read_text())
    rec = {
        "id": u["id"], "track": u["track"], "platform_segment": u["platform_segment"],
        "model_family": u["family"],
        "target": {"numerator_role": sf["numerator_role"], "denominator_role": sf["denominator_role"],
                   "formula": u["formula"], "n_classes": sf["K"]},
        "selected_features": sf["selected"],
        "hyperparameters_best": bp,
        "metrics": _metrics_block(ev),
        "artifacts": {"model_path": f"{artifact_prefix}/models/{u['id']}/",
                      "plots_path": f"{artifact_prefix}/plots/{u['id']}/"},
        "methodology_ok": bool(diag["methodology_ok"]),
    }
    return rec, ev, diag


def yaml_units_block(role_map, units):
    L = ["```yaml", "role_map:"]
    for c, r in role_map.items():
        L.append(f"  {c}: {r}")
    L.append("units:")
    for u in units:
        t = u["target"]
        L += [f"  - id: {u['id']}", f"    track: {u['track']}",
              f"    platform_segment: {u['platform_segment']}",
              f"    model_family: {u['model_family']}", "    target:",
              f"      numerator_role: {t['numerator_role']}",
              f"      denominator_role: {t['denominator_role']}",
              f"      formula: \"{t['formula']}\"", f"      n_classes: {t['n_classes']}",
              f"    selected_features: [{', '.join(u['selected_features'])}]",
              f"    hyperparameters_best: {json.dumps(u['hyperparameters_best'])}",
              f"    metrics: {{cv_qwk: {u['metrics']['cv_qwk']}, train_qwk: {u['metrics']['train_qwk']}, test_qwk: {u['metrics']['test_qwk']}, "
              f"test_qwk_robust_mean: {u['metrics']['test_qwk_robust_mean']}, test_qwk_robust_sd: {u['metrics']['test_qwk_robust_sd']}, "
              f"train_qwk_robust_mean: {u['metrics']['train_qwk_robust_mean']}, cv_qwk_robust_mean: {u['metrics']['cv_qwk_robust_mean']}, "
              f"robust_n_splits: {u['metrics']['robust_n_splits']}}}",
              f"    artifacts: {{model_path: {u['artifacts']['model_path']}, plots_path: {u['artifacts']['plots_path']}}}",
              f"    methodology_ok: {str(u['methodology_ok']).lower()}"]
    L.append("```")
    return "\n".join(L)


def yaml_shap_block(diags):
    L = ["```yaml", "shap_by_industry:"]
    for uid, diag in diags.items():
        L.append(f"  {uid}:")
        for ind, drivers in diag["shap_by_industry"].items():
            L.append(f"    {ind}:")
            for d in drivers:
                L.append(f"      - {{driver: {d['driver']}, mean: {d['mean']:.6f}, "
                         f"ci_low: {d['ci_low']:.6f}, ci_high: {d['ci_high']:.6f}, "
                         f"pct_positive: {d['pct_positive']:.4f}, significant: {str(d['significant']).lower()}, "
                         f"sign_stable: {str(d['sign_stable']).lower()}, direction: {d['direction']}, "
                         f"stat: {d['stat']}, coverage: {d['coverage']}}}")
    L.append("```")
    return "\n".join(L)


def yaml_vi_block(units, diags):
    """The §3 variable_importance machine block (folded from diag_summary.json per unit)."""
    L = ["```yaml", "variable_importance:"]
    for u in units:
        uid = u["id"]
        vi = diags[uid].get("variable_importance") or {}
        L.append(f"  {uid}:")
        L.append(f"    selected_features: [{', '.join(u['selected_features'])}]")
        L.append("    global:")
        for r in vi.get("global", []):
            L.append(f"      - {{feature: {r['feature']}, perm_qwk_drop_mean: {r['perm_qwk_drop_mean']:.6f}, "
                     f"perm_qwk_drop_std: {r['perm_qwk_drop_std']:.6f}, "
                     f"perm_significant: {str(r['perm_significant']).lower()}, "
                     f"impurity_fhmax: {r['impurity_fhmax']:.6f}}}")
        L.append("    by_industry:")
        for ind, rows in (vi.get("by_industry") or {}).items():
            L.append(f"      {ind}:")
            for r in rows:
                L.append(f"        - {{driver: {r['driver']}, mean_abs_shap: {r['mean_abs_shap']:.6f}, "
                         f"ci_low: {r['ci_low']:.6f}, ci_high: {r['ci_high']:.6f}}}")
        p = vi.get("params") or {}
        L.append(f"    params: {json.dumps(p)}")
    L.append("```")
    return "\n".join(L)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--prep-context", required=True)
    ap.add_argument("--units-json", required=True)
    ap.add_argument("--models-root", required=True)
    ap.add_argument("--plots-root", required=True)
    ap.add_argument("--artifact-prefix", default="pipeline-data/output")
    ap.add_argument("--out", required=True)
    ap.add_argument("--decision-log", required=True)
    args = ap.parse_args()

    role_map, _ = load_prep_context(args.prep_context)
    enum = json.loads(Path(args.units_json).read_text())
    enum_units = enum["units"]
    N = len(enum_units)

    units, evs, diags, missing = [], {}, {}, []
    for u in enum_units:
        d = Path(args.models_root) / u["id"]
        needed = ["selected_features.joblib", "best_params.joblib", "eval_data.joblib", "diag_summary.json"]
        if not d.exists() or any(not (d / f).exists() for f in needed):
            missing.append(u["id"]); continue
        rec, ev, diag = load_unit(args.models_root, u, args.artifact_prefix)
        units.append(rec); evs[u["id"]] = ev; diags[u["id"]] = diag

    # ── self-check mirroring the MODEL gate (structural only) ───────────────────
    problems = []
    if not role_map:
        problems.append("inherited role_map empty (PREP handoff broken)")
    else:
        roles = set(role_map.values())
        if not any(str(r).startswith("R7") for r in roles):
            problems.append("role_map has no R7 role")
        if "R8-industry" not in roles:
            problems.append("role_map missing R8-industry (within-industry target key)")
    if missing:
        problems.append(f"units missing artifacts (models/<unit>/): {missing}")
    if not units:
        problems.append("no validated unit (structural break)")
    if len(units) != N:
        problems.append(f"unit count {len(units)} != enumerated N {N}")
    for u in units:
        if not u["methodology_ok"]:
            problems.append(f"{u['id']}: methodology_ok=false (creator leak / sibling KPI / bounds)")
        if not (Path(args.plots_root) / u["id"]).exists():
            problems.append(f"{u['id']}: plots dir missing: {Path(args.plots_root) / u['id']}")
        for k in UNIT_KEYS:
            if k not in u:
                problems.append(f"{u['id']}: units[] missing key '{k}'")
        for mk in ("cv_qwk", "train_qwk", "test_qwk", "test_qwk_robust_mean", "test_qwk_robust_sd"):
            if mk not in (u.get("metrics") or {}):
                problems.append(f"{u['id']}: metrics missing '{mk}' (A — robust eval)")
        sb = diags[u["id"]].get("shap_by_industry")
        if not sb:
            problems.append(f"{u['id']}: shap_by_industry empty")
        else:
            for ind, drivers in sb.items():
                if drivers and not all(k in drivers[0] for k in SHAP_KEYS):
                    problems.append(f"{u['id']}/{ind}: shap driver missing required keys")
                break
        vi = diags[u["id"]].get("variable_importance") or {}
        if not vi.get("global"):
            problems.append(f"{u['id']}: variable_importance.global empty/missing (diagnosis must produce it)")
        elif not all(k in vi["global"][0] for k in VI_GLOBAL_KEYS):
            problems.append(f"{u['id']}: variable_importance.global rows missing required keys")
        if not vi.get("by_industry"):
            problems.append(f"{u['id']}: variable_importance.by_industry empty/missing")
        else:
            for ind, rows in vi["by_industry"].items():
                if rows and not all(k in rows[0] for k in VI_INDUSTRY_KEYS):
                    problems.append(f"{u['id']}/{ind}: variable_importance rows missing required keys")
                break
        if not (Path(args.plots_root) / u["id"] / "05_variable_importance_global.png").exists():
            problems.append(f"{u['id']}: plot 05_variable_importance_global.png missing")

    if problems:
        log_decision(args.decision_log, "emit_refused", {"problems": problems}, worker="model-summary")
        print("SELF-CHECK FAILED — MODEL_context.md NOT written:", file=sys.stderr)
        for p in problems:
            print(f"  - {p}", file=sys.stderr)
        sys.exit(2)

    tracks = sorted({u["track"] for u in units})
    fm = {"block": "MODEL", "status": "OK", "generated_for": "BA", "tracks": tracks,
          "unit_ids": [u["id"] for u in units],
          "artifacts": [f"{args.artifact_prefix}/models/", f"{args.artifact_prefix}/plots/"],
          "generated": utc_now_iso()}

    L = ["---", yaml.safe_dump(fm, sort_keys=False, allow_unicode=True).strip(), "---", "",
         "# MODEL Context — Fan-in Handoff to Business Analysis", "",
         "Generated by `model-summary` (terminal fan-in). The machine-readable `role_map` + "
         "`units[]` (§1) and `shap_by_industry` (§3) are the structured sources [[business]] gates on.", "",
         SECTION_HEADINGS[0], "",
         "The role map is inherited as-is from `PREP_context.md` (pass-through, not re-inferred).", "",
         yaml_units_block(role_map, units), "", "### Units at a glance", "",
         "Test QWK is the split-robust mean ± sd over repeated leak-free holdout splits (the honest, "
         "reproducible generalization measure).", "",
         "| Unit | Track | Segment | Target | K | Train rows | Test rows | Test QWK (robust) | methodology_ok |",
         "|------|-------|---------|--------|---|-----------|----------|----------|----------------|"]
    for u in units:
        ev = evs[u["id"]]
        n_tr = len(ev["y_train_labels"]); n_te = len(ev["y_test_labels"])
        seg = u["platform_segment"] if u["platform_segment"] != "none" else "—"
        L.append(f"| {u['id']} | {u['track']} | {seg} | {u['target']['formula']} | "
                 f"{u['target']['n_classes']} | {n_tr} | {n_te} | "
                 f"{u['metrics']['test_qwk_robust_mean']:.4f} ± {u['metrics']['test_qwk_robust_sd']:.4f} | "
                 f"{str(u['methodology_ok']).lower()} |")
    L.append("")

    # ── §2 per unit ─────────────────────────────────────────────────────────────
    L += [SECTION_HEADINGS[1], ""]
    for u in units:
        ev = evs[u["id"]]; diag = diags[u["id"]]
        L.append(f"### {u['id']} — {u['track']}"
                 + (f"/{u['platform_segment']}" if u['platform_segment'] != "none" else "")
                 + f", {u['target']['formula']}, K={u['target']['n_classes']}")
        rb = diag.get("robust") or {"test_qwk_mean": ev["test_qwk"], "test_qwk_sd": 0.0,
                                    "train_qwk_mean": ev["train_qwk"], "cv_qwk_mean": ev["cv_qwk"],
                                    "n_splits": 1, "test_qwk_min": ev["test_qwk"], "test_qwk_max": ev["test_qwk"]}
        L += ["", f"Generalization is the split-robust mean ± sd over {rb['n_splits']} repeated leak-free "
              "holdout splits (honest, reproducible); the canonical-seed split is the shipped artifact's own.", "",
              "| Metric (robust mean ± sd) | Train | CV | Test |", "|--------|-------|----|----|",
              f"| QWK | {rb['train_qwk_mean']:.4f} ± {rb['train_qwk_sd']:.4f} | "
              f"{rb['cv_qwk_mean']:.4f} ± {rb['cv_qwk_sd']:.4f} | "
              f"**{rb['test_qwk_mean']:.4f} ± {rb['test_qwk_sd']:.4f}** (range [{rb['test_qwk_min']:.4f}, {rb['test_qwk_max']:.4f}]) |",
              "", "| Metric (canonical seed) | Train | CV | Test |", "|--------|-------|----|----|",
              f"| QWK | {ev['train_qwk']:.4f} | {ev['cv_qwk']:.4f} | {ev['test_qwk']:.4f} |",
              f"| Accuracy | {ev['train_acc']:.4f} | — | {ev['test_acc']:.4f} |", ""]
        cv_gap = diag.get("robust_train_cv_gap", diag["train_cv_gap"]); tt_gap = diag["train_test_gap"]
        if diag["severe_overfit"]:
            L.append(f"**Overfitting gap (robust Train − CV QWK): {cv_gap:.4f} ≥ {diag['overfit_threshold']} — SEVERE.** "
                     f"Robust Test QWK={rb['test_qwk_mean']:.4f} ± {rb['test_qwk_sd']:.4f} is the honest measure; "
                     f"present predictions as ordinal signals.")
        else:
            L.append(f"Overfitting gap (robust Train − CV QWK): {cv_gap:.4f} — within range. "
                     f"Robust Test QWK={rb['test_qwk_mean']:.4f} ± {rb['test_qwk_sd']:.4f}.")
        L += ["", "| Industry | N (test) | Test QWK | Test Acc | Notes |",
              "|----------|----------|----------|----------|-------|"]
        for ind, m in diag["per_industry"].items():
            if "test_qwk" in m:
                note = "sparse" if ind in diag["sparse_industries"] else ""
                L.append(f"| {ind} | {m['n']} | {m['test_qwk']:.4f} | {m['test_acc']:.4f} | {note} |")
            else:
                L.append(f"| {ind} | {m['n']} | NaN | — | sparse |")
        L.append("")

    # ── §3 interpretation ───────────────────────────────────────────────────────
    L += [SECTION_HEADINGS[2], "",
          "Response bootstrap per industry (TRAIN-creator resamples; the K−1 classifiers REFIT per "
          "resample; TreeSHAP on train+test rows; per (industry, driver) the RESPONSE — the within-"
          "sector lever effect: Δφ(x=1)−φ(x=0) for flags, corr(x, φ) for continuous; `stat` names the "
          "form, `coverage` the valid runs; the R8-industry axis carries no response — context, not a "
          "lever; significant = 95% CI excludes 0; sign-stable = pct_positive ≥ threshold). The "
          "`shap_by_industry` block below is the authoritative source for [[business]] gating.", "",
          yaml_shap_block(diags), "",
          "### Variable importance (model composition)", "",
          "Per unit: the features entering the model, their GLOBAL importance (permutation on the "
          "test set — QWK drop when shuffled, mean ± sd, practically significant when mean − 2·sd > 0 — "
          "next to the impurity F&H-max ranking) and the PER-INDUSTRY importance (mean |SHAP| with "
          "bootstrap 95% CI from the same refit resamples as `shap_by_industry`). The "
          "`variable_importance` block below is the authoritative source for the [[business]] "
          "model-composition section and the VI-driven recommendations.", "",
          yaml_vi_block(units, diags), ""]

    # ── §4 methodology checks ───────────────────────────────────────────────────
    L += [SECTION_HEADINGS[3], "",
          "| Unit | Creator overlap | Sibling-KPI exclusion | Bounds train-only | methodology_ok |",
          "|------|-----------------|----------------------|-------------------|----------------|"]
    for u in units:
        diag = diags[u["id"]]
        L.append(f"| {u['id']} | {diag['creator_overlap']} | "
                 f"{'PASS' if diag['sibling_ok'] else 'FAIL ('+','.join(diag['leak_cols'])+')'} | "
                 f"{'PASS' if diag['bounds_train_only_ok'] else 'FAIL'} | {str(u['methodology_ok']).lower()} |")
    L.append("")

    # ── §5 forward-pointers / anomalies ─────────────────────────────────────────
    L += [SECTION_HEADINGS[4], "",
          "Caveats for [[business]] (every actionable claim must be gated on a validated unit + "
          "significant & sign-stable driver):", ""]
    n = 0
    for u in units:
        diag = diags[u["id"]]
        if diag["severe_overfit"]:
            n += 1
            L.append(f"{n}. **{u['id']}: SEVERE overfitting** (Train−CV QWK gap {diag['train_cv_gap']:.2f}). "
                     f"Present predictions as ordinal class signals, not precise probabilities.")
        if diag["sparse_industries"]:
            n += 1
            sp = ", ".join(f"{i} (n={v})" for i, v in diag["sparse_industries"].items())
            L.append(f"{n}. **{u['id']}: sparse industries** — {sp}: per-industry QWK/SHAP unreliable, treat as directional.")
    n += 1
    L.append(f"{n}. **Ordinal classes are industry-relative** — a 'top class' in one industry is not comparable across industries.")
    L.append("")

    Path(args.out).parent.mkdir(parents=True, exist_ok=True)
    Path(args.out).write_text("\n".join(L))
    log_decision(args.decision_log, "emit_ok",
                 {"out": args.out, "n_units": len(units), "unit_ids": [u["id"] for u in units]},
                 worker="model-summary")
    print(f"MODEL_context.md written ({len(units)} units, self-check passed) -> {args.out}")


if __name__ == "__main__":
    main()
