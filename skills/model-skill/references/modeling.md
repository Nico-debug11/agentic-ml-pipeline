# MODEL reference — units, leakage, Frank-Hall, SHAP-by-industry

Supports the MODEL block. `model.methodology.md` in `wiki/` decides the recipe;
this file is the deterministic *how*. When they disagree, the methodology wins.

## The two things that must not break

1. **Leakage.** The held-out test split is `GroupKFold`-style on the **R2 creator**
   (resolved by role); diagnosis asserts 0 creator overlap. Tuning uses 5-fold
   `GroupKFold` on the train. The OneHotEncoder and the within-industry quantile
   **bounds are fit on the train fold only** (and on the full train for the final
   fit) — never on validation/test.
2. **Target↔feature contract.** A target's own numerator / denominator / sibling
   R7 KPIs must never be features. `prep_spec.py` drops every R7 column **by role**;
   `diagnosis.py` re-asserts (a leak is a structural exit).

## Unit enumeration (`enumerate_units.py`)

A unit = `(chosen numerator ÷ awareness denominator) × R4 segment × family`.

- **Numerator**: an R7 `target_candidate` (sub-role `R7-engagement` / `R7-conversion`)
  that is **alive** on the track-segment (coverage > 0 after sentinel removal). When
  several are alive, the tie-break is `--numerator-priority` (a logged scope choice;
  default models 1 numerator per segment — `--max-numerators-per-segment` widens it).
- **Denominator**: the R7-awareness KPI with the highest coverage; ties by
  `reach > impressions > views`.
- **R4 segmentation**: a track whose R4 column has >1 level yields one unit per level
  (e.g. TT-R → reel / tiktok); a single-level track → one unit (`platform_segment=none`).
- **Dead target**: 100% NA or 100% sentinel on a track-segment → skipped + logged
  (by design — e.g. STO `likes`/`comments` when the export fills them with a sentinel; TT-R `total_clicks`).
- No surviving unit → structural break → fail-and-diagnose.

`--unit-id-map` gives friendly ids (e.g. `reel → reels`); otherwise ids are
a generic sanitized slug. Ids are internal (paths + `units[].id`), not frozen values.

## Frank-Hall ordinal (`fhrf`, the only registry family)

The target rate is binned **within each industry (R8)** into K ordinal classes by
quantiles (`compute_industry_bounds`, fit train-fold only; sparse industry < K rows →
global-bounds fallback, logged). A K-class ordinal target becomes K-1 binary problems
`P(y > k)`; one `RandomForestClassifier` per threshold; recombine with a
**monotonicity** constraint (cumulative-min over `P(>k)`) and argmax. Honours order,
unlike plain multiclass; the tree base is why no scaling/outlier treatment is needed.

- **K** is tuned + logged (method fixed, count follows sample size; `--k`, default
  4 if n≥1500 else 3).
- **Metric**: QWK (quadratic weighted kappa). A weak QWK is a **finding**, never a
  gate failure — that judgement belongs to BA.
- **Selection**: F&H-max — per OHE column take the **max** importance across the K-1
  classifiers (a feature useful for even one threshold survives), aggregate OHE →
  original, top-N + force `industry`.

## Response-by-industry (`diagnosis.py`) — the BA gating source

`N_boot` resamples of TRAIN creators (with replacement, stratified industry ×
follower-tier); per resample the K-1 classifiers are REFIT (best_params, seed = boot
index; encoder/bounds/labels fixed from train — the CI captures model variability);
TreeSHAP on train+test rows, averaged, OHE → original aggregated (sum) per
observation. Per (industry, driver) the RESPONSE — the within-sector lever effect:
flag x∈{0,1} → `Δ = mean(φ|x=1) − mean(φ|x=0)` (min support per group); continuous →
`corr(x, φ)` (≥10 valid, sd>0). The R8-industry column carries no response (context,
not a lever); the sector's mean signed SHAP (positioning) is deliberately not
computed — it describes where the sector sits, not what a lever does. Record keys:
`mean, ci_low, ci_high (95% percentile), pct_positive, significant (CI excludes 0),
sign_stable (pct_positive ≥ threshold or ≤ 1−threshold), direction, stat (delta|corr),
coverage (valid runs)`; rows under min-cov are excluded and logged. `shap` is a hard
prerequisite — a magnitude-only fallback cannot produce this signed block.

## MODEL_context.md shape (`emit_model_context.py`)

Frontmatter (`block: MODEL`, `status`, `generated_for: BA`, `tracks`, `unit_ids`,
`artifacts`) + five fixed sections:

- **§1 Model-unit inventory** — machine block: `role_map` (pass-through MAPPING
  `{col: role}`, roles carry their R7/R8 suffix) + `units[]` (id, track,
  platform_segment, model_family, target.{numerator_role, denominator_role, formula,
  n_classes}, selected_features, hyperparameters_best, metrics.{cv_qwk, train_qwk,
  test_qwk}, artifacts.{model_path, plots_path}, methodology_ok) + a "Units at a
  glance" table.
- **§2 Performance & generalization** — per unit Train/CV/Test QWK (+ severe-overfit
  note) + per-industry breakdown.
- **§3 Interpretation** — machine block: `shap_by_industry` per unit → industry →
  per-driver RESPONSE records (`stat` names the form, `coverage` the valid runs).
- **§4 Methodology checks** — per unit: creator overlap, sibling-KPI exclusion,
  bounds train-only, methodology_ok.
- **§5 Forward-pointers to BA / anomalies** — severe overfit, sparse industries,
  industry-relative ordinal classes.

The emitter fails only on **structural** problems (no unit, creator overlap / R7 leak
→ methodology_ok false, missing artifact, missing machine keys, unit-count mismatch,
broken handoff). A weak metric is written as a finding.
