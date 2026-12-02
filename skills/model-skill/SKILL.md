---
name: model-skill
description: Deterministic helper toolkit for the MODEL block of the agentic pipeline (dynamic topology). Use ONLY when a pipeline-* agent is executing the MODEL block. Provides the model-unit enumeration (target_candidate x R4 platform segment x model family) that SKIPS structurally-dead targets per track, the leak-free cross-validation harness (GroupKFold by creator, fit-in-fold only), the model family recipes (e.g. Frank-Hall ordinal RF), within-industry target binning, response-by-industry computation (SHAP-based lever effects), and the MODEL_context.md emitter (with role_map pass-through and shap_by_industry). Do not use outside the pipeline.
allowed-tools: Read, Write, Edit, Bash, Glob
---

# model-skill — MODEL block

Deterministic "how" for MODEL. Single source of truth: `recipe/wiki/01-methodology/model.methodology.md`. This skill points to it and provides reusable, leak-safe code — it never restates the domain rules, and when this file and the methodology disagree, **the methodology wins**.

MODEL has a **dynamic topology**: it doesn't train "a model", it enumerates **model units** (one per `target_candidate` × R4 platform segment × model family) and validates each independently, skipping the ones that are structurally dead on a track. The two things that must never break here are **leakage** (it would silently inflate every metric) and **the target↔feature contract** (a target's own numerator/denominator must not be a feature). Both are enforced by construction below.

## Hard rules (non-negotiable)

- Inherit role_map + target_candidate from `PREP_context.md`; **no re-bind**; resolve by role.
- **Leak-free by construction**: every value-fit (impute/encode/scale/winsor/binning) happens **inside CV, train-fold only**; split by creator (GroupKFold), 0 creator overlap train/test.
- Exclude the target's numerator/denominator/sibling KPIs from features. **Skip dead targets** (100% NA on a track) + log. A weak metric is a **finding, not a gate failure**.
- Tuned hyperparameters/K chosen at runtime + logged to `decision_log_MODEL.jsonl`. Emit `MODEL_context.md` via the deterministic emitter + self-check.
- fail-and-diagnose on structural breaks (no validated unit, missing PREP handoff, declared artifact absent).

## When to use

Only when a pipeline-* agent executes the MODEL block of the pipeline. Do not use outside that context.

## The MODEL block is a per-unit, DYNAMIC DAG — which tool each worker runs

The methodology fixes a **chain-template replicated once per enumerated unit**: `prep-spec[u] → model-agent[u] → diagnosis[u]` (parallel across units) → a single `model-summary` fan-in. The **Model Manager** runs `enumerate_units.py` to get the unit list and materializes the N chains into the plan (`CLAUDE.md §9`); each per-unit worker is a separate spawned process writing its artifact under `pipeline-data/output/`.

| Worker | role_ref | Tool here | Contract artifact (its `outputs`) |
|--------|----------|-----------|-----------------------------------|
| **Model Manager** | — | `scripts/enumerate_units.py` → unit list (dead-target skip) | the PLAN (`model_units.json` feeds it) |
| **prep-spec[u]** | `[[model.methodology#prep-spec]]` | `scripts/prep_spec.py` | `data/model_ready_<unit>.parquet`, `findings/MODEL_prepspec_<unit>.md` |
| **model-agent[u]** | `[[model.methodology#model-agent]]` | `scripts/model_agent.py` (+ `frank_hall.py`) | `models/<unit>/*`, `findings/MODEL_metrics_<unit>.md` |
| **diagnosis[u]** | `[[model.methodology#diagnosis]]` | `scripts/diagnosis.py` | `plots/<unit>/*`, `findings/MODEL_diag_<unit>.md` (+ `models/<unit>/diag_summary.json`) |
| **model-summary** | `[[model.methodology#model-summary]]` | `scripts/emit_model_context.py` | `findings/MODEL_context.md` |

> `model_ready_<unit>.parquet`, `MODEL_prepspec/metrics/diag_<unit>.md` and `models/<unit>/diag_summary.json` are **transient** inter-worker handoffs; the authoritative inventory read by BA is the machine-readable `role_map` + `units[]` (§1) and `shap_by_industry` (§3) inside `MODEL_context.md`, and the fitted artifacts under `models/`/`plots/`. **No re-bind anywhere** — the inherited role_map flows from `PREP_context.md` via the plan binding.

## Design decisions baked in

- **One registry family: `fhrf` (Frank & Hall ordinal Random-Forest), scikit-learn only.** The target is **always ordinal** — the rate is binned **within industry** (K classes), decomposed into K-1 binary RFs, scored by **QWK** (quadratic weighted kappa). No regression mode, no `baseline`, no xgboost/lightgbm — "no hypothetical families are invented" (CLAUDE §7). Adding a family = a new registry entry + recipe; the topology does not change.
- **Leakage is structural, not a checkbox.** The split is `GroupKFold` on the **R2 creator** (resolved by role); diagnosis asserts 0 creator overlap. The OneHotEncoder and the within-industry quantile **bounds are fit train-fold only** (in CV and on the full train for the final fit) — never on validation/test. The target's numerator/denominator + every R7 sibling KPI are dropped from the features by role.
- **The target rate is formed by sub-role.** numerator = an R7 engagement/conversion `target_candidate` ÷ denominator = the R7-awareness KPI (tie-break: highest coverage, then `reach > impressions > views`). Both bound **by sub-role**, never by literal name. The numerator tie-break (when a track has several alive numerators) is a declared, **logged** scope choice (`--numerator-priority`).
- **Interpretability: RESPONSE bootstrap per industry (hard requirement).** `diagnosis.py` resamples TRAIN creators (with replacement, stratified industry × follower-tier), REFITS the K-1 classifiers per resample (best_params, seed = boot index; encoder/bounds/labels fixed from train) and runs TreeSHAP on train+test rows; per (industry, driver) it reports the **response** — the within-sector lever effect (flag → Δφ(x=1)−φ(x=0), min per-group support; continuous → corr(x, φ)) — with mean, 95% percentile CI, %positive, **significant** (CI excludes 0), **sign-stable** (≥ threshold), **direction**, `stat` (delta|corr), `coverage`. The R8-industry axis carries no response (context, not a lever); the sector's mean signed SHAP (positioning) is deliberately not computed. This signed block is what BA gates on — there is **no** magnitude-only fallback (`shap` is a prerequisite).
- **A weak metric is a finding.** The emitter records poor QWK / severe overfit / sparse industries as findings + caveats; it does **not** fail on them. Only structural breaks fail-and-diagnose.

## The job, in order

### 1. Enumerate the model units (Model Manager helper)

```bash
python scripts/enumerate_units.py --prep-context <PREP_context.md> --data-root <pipeline-data> \
  --families fhrf --numerator-priority likes,total_clicks,comments \
  [--unit-id-map '{"reel":"reels","tiktok":"tiktok"}'] \
  --out <model_units.json> --decision-log <.../findings/decision_log_MODEL.jsonl>
```

Lifts `role_map` + per-track `target_candidate`/NA contract from `PREP_context.md` (no re-bind). A unit = `(chosen numerator ÷ awareness denominator) × R4 segment × family`. A track whose R4 has >1 level is segmented (one unit per level); a numerator that is **structurally dead** on a track (100% NA / 100% sentinel) is **skipped + logged**. No surviving unit → fail-and-diagnose.

### 2. prep-spec[u] — model-ready frame (no fit)

```bash
python scripts/prep_spec.py --unit-json <one-unit.json> --prep-context <PREP_context.md> \
  --out-parquet <.../data/model_ready_<unit>.parquet> \
  --out-spec <.../findings/MODEL_prepspec_<unit>.md> --decision-log <...>
```

Segments by R4 (if a segment), DROP_COLS **by role** (R1/R2/R5/R6/all-R7/R4; `industry` forced kept), computes the target rate + drops invalid-target & complete-case rows, records the encoding spec. Writes `model_ready_<unit>.parquet` (features + `__creator__` + `__target_rate__`). Fits nothing.

### 3. model-agent[u] — fit the `fhrf` model

```bash
python scripts/model_agent.py --unit-json <one-unit.json> --model-ready <.../model_ready_<unit>.parquet> \
  --prep-context <PREP_context.md> --out-models <.../models/<unit>> \
  --out-metrics <.../findings/MODEL_metrics_<unit>.md> --decision-log <...> \
  [--k N] [--top-n N] [--test-frac 0.20] [--cv 5] [--grid '<json>']
```

Within-industry K binning (bounds train-only), leak-free grouped+stratified test split, F&H-max selection (top-N + force `industry`), GroupKFold tuning by CV-QWK (encoder+bounds fit-in-fold), final fit. Saves the K-1 classifiers, encoder, bounds, selected features, best params, `eval_data` (incl. per-row train creators/industry/tier) + `X_train_sel.parquet`/`X_test_sel.parquet` (so diagnosis can refit per resample and evaluate the response on train+test) + `MODEL_metrics_<unit>.md`. K/top-N/grid are tuned + logged. **`--top-n` defaults to adaptive** `auto_top_n(n_rows) = round(n/90)` clamped to `[6, 22]` (fewer features on small segments → overfit control); pass an explicit int only to override.

### 4. diagnosis[u] — robustness + methodology check + SHAP (validate carefully)

```bash
python scripts/diagnosis.py --unit-json <one-unit.json> --models <.../models/<unit>> \
  --prep-context <PREP_context.md> --out-plots <.../plots/<unit>> \
  --out-diag <.../findings/MODEL_diag_<unit>.md> --decision-log <...> \
  [--n-boot 50] [--sign-stability 0.70] [--overfit-threshold 0.5] \
  [--min-support 5] [--min-cov 30]
```

Methodology checks (creator overlap == 0, bounds train-only, R7-sibling exclusion **by role** — a leak is a STRUCTURAL exit), Train/CV/Test QWK gap + per-industry breakdown, and the **response bootstrap per industry** (refit-per-resample, train+test) → the machine-readable `shap_by_industry` block + plots + `MODEL_diag_<unit>.md` + `diag_summary.json`.

### 5. model-summary — emit MODEL_context.md (+ self-check)

```bash
python scripts/emit_model_context.py --prep-context <PREP_context.md> --units-json <model_units.json> \
  --models-root <.../models> --plots-root <.../plots> \
  --out <.../findings/MODEL_context.md> --decision-log <...>
```

Folds every unit's machine artifacts + the pass-through `role_map` into the **exact contract**: frontmatter (`block/status/generated_for: BA/tracks/unit_ids/artifacts`) + the **five fixed sections** (`## 1. Model-unit inventory` → `## 2. Performance & generalization` → `## 3. Interpretation` → `## 4. Methodology checks` → `## 5. Forward-pointers to BA / anomalies`), the machine `units[]` block in §1 and `shap_by_industry` in §3. Before writing it runs a **self-check mirroring the MODEL gate**: role_map present (R7 sub-roles + R8-industry); every enumerated unit has its `models/<unit>/` + `plots/<unit>/`; `methodology_ok == true` for each (creator overlap 0, no R7 leak); `units[]` + `shap_by_industry` carry the required keys; unit count == N enumerated. On failure it **refuses to write** (fail-and-diagnose). A weak QWK is written as a finding, never a failure.

> **Contract alignment.** Section headings, frontmatter keys, the `units[]`/`shap_by_industry` key sets are pinned as top-of-file constants in `emit_model_context.py` (`SECTION_HEADINGS`, `REQUIRED_FM_KEYS`, `UNIT_KEYS`, `SHAP_KEYS`). The contract parsing lives once in `model_common.py`. Single point of alignment with `model.methodology.md`.

## fail-and-diagnose vs conditional-skip

- **fail-and-diagnose:** `PREP_context.md` missing/unparseable, no surviving unit, creator overlap detected, an R7 KPI leaked into features, a declared artifact missing, `shap` unavailable, the emitter self-check failing.
- **conditional-skip + log:** a dead target on a track (skip that unit), a degenerate fold/threshold (constant model), a sparse industry (flagged, interpreted with caution). A weak QWK / severe overfit are **findings**, not failures.

## What this skill provides

- `scripts/model_common.py` — inherited-contract parsing (role_map + per-track target/NA from `PREP_context.md`), role resolution, the decision-log helper. Single source of contract parsing.
- `scripts/enumerate_units.py` — model-unit enumeration with per-track dead-target skip + the numerator/denominator sub-role tie-break (logged).
- `scripts/prep_spec.py` — per-unit DROP_COLS-by-role + target-rate + complete-case → `model_ready_<unit>.parquet` (no fit).
- `scripts/frank_hall.py` — the `fhrf` family: Frank-Hall K-1 ordinal RF + within-industry quantile binning + leak-safe OHE helpers.
- `scripts/model_agent.py` — leak-free split + F&H-max selection + GroupKFold CV-QWK tuning (fit-in-fold) + final fit + `MODEL_metrics_<unit>.md`.
- `scripts/diagnosis.py` — methodology checks (by role) + QWK gap + per-industry + response bootstrap per industry (refit-per-resample, train+test) → the signed `shap_by_industry` block + plots.
- `scripts/emit_model_context.py` — `model-summary`: deterministic `MODEL_context.md` emitter with the role_map/units[]/shap_by_industry contract + gate-mirroring self-check (weak metric ≠ failure).

See `references/modeling.md` for the unit/target schemas, the Frank-Hall recipe, and the leak-free invariants.
