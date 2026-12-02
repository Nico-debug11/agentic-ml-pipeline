# BA reference — schemas, the actionable gate, the by-role action-kind, the deliverable split

Supports the BA block. `business.methodology.md` in `wiki/` decides the recipe;
this file is the deterministic *how*. The dominant rule is **NO-INVENTION**: every
claim traces to `MODEL_context.md` or a plot.

## What `ba-insights` reads (the upstream contract)

`MODEL_context.md` — the **machine blocks are authoritative**:

- §1 `role_map` (`{column: role}`, pass-through) + `units[]` (per unit: `id`,
  `track`, `platform_segment`, `model_family`, `target.{numerator_role,
  denominator_role, formula, n_classes}`, `selected_features`, `metrics.{cv_qwk,
  train_qwk, test_qwk}`, `artifacts.{model_path, plots_path}`, `methodology_ok`).
  **`test_qwk` and `methodology_ok` come from here — never from the prose "Units
  at a glance" table** (its regex can silently miss a negative aggregate QWK).
- §3 `shap_by_industry` (`{unit: {industry: [{driver, mean, ci_low, ci_high,
  pct_positive, significant, sign_stable, direction, stat, coverage}]}}`). `mean`
  is the RESPONSE — the within-sector lever effect (`stat: delta` → Δφ(x=1)−φ(x=0)
  for flags; `stat: corr` → corr(x, φ) for continuous). `significant`,
  `sign_stable`, `direction` are **inherited** — BA does not recompute them. The
  R8-industry axis never appears as a driver (context, not a lever).
- §2 per-industry tables (n_test + per-industry QWK) and §4 methodology checks are
  parsed defensively (negative-QWK / NaN safe) for the validation narrative and
  the sparse-industry caveats.

Roles are resolved **by role** (`roles_for(role)`), never by literal name:
**R8-industry** (stratification axis), **R7-engagement/-conversion ÷ R7-awareness**
(the meaning of the target rate), **R4** (Reels/TikTok segment), **R3** (follower
context). No re-bind — the role_map is pass-through from MODEL.

## Insight schema (`insights[]` in BA_insights.md)

```yaml
- id: BA-001
  unit: <unit id>                 # MUST exist in MODEL_context units[]
  track: STO | TT-R
  platform_segment: reel | tiktok | none
  industry: <R8 industry value>
  target: {numerator_role: <R7-engagement|R7-conversion>, denominator_role: R7-awareness}
  driver: <feature>
  shap: {mean, ci_low, ci_high, pct_positive, significant, sign_stable, stat, coverage}   # mean = response (Δφ | corr)
  direction: up | down
  action_kind: lever | timing | targeting | selection   # by-role classification
  actionable: <bool>              # true ONLY if the full gate holds (below)
  implication: <descriptive managerial paragraph — for the PDF>
  recommended_action: <terse imperative — for the HTML; null when not actionable>
  evidence: {model_context_section: "§3", unit, industry, feature, plot}
  confidence: validated | caveat
```

`evidence` is mandatory on every record. The deliverables read **only**
`BA_insights.md` (+ the plots it references).

## model_validation schema (`model_validation[]` in BA_insights.md)

So `ba-design` can START FROM THE DIAGNOSTICS while reading only `BA_insights.md`,
`ba-insights` carries the diagnostics forward, per unit: `metrics`, `overfit.{gap,
severity}`, `test_qwk_acceptable`, `methodology_ok`, `methodology_checks`,
`per_industry[]` (n_test, QWK, sparse), `usable_for_actionable`, the `caveats[]`,
and `plots` (confusion / per_industry / qwk_gap / shap_combined / shap_by_industry
{industry: path}) — every diagnostic plot path resolved by category.

## The actionable gate

`actionable: true` only when **all** hold (otherwise → `confidence: caveat`):

1. the driver is **significant** AND **sign-stable** (from MODEL §3);
2. the unit has **`methodology_ok == true`** (units[] machine block);
3. the unit's **Test-QWK ≥ `--min-test-qwk`** (default 0.20, runtime-chosen, logged);
4. the per-industry bootstrap is **not degenerate** (`ci_low == ci_high == mean`).

A non-significant or non-sign-stable driver is **excluded** (counted, not reported
as a claim). Sparse industry (`n_test < --sparse-n`, default 20) and severe overfit
(`Train−CV gap ≥ --overfit-threshold`, default 0.50 — the cross-validation gap, D1;
coherent with `diagnosis`) stay **actionable** but carry the caveat in the implication;
a degenerate bootstrap is forced to **caveat**.

## By-role action-kind (so verbs make managerial sense)

| action_kind | roles | verb framing |
|---|---|---|
| `lever` | R9, R8-brand, text, flag, rolling | increase/optimize · reduce/limit |
| `timing` | temporal | favour higher/lower (schedule around) |
| `targeting` | R8-industry, R8, R2, R4 | prioritize / set expectations (not a content knob) |
| `selection` | R3 | prefer creators with higher/lower |

This keeps a structural/temporal driver (e.g. `industry`, `month`, `followers`)
from being given a nonsensical "increase/optimize" instruction, while staying
strictly evidence-bound.

## Deliverables (ba-design — from BA_insights.md ONLY)

- **`report.pdf` — the WRITTEN report.** Part I: per unit, a prose narrative that
  starts from the diagnostics (confusion matrix, per-industry QWK, Train/CV/Test
  overfit gap, leak-free checks — plots embedded) and ends with a validation
  verdict. Part II: descriptive, exhaustive **managerial implications** per track /
  unit / industry, carrying caveats. Rendered via **pandoc + xelatex/pdflatex**;
  if neither is present, a self-contained **matplotlib PdfPages** fallback writes
  the same content. The terse recommended actions are NOT here — they are in the HTML.
- **`dashboard.html` — the GRAPHICAL companion.** A self-contained page embedding
  **all** model-validity plots of every unit (confusion / per-industry / qwk-gap /
  every per-industry SHAP-CI) with the headline metrics, plus the concise
  **recommended actions** as cards filterable by unit / industry / track /
  actionable-only, each with its SHAP magnitude bar.

Both are pure functions of `BA_insights.md`: they cannot introduce a claim that
isn't already there — the structural guarantee behind NO-INVENTION.

## The BA gate (what `emit_ba_insights.py`'s self-check mirrors)

`BA_insights.md` conformant (frontmatter + `insights[]` parses + every insight has
`evidence` whose `unit` exists in `units[]`, SHAP-driver insights have an existing
`plot`); **no `actionable: true` on a `methodology_ok == false` unit**; both
deliverables exist (`report.pdf` AND `dashboard.html`). A weak QWK / caveat-only
unit does NOT fail the gate.
