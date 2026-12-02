---
type: block
title: MODEL block
tags: [pipeline/model]
status: in-progress
updated: 2026-06-13
---

# MODEL block

The **Model Manager** ([[block-manager]]) reads [[model.methodology]] and **returns a plan**
([[CLAUDE]] §9) on the **two tracks** (STO, TT-R); the [[orchestrator]] **spawns** the subagents from the plan.
**MODEL is where fitting happens**: everything that [[fe]] and [[prep]] deferred (resolution of genuine
NAs, encoding, within-industry target, hyperparameters, feature selection) is fitted **here, inside the
cross-validation** (train folds only), leak-free by construction.

## Flow — template chain replicated per *model-unit*
The topology is **not** a fixed graph: it is a **chain replicated N times**, one per **model-unit** =
pair `(data-segment/target, model-family)`. **N** is enumerated by the manager from `PREP_context.md`
(`target_candidate` per track × platform segmentation) × the **model registry** of the
methodology — and it is **logged**. The chains run **in parallel across units**; each chain is serial:

**prep-spec[u]** → **model-agent[u]** → **diagnosis[u]**, then fan-in **model-summary** → `MODEL_context.md`.

- **prep-spec[u]:** family-specific prep — per-role `DROP_COLS`, complete-case drop of the numeric genuine
  NAs, encoding spec (OHE `'missing'`, no scaling for trees). **It fits nothing.**
- **model-agent[u]:** target binned by **within-industry** quantiles, grouped-by-creator split,
  **F&H-max** selection, GroupKFold tuning, final fit (encoder + bound fit-in-fold).
- **diagnosis[u]:** robustness (CV/Train/Test gap, per-industry) + methodology check (creator overlap==0,
  leak-free) + **per-industry response bootstrap** (refit per resample of the train creators, SHAP on
  train+test; per driver the Response **lever effect**: Δφ for flags, corr(x,φ) for continuous ones — the
  positioning, sector mean SHAP, **is not computed**; see [[model.methodology]]).

> [!info] Reels/TikTok = 2 model-units inside TT-R
> The **×2 tracks** ([[split-rule]]) STO/TT-R remains honoured; inside TT-R, MODEL creates **two model-units**
> (Reels, TikTok) from the **single** TT-R parquet via the **R4 levels** — not a third upstream track.

## Current model
A single coherent recipe: **Frank & Hall ordinal on Random Forest** (K−1 binary classifiers
`P(class>k)` + monotonicity → argmax; metric **QWK**), instantiated on STO (target CTR) and the two TT-R
segments (target ER). The block is written to be **extensible to N families** via the registry — see
[[model.methodology]].

## Output
Per unit: fitted model (`output/models/<unit>/`) + diagnosis/plots (`output/plots/<unit>/`); fan-in →
`MODEL_context.md` → gate → [[business]].
