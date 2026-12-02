---
type: methodology
title: model.methodology — MODEL
tags: [pipeline/methodology, pipeline/model]
status: in-progress
updated: 2026-06-13
---

# `model.methodology.md` — block [[model]]

> Operational recipe read by the **Model Manager**. Structure: [[_template-methodology]].
> Written in English; the section headings follow the template.
> **Replicate the methodology, not the values** ([[CLAUDE]] §7) — and the load-bearing principle of this
> block: **MODEL is where the value-fitting happens.** Every parameter [[fe]] and [[prep]] deferred — the
> resolution of **genuine** NaN, categorical **encoding**, the **within-industry quantile target**,
> **hyperparameters**, the **selected feature set** — is fitted **here, inside cross-validation (train-fold
> only)**, leak-free by construction. MODEL **inherits** the role map (R1–R10) from [[prep]] and **does not
> re-bind** ([[adaptive-binding]]).

## Block objective

Fifth block of the pipeline, on **two tracks** ([[split-rule]]: **STO** stories, **TT-R** reels/TikTok).
Consume the two PREP-filtered datasets + `PREP_context.md` (the typed-NA contract: **structural** NaN
sentinel-resolved, **genuine** NaN labelled, `target_candidate` raw) and, for each **model unit**, run a
serial chain **prep-spec → model-agent → diagnosis** that produces **one fitted model + its diagnostics**;
the chains run **in parallel across units**; a terminal fan-in assembles `MODEL_context.md` for
[[business]]. A **model unit** = a `(data-segment / target, model-family)` pair. The block is **not** a
fixed 3–4-node graph: it is a **chain-template replicated N times**, where **N is enumerated by the Model
Manager** from the candidate targets × the platform segmentation × the **model registry** — and logged.
Current scope: the single coherent **Frank & Hall ordinal Random-Forest** recipe distilled from the two
notebooks, instantiated on **STO** (target CTR) and the **two TT-R platform segments** (target ER), written
so the **registry extends** to further model families without changing the topology.

## Expected inputs

Described as **roles + locations**, not as the current dataset's specific names.

1. **PREP handoff** — `pipeline-data/output/findings/PREP_context.md` ([[prep.methodology]] output): the
   **typed-NA contract** (`na_kind` structural/genuine + `na_fill`), the **column inventory per track**, the
   **inherited role map** (R1–R10), and the **`target_candidate`** flags. MODEL reads the role map and the
   NA contract from here; it **does not re-bind**.
2. **PREP datasets** ([[data-folder]], paths per [[CLAUDE]] §10):
   - `pipeline-data/output/data/stories_prep.parquet` — the **STO** track.
   - `pipeline-data/output/data/reels_tiktok_prep.parquet` — the **TT-R** track. This is a **single** parquet;
     the **Reels / TikTok segments are derived *inside* MODEL** via the inherited **R4** content-type
     levels (see *Subagent roles* and the `[!warning]` below) — **not** two upstream tracks.

Roles MODEL **actively uses** (full list in [[data.methodology]] *Binding rules*): **R7** the KPIs in
**two sub-roles** — a `target_candidate` **engagement/conversion** KPI as the rate **numerator** and an
**awareness/exposure** KPI as the **denominator**, **both resolved by sub-role** (the other R7 KPIs are
dropped as leakage); **R8** the industry / sector attribute (within-industry target + per-industry
interpretation — a **required role bound upstream at DATA**, the R8-industry sub-attribute, so its absence
is **caught early**, not at MODEL); **R3** follower count (split + bootstrap stratification); **R2** creator
identity (the grouping key for the leak-free split); **R4** content-type (segments TT-R into Reels / TikTok).
Everything else is a **candidate feature** or **dropped by role** (see *Procedure* / *Binding rules*).

## Subagent roles

The block follows the plugin's two-tier control model — **the [[orchestrator]] spawns; the manager
plans** (see [[block-manager]]). Each worker **kind** has a stable **ASCII** sub-heading below; since
the chains are **replicated per unit**, the N `<kind>-<unit>` workers of a kind **share that sub-heading as
their `role_ref` anchor** ([[CLAUDE]] §9) — e.g. every `prep-spec-<unit>` / `model-agent-<unit>` /
`diagnosis-<unit>` resolves to `[[model.methodology#prep-spec]]` / `[[model.methodology#model-agent]]` /
`[[model.methodology#diagnosis]]` (the `[u]` in the DAG is the replication notation, not part of the
anchor). The *how-to* for each worker is the matching step of *Procedure (what / why / how)*.

**The DAG is structured data — but its multiplicity is data-driven.** Unlike the upstream blocks (a
**fixed node count**), MODEL's topology is a **chain-template replicated once per model unit**: the
**template** (three serial edges + a terminal fan-in) is **fixed**, but the **number of chains N** is
**enumerated by the manager** from `PREP_context.md` (`target_candidate` per track × the platform
segmentation) × the **model registry**. The manager **materializes the N chains into the plan's
`workers[]`** with **unit-suffixed ids** and copies the template edges into each chain's `depends_on`
([[CLAUDE]] §9) — it does **not** re-derive the template — and prunes a unit only via `skip` (logged). **N,
the enumeration, and any `skip` are logged** to the [[decision-log]]. The [[orchestrator]] reads
parallelism and the **fan-in barrier** from those edges.

> **Plugin note (dynamic worker generation).** Unlike the fixed-DAG blocks, the MODEL manager emits
> **N×3 + 1** workers — one `prep-spec-<unit>` / `model-agent-<unit>` / `diagnosis-<unit>` chain per enumerated
> unit, plus the single `model-summary` — **generated dynamically** with unit-suffixed ids, each `role_ref`
> resolving to the shared `### prep-spec` / `### model-agent` / `### diagnosis` recipe anchor (the `[u]` in the
> DAG is replication notation, not part of the id or the anchor). The [[orchestrator]] then spawns this
> worker list **exactly like any fixed list** — **no `[[CLAUDE]]` §9 schema change** (`workers[]` is already a
> list; the multiplicity is data, not a new field).

```text
# Worker DAG — chain-template replicated per model unit u ∈ {1..N}. N enumerated by the Model Manager (logged).
prep-spec[u]:   []                              # parallel across units — DROP_COLS-by-role + complete-case (genuine numeric NaN) + encoding spec (no fit)
model-agent[u]: [prep-spec[u]]                  # serial in the unit's chain — within-industry target + grouped split + F&H-max selection + GroupKFold tuning + final fit
diagnosis[u]:    [model-agent[u]]                # serial in the unit's chain — robustness + methodology check + response bootstrap (SHAP)
model-summary:  [diagnosis[1], …, diagnosis[N]]   # fan-in barrier (terminal) → MODEL_context.md for BA
# ── Gate (orchestrator step, NOT a worker) on model-summary's output → Log → handoff to business
```

> [!warning] Apparent contradiction with the "×2 tracks" — intended clarification
> [[split-rule]] says that from EDA onward the pipeline runs on **two tracks** (STO, TT-R), propagated
> downstream. MODEL **honors** that ×2: it reads the two parquet `stories_prep` / `reels_tiktok_prep`. The nuance:
> inside **TT-R**, MODEL creates **two model units** (Reels, TikTok) **derived from the single TT-R parquet** via the
> inherited **R4 levels** (`reel` → Reels, `tiktok` → TikTok). **It is not a third upstream track**: it is a
> **segmentation internal to MODEL** to instantiate separate model units. The segment signal (R4, and any
> EDA platform helper) is used to **subset** and is then **excluded from the features** (it is in
> `DROP_COLS`, like `flag_channel` in the notebooks — which [[fe]] drops). The source diagram
> (the original design diagram, MODEL slice; not included in this repository) **is not touched**: the "MODEL input agent" node
> remains absorbed by the manager-planner ([[block-manager]]), and this internal segmentation is the
> deviation tracked **here** (source of truth; rule §4 of [[CLAUDE]]).

### Model Manager

Planner subagent. Spawned by the [[orchestrator]]. Reads this `model.methodology.md` and the upstream
`PREP_context.md` (the role map + the `target_candidate` flags + the NA contract); **enumerates the model
units** — for each track, `{chosen target_candidate(s)} × {platform segments via R4} × {applicable
registry families}` (*Procedure* step 1) — and **materializes the N chains** into the plan's `workers[]`
with unit-suffixed ids, copies the template `depends_on`, and sets the `gate_ref`. Then **returns a
structured PLAN — it spawns nothing.** The plan is the canonical object defined once in the **plan
contract** ([[CLAUDE]] §9). **Note on `model`:** `prep-spec` is purely deterministic (light model);
`model-agent` and `diagnosis` involve fitting / statistical judgement (heavier model).
*How-to:* [[model.methodology#Procedure (what / why / how)|Procedure]] step 1.

### Model registry

*(Not a worker — the extensible catalogue the **Model Manager** reads to know **which model families
apply and what each needs**. Lives here in the methodology by design decision, **not** as a separate
concept page.)* A registry **entry** is a fixed schema (recipe, not values):

- `family_id` — short id (e.g. `fhrf`).
- `applies_to` — which tracks / segments the family can model.
- `task` — here **ordinal classification**.
- `prep_spec_requirements` — what `prep-spec` must produce for this family: encoding (OHE `'missing'`),
  scaling (**none** for a tree family), numeric-genuine-NaN policy (**complete-case drop**), structural
  sentinel handling (**kept as-is** for trees; **re-map conditional** for a non-tree family).
- `hyperparameter_grid` — the tuning **axes** (recipe); values are illustrative / re-derived.
- `metric` — here **QWK** (quadratic weighted kappa).
- `selection` — here **F&H-max**.
- `interpretation` — here **response bootstrap per-industry** (SHAP-based lever effects).

**Current registry — one entry: `fhrf` (Frank & Hall ordinal Random-Forest)**, described in full in
*Procedure* step 3, `applies_to: [STO, TT-R/reel, TT-R/tiktok]`. **Adding a family** = adding an entry +
its *Procedure* recipe; the **topology (chain-template) and this contract do not change**. Scope today is
**strictly the family present in the notebooks** — no hypothetical future families are invented
([[CLAUDE]] §7).

### prep-spec

*(Per-unit recipe; the plan instantiates it as `prep-spec-<unit>`, all sharing this anchor as `role_ref`.)*
Per-unit, model-specific preparation — **the value-deferred step PREP forwarded** ([[prep.methodology]]
*Forward-pointers to MODEL*), now executed for **this** unit's family. **Reads** the unit's track parquet
(`stories_prep.parquet` or `reels_tiktok_prep.parquet`); if the unit is a **TT-R segment**, **subset by the
inherited R4 level** (`reel` → Reels, `tiktok` → TikTok); applies **DROP_COLS by role** to fix the
candidate feature set; computes the **raw target rate** (R7 engagement/conversion `target_candidate` ÷ an R7
awareness/exposure KPI, both **by sub-role**) and **drops rows with a
NaN / non-finite target** (the per-target filter — absorbs the `clicks_missing == 0` filter); **drops rows
with a genuine NaN in a numeric candidate feature** (complete-case — *no* median impute); records the
**encoding spec** (OHE `handle_unknown='ignore'`, genuine categorical NaN → `'missing'` level; **no
scaling**; structural sentinel kept as-is). **Fits nothing** (the encoder is fit-in-fold by `model-agent`).
**Writes** `pipeline-data/output/data/model_ready_<unit>.parquet` + the **transient** spec
`pipeline-data/output/findings/MODEL_prepspec_<unit>.md`. Light / deterministic → light model.
*How-to:* [[model.methodology#Procedure (what / why / how)|Procedure]] step 2.

### model-agent

*(Per-unit recipe; instantiated as `model-agent-<unit>`, all sharing this anchor as `role_ref`.)*
The fit / judgement core for this unit's family (current registry family: `fhrf`). **Reads** the unit's
`model_ready_<unit>.parquet` + the `prep-spec` spec + `PREP_context.md` (role map). Defines the **ordinal
within-industry target** (bounds train-fold only), performs the **leak-free grouped split** (by creator,
stratified industry × follower-tier), the **F&H-max feature selection** (top-N + `industry` forced, once on
the train), the **GroupKFold hyperparameter tuning** (scored by CV-QWK, encoder + bounds **fit-in-fold**),
and the **final fit**. **Writes** the fitted artifacts to `pipeline-data/output/models/<unit>/` + the
**transient** `pipeline-data/output/findings/MODEL_metrics_<unit>.md`. **No fitted value is written into the
methodology** — all of it is a findings artifact in `output/`.
*How-to:* [[model.methodology#Procedure (what / why / how)|Procedure]] step 3.

### diagnosis

*(Per-unit recipe; instantiated as `diagnosis-<unit>`, all sharing this anchor as `role_ref`.)*
Robustness + methodology check + interpretation. **Reads** the `model-agent` artifacts. Computes the
**Train / CV / Test QWK gap** + the **per-industry** breakdown (robustness), asserts **creator overlap
train∩test == 0** and the leak-free guarantees (methodology check), and runs the **response bootstrap
per-industry** (refit-per-resample; sign-stability + 95% CI). **Emits the per-(industry, driver) response
stats in machine-readable form** (so `model-summary` folds them into `MODEL_context` §3 `shap_by_industry` — the
structured source [[business]] gates on, **not** prose / images). **Writes** the plots to
`pipeline-data/output/plots/<unit>/` + the **transient** `pipeline-data/output/findings/MODEL_diag_<unit>.md`.
*How-to:* [[model.methodology#Procedure (what / why / how)|Procedure]] step 4.

### model-summary

**Terminal fan-in** (`depends_on: [diagnosis[1] … diagnosis[N]]`). **Reads** every unit's
`MODEL_metrics_<unit>.md` + `MODEL_diag_<unit>.md`, **folds** them, and **assembles + writes** the
`MODEL_context.md` for [[business]]: the inherited **`role_map`** (pass-through from `PREP_context`), the
**`units[]`** inventory (§1), and the **`shap_by_industry`** block (§3, folded from the diagnosis outputs) +
the fixed sections. This is the block's terminal node; its output crosses the gate to [[business]]. It is a
**worker** (not the manager).
*How-to:* [[model.methodology#Procedure (what / why / how)|Procedure]] step 5.

The **model per worker is part of the plan** — light for `prep-spec`, heavier for `model-agent` /
`diagnosis`.

## Block playbook

The choreography is the MODEL-specific instance of the [[block-manager]] contract. Order is carried
by the plan's `depends_on` edges ([[CLAUDE]] §9) — copied from the **Worker DAG** — not by this prose.

1. **Orchestrator → spawns the Model Manager.** ([[orchestrator]])
2. **Manager plans.** Reads `model.methodology` + the upstream `PREP_context.md` (role map +
   `target_candidate` + NA contract); **enumerates the N model units** (`target_candidate` × R4 segments ×
   registry family); **materializes the N chains** into `workers[]` (unit-suffixed ids, template
   `depends_on`); sets `gate_ref`; returns the plan. It does **not** spawn and does **not** execute.
3. **Orchestrator → spawns the N `prep-spec[u]` in parallel** (all `depends_on: []`): each fixes the
   candidate features, computes the target rate, drops the per-target + complete-case rows, and writes
   `model_ready_<unit>.parquet` + its spec.
4. **Per-unit chain.** As soon as `prep-spec[u]` returns, the orchestrator spawns `model-agent[u]`; on its
   completion, `diagnosis[u]`. The **chains run independently / in parallel across units** (a slow unit does
   not block the others).
5. **Barrier (fan-in) → `model-summary`.** The orchestrator **waits for all `diagnosis[u]`** (the condition
   is exactly `model-summary.depends_on`), then spawns `model-summary`: folds the per-unit findings and
   assembles `MODEL_context.md`.
6. **Gate → Log → handoff → [[business]].** The deterministic [[validation-gates|gate]] (an
   orchestrator step, **not** a worker) validates the handoff; choices and tuned parameters are recorded in
   the [[decision-log]]; the handoff to [[business]] is **passive via `output/`** (BA reads the context
   file + the artifacts — MODEL does not "send" anything).

## Procedure (what / why / how)

**Conventions** (apply to all units):
- **MODEL is where fitting happens.** The single rule that places every operation: *PREP / FE deferred
  every data-fit; MODEL performs it **inside CV (train-fold only)**.* Dropping rows / columns is **not**
  fitting → `prep-spec` may do it once, globally on the unit's frame. Fitting the **encoder**, the
  **quantile bounds**, the **model** **is** fitting → `model-agent`, inside the resampling.
- **Inherited NA contract** ([[prep.methodology]]). **Structural** NaN are already **sentinel-resolved**
  (`na_fill`): for a **tree** family they are left **as-is** (the tree isolates the out-of-range sentinel
  cleanly); a future **non-tree** family would **re-map** the sentinel (**conditional**, documented in the
  registry). **Genuine** NaN are **labelled but unresolved** — MODEL resolves them now: **numeric** →
  **complete-case row drop**; **categorical** → **`'missing'` level** (preserves the row).
- **Targets defined here, leak-guarded.** The `target_candidate` KPIs arrive **raw**. MODEL **chooses** the
  unit's target and computes the **rate = a chosen R7 engagement/conversion KPI (the `target_candidate`
  numerator) ÷ an R7 awareness/exposure KPI (the denominator)** — **both bound by sub-role, never by literal
  name** ([[CLAUDE]] §7, [[adaptive-binding]]); `likes/reach`, `total_clicks/reach` are *illustrative only*.
  When **more than one** candidate resolves for a sub-role, a **documented tie-break** chooses one
  (**denominator:** the awareness KPI with the highest non-null coverage, ties by the declared order
  `reach > impressions > views`; **numerator:** per the registry / scope) and the choice is **logged**.
  MODEL **excludes the other R7 KPIs and the target's own numerator + denominator** from the features (they
  *are* the target → leakage). The within-industry **bounds** are leak-sensitive → fitted **train-fold
  only**.
- **Recipe vs values** ([[CLAUDE]] §7). **K** (class count), the **winning hyperparameters**, the
  **selected feature set**, the **quantile bounds**, the **response directions**, the **QWK scores** are
  **findings / re-derived on the new dataset** — **never frozen** here. dataset-specific names below are
  **illustrative only**.

**1. Model Manager — planning, unit enumeration & DAG.**
- *What:* read `PREP_context.md` (role map + `target_candidate` + NA contract); **enumerate the model
  units**; **materialize the N chains**; set `gate_ref`; emit the plan.
- *Why:* the recipe is fixed but the number of targets / segments / families varies across datasets;
  planning off the inherited contract keeps deploy reconfiguration-free ([[adaptive-binding]]). Encoding the
  template as `depends_on` makes parallelism and the fan-in barrier deterministic, not inferred from prose.
- *How:* for each track, list the `target_candidate` KPIs to model (current scope: **STO** → CTR via the
  click KPI; **TT-R** → ER via likes), the **platform segments via the inherited R4 levels** (TT-R →
  `reel` / `tiktok`), and the **applicable registry families** (current: `fhrf`); the cross-product is the
  set of units; create one chain per unit with **unit-suffixed worker ids** (e.g. `prep-spec-sto_fhrf`,
  `model-agent-sto_fhrf`, …), copy the template `depends_on`, and **log N + the enumeration + any `skip`**.
  If `PREP_context.md` is missing / non-conformant, **no R8 industry / sector role** resolves (the
  within-industry target cannot be defined), or **no usable `target_candidate`** exists for a track →
  **fail-and-diagnose**.

**2. prep-spec[u] — model-specific prep (no fit).**
- *What:* produce the **model-ready frame** + the **encoding spec** for this unit's family. **No fitting.**
- *Why:* each family needs a different ready frame; doing it **per-unit** (not globally in PREP) keeps PREP
  model-agnostic and the eventual fit leak-free.
- *How:*
  - **a. Segment (TT-R units only).** Subset the TT-R parquet by the inherited **R4 level** (`reel` →
    Reels, `tiktok` → TikTok). The R4 column (and any platform helper) is used to **subset**, then
    **excluded from the features** (step b). [R4]
  - **b. DROP_COLS by role** — fix the candidate feature set by **dropping**: the **R7 KPIs not used as
    this unit's target** **and the target's own components** (the chosen KPI numerator + the
    **awareness/exposure** denominator → leakage); **identifiers / metadata** (R1 join-key, R2 creator identity, social
    permalink / URL, filename); **the R8-brand identity** (e.g. `brand_name` — a brand fixed-effect is a
    **confound, not a content lever**, and OHE-memorises → overfit); **raw free-text (R6)** and
    **high-cardinality categoricals** (*illustrative:* `transcription`, `post_caption`, `cleaned_caption_*`,
    `rationale`, `hook_description`, the many-level creator category, music type); **any identifier-named
    column** — an `id` token at name start/end, digit-suffixed included: `*_id`, `id_*`, `*_id<digits>`
    (e.g. `story_group_id`, `channel_id`, `asset_id42`; numeric asset/channel ids are identifiers, not
    features — decision 2026-06-11) — **but KEEP the story-group FEATURES** `position_in_group` /
    `n_stories_in_group` / `is_first_in_group` / `is_last_in_group` (ordinal/boolean, not identifiers); and
    **the raw temporal column** (e.g. `post_creation_datetime`), whose calendar features are **already built
    in [[fe]]** (`hour_of_day` … `days_to_holiday`, `is_holiday`, `is_working_hours`). **Keep `industry`
    (R8-industry)** — **forced** into the model in step 3. *(By role / dtype / id-name; dataset-specific names
    illustrative only — never hard-coded. Applied **identically to every unit** — run the canonical
    `prep_spec.py`, never reimplement the drop logic per unit, so reels/tiktok/stories stay coherent.)*
  - **c. Target rate + per-target filter.** Compute the raw target **rate = the unit's R7
    engagement/conversion `target_candidate` (numerator) ÷ the R7 awareness/exposure KPI (denominator)** —
    **both bound by sub-role** (*illustrative:* `likes/reach`, `total_clicks/reach`); if multiple candidates
    resolve for a sub-role, apply the documented tie-break + **log** it. **Drop rows with a NaN / non-finite
    target** (absorbs `clicks_missing == 0`). A ratio is **not** a fit → deterministic; the **ordinal
    binning** of the rate is leak-sensitive → step 3.
  - **d. Complete-case on numeric genuine NaN.** Drop rows carrying a **genuine** NaN (per the PREP
    `na_kind` contract) in **any numeric candidate feature**. **No median impute.** Structural sentinels are
    **not** dropped (they are valid by contract). *(Row-loss note: the drop spans the **full candidate set,
    pre-selection** — a candidate that won't be selected can still cost rows; genuine NaN are normally rare
    post-PREP, but **log the row-loss count** so an aggressive drop is visible, and if a unit's frame would
    **empty** → fail-and-diagnose.)*
  - **e. Encoding spec (recorded, not fitted).** Categoricals → `OneHotEncoder(handle_unknown='ignore')`,
    **genuine categorical NaN → `'missing'` level** (preserves the row — the row-drop in (d) is
    **numeric-only**); **no scaling**; the structural sentinel is **kept as-is** for the tree family
    (**re-map conditional** for a future non-tree family). The encoder is **fit-in-fold by `model-agent`**,
    not here.
  - **Write** `model_ready_<unit>.parquet` + `MODEL_prepspec_<unit>.md` (the dropped columns / rows with
    counts + reasons + the encoding spec). **Log every drop** (DROP_COLS components, complete-case rows,
    target-NaN rows) with **counts, columns and reason**.

**3. model-agent[u] — `fhrf`: target, split, selection, tuning, fit.** *(the current registry family)*
- *What:* read the model-ready frame; define the ordinal target; split leak-free; select features; tune;
  fit the final model.
- *Why:* this is the **value-fitting core**; everything leak-sensitive runs **inside** the resampling.
- *How:*
  - **Ordinal target (within-industry binning).** Per **industry** (R8), bin the target rate into **K**
    ordinal classes by **within-industry quantiles**; the **bounds are computed train-fold only** (and on
    the full train for the final fit) — **never** on validation / test. **K is a tuned, logged choice**
    (the *method* — ordinal within-industry binning — is fixed; **K** follows sample size / class balance;
    *illustrative:* 4 quartiles on a larger track, 3 terciles on smaller ones). An industry too **sparse**
    for stable bins is handled by a **sensible, logged** choice (no hard floor — same spirit as [[fe]]'s
    tuned thresholds). [R8]
  - **Frank & Hall decomposition.** K classes → **K−1 binary problems** `P(class > k)`, each a
    **RandomForestClassifier**; reassemble enforcing **monotonicity** (cumulative-min over the `P(>k)`),
    difference into class probabilities, clip to `[0,1]`, **argmax** → the ordinal class. The base learner
    being a **tree** is why no scaling / outlier treatment is needed.
  - **Leak-free split.** Hold out a **test set grouped by creator (R2)** — **no creator in both train and
    test** — **stratified by industry × follower-tier** (R8 × R3), **best-effort**. **R3 is not a required
    role:** if the follower count is **absent**, **degrade to industry-only stratification** and **log** the
    fallback (do not fail). The selection is **random with a declared, logged seed**: within each stratum,
    pick whole creators in seeded-random order until ~`test_frac` of that stratum's **rows** is held out
    (target the fraction **by rows**, no per-stratum min-1 distortion), always leaving **≥1 creator in
    train** per stratum. **Log the target and realized test fraction + the seed.** Hyperparameter tuning uses
    **5-fold GroupKFold** (grouped by creator) **on the train**.
  - **F&H-max feature selection.** Fit the K−1 binary RFs on the (OHE) train with exploratory
    hyperparameters; per OHE column take the **max** importance **across the K−1 classifiers** (a feature
    useful for **even one** threshold survives — the *mean* would penalize threshold-specialized features);
    **aggregate OHE → original feature** (max); pick the **top-N** + **force `industry`**. Run **once on the
    train**: the **procedure** is the recipe, the **selected set** is a **re-derived value**; the honest
    generalization measure is the **Test-QWK** — the CV serves the tuning and is **mildly optimistic**
    (document this). **N (top-N) is a sample-size-adaptive, logged choice** — **fewer** features on small
    segments (overfit control), more on large ones (illustrative anchors: about twenty on a track of a few thousand rows, a handful on
    segments of a few hundred rows; default `round(n_rows/90)` clamped to `[6, 22]`, override-able + logged).
  - **Hyperparameter tuning.** Grid over the RF axes (`max_depth × min_samples_leaf` — values
    *illustrative*) scored by **CV-QWK**; **inside each fold**, recompute the **within-industry bounds** +
    fit the **OneHotEncoder** (no scaling) — **leak-free**. Pick the best config by **mean CV-QWK**.
  - **Final fit** on the full train with the best config (encoder + bounds fixed from the train).
  - **Split-robust evaluation (A — the honest generalization metric).** A *single* creator-grouped
    train/test split is a **lottery** on small segments: on segments of a few hundred rows the held-out QWK swings
    widely purely on *which creators* land in the test fold, which made one segment look strong and
    another broken in the same run (and made the number change between otherwise-identical runs). So the
    reported generalization is a **repeated leak-free holdout**: over **R fixed seeds** (a constant list →
    byte-reproducible), re-do the *full* pipeline (fresh grouped split → re-select → re-tune → re-fit →
    score) and report **Train / CV / Test QWK as mean ± sd**. Re-selecting + re-tuning *inside each split*
    keeps it leak-free (no feature ever peeks at that split's test). The **shipped artifact stays the
    canonical-seed model** (so the SHAP / variable-importance of `diagnosis` run on a real fitted model); only
    the **headline Train/CV/Test numbers — and the floor + overfit gates downstream — read the robust
    means**, never the single split. R is a logged choice (default 8). *(This does NOT "rescue" a weak
    segment — it de-randomises the metric: a genuinely low-signal segment stays low, but reproducibly, and a
    segment that merely got a lucky/unlucky split is no longer mis-read.)*
  - **Write** the fitted artifacts to `models/<unit>/` (the K−1 classifiers, the fitted encoder, the train
    quantile bounds, the selected features, the best config, and the **selected train/test frames** + per-row
    train creators/industry/tier — so `diagnosis` can refit per resample and evaluate the response on
    train+test) + `MODEL_metrics_<unit>.md` (**robust** Train /
    CV / Test QWK mean ± sd as the headline + the canonical-seed values + accuracy, per-industry breakdown).
    **No fitted value enters the methodology** — it is all a findings artifact in `output/`.

**4. diagnosis[u] — robustness + methodology check + interpretation.**
- *What:* judge whether the unit's model **generalizes** and is **leak-free**, and **interpret** it.
- *Why:* a traceable robustness + interpretation pass is the deliverable [[business]] consumes; it **provides
  traceability**.
- *How:*
  - **Robustness:** the **Train vs CV vs Test QWK gap** read from the **split-robust means** (A — the
    model-agent's repeated-holdout mean ± sd, not a single split) and the **per-industry** QWK / accuracy
    (where the model holds / fails). The **"severe overfit" flag = robust `Train − CV` QWK gap `≥`
    threshold** (**the SAME robust metric + operator used by `diagnosis[u]` and by [[business]]** — one
    definition, no divergence, no single-split artifact). The honest generalization reported to business is
    the **robust Test QWK mean ± sd**. Small or noisy segments (a sparse industry, a small platform segment)
    are **flagged + interpreted with caution** and **logged**; a unit whose robust mean clears the
    actionability floor but whose **mean − sd dips below it** is flagged **borderline**.
  - **Methodology check (leak-free):** assert **creator overlap train∩test == 0**; assert the **encoder +
    quantile bounds were fit-in-fold / train-only**; assert the **target's sibling KPIs + components are
    absent** from the feature set.
  - **Interpretation — RESPONSE bootstrap per-industry:** `N_boot` resamples of **TRAIN creators with
    replacement** (the recipe; the original analysis's without-replacement variant is noted), **stratified
    by industry × follower-tier**; per resample the **K−1 classifiers are REFIT** (the tuned best config,
    seed = boot index) with the **encoder / medians / bounds / train labels fixed from the full train**
    (this isolates *model* variability from the *target-definition* variability); SHAP (TreeExplainer) on
    the refit classifiers, averaged, **aggregated OHE → feature (sum) per observation**, over **train+test
    rows**. Per (industry, driver) compute the **response** — the within-sector *lever* effect: **flag**
    (x ∈ {0,1}) → `Δ = mean(φ|x=1) − mean(φ|x=0)` (minimum per-group support, a logged choice);
    **continuous** → `corr(x, φ)` (≥10 valid values, sd > 0). The **R8-industry column carries no
    response** (context, not a lever) and non-numeric features are excluded; the sector's **mean signed
    SHAP (positioning) is deliberately NOT computed** — it states where the sector's content profile sits
    vs the global baseline, not what moving a lever does, and no downstream consumer reads it. Report **mean, 95% CI (percentile), %positive,
    significance (CI excludes 0), sign-stability (a logged threshold, e.g. 70%), direction, `stat`
    (delta | corr) and `coverage`** (valid runs; rows under a logged min-coverage are excluded + logged).
    **Emit these per (industry, driver) in machine-readable form** so `model-summary` folds them into
    `MODEL_context` §3 `shap_by_industry` — the structured source [[business]] gates on (not prose / images).
    The directions / values are **findings**, never frozen.

> [!warning] Contradiction (detected and resolved 2026-06-13)
> The previous version of this section computed,
> per (industry, driver), the **sector's signed mean SHAP** and handed it to [[business]] as evidence
> of the driver/lever. The updated reference notebooks (not included in this repository)
> distinguish two statistics: **Response** (lever effect *within* the sector — flag: `Δφ(x=1)−φ(x=0)`;
> continuous: `corr(x, φ)`) and **Positioning** (the sector's mean φ = net shift of the profile, **not**
> a lever): **only the Response authorizes the lever reading**. The pipeline now computes and consumes **only the
> Response**; the Positioning, although computed by the reference notebooks, stays **deliberately out of the
> contract** (curatorial choice: no downstream block has a legitimate use for it).
  - **Variable importance (model composition):** make it **extremely clear which features enter the model
    and how much they matter**, on two complementary axes. **(a) Global per unit:** the **impurity F&H-max**
    ranking (max `feature_importances_` across the K−1 classifiers, OHE→original by max — the SAME
    aggregation the top-N selection used) **plus** a **permutation importance on the test set** (shuffle one
    original feature, re-encode with the train-fit encoder, re-predict; report the **QWK drop, mean ± sd**
    over a fixed number of repeats with a **fixed seed**; *practically significant* when `mean − 2·sd > 0` —
    the significance that derives from the model diagnosis). **(b) Per industry:** **mean |SHAP| with
    bootstrap 95% CI**, collected from the **same creator resamples** as the signed SHAP block (no extra
    cost; one uncertainty model). **Emit both in machine-readable form** (`selected_features` + `global` +
    `by_industry` + `params`) so `model-summary` folds them into `MODEL_context` §3 `variable_importance` —
    the structured source for [[business]]'s model-composition section and VI-driven recommendations.
    `perm_repeats` and the seed are tuned, **logged** choices.
  - **Write** `plots/<unit>/` (confusion matrix, per-industry QWK, SHAP-CI plots, **variable-importance
    global** `05_variable_importance_global.png` + **per-industry** `06_vi_<industry>.png`) +
    `MODEL_diag_<unit>.md`.

**5. model-summary — fan-in + context file (terminal).**
- *What:* fan-in all units' metrics + diagnostics; assemble `MODEL_context.md`.
- *Why:* the block's terminal node produces the single self-contained, parsable handoff [[business]]
  depends on.
- *How:* read every `MODEL_metrics_<unit>.md` + `MODEL_diag_<unit>.md`; assemble `MODEL_context.md` — the
  inherited **`role_map`** (pass-through copy from `PREP_context`, **not** re-inferred), the **`units[]`**
  inventory (§1) and the **`shap_by_industry` + `variable_importance`** blocks (§3, folded from the diagnosis
  outputs) + the fixed sections (see *Expected outputs*). Keep observed facts distinct from inferences. It is a
  **worker** (not the manager).

## Binding rules

MODEL **does not re-bind**: it consumes the role map (R1–R10) from `PREP_context.md`. Names in parentheses
are *illustrative examples only*. The roles MODEL *actively uses*:

> **How the role map reaches the workers.** The **Model Manager** reads it from `PREP_context.md` to build
> the plan; each **worker** then receives it via the plan's `binding` field (orchestrator-passed,
> [[CLAUDE]] §9), so the workers resolve roles **from the plan binding**, **not** by re-opening
> `PREP_context.md` for roles. Same convention as [[eda.methodology]] / [[fe.methodology]] /
> [[prep.methodology]].

- **R7 KPIs — two sub-roles** (both read from the **inherited `role_map`**, where the R7 sub-role was
  recorded upstream at DATA — [[data.methodology]]; MODEL does **not** re-infer them by name). The target
  **rate** binds **both ends by sub-role**, never by literal name: the **numerator** = an R7
  **engagement/conversion** KPI (role `R7-engagement` / `R7-conversion`) flagged `target_candidate` by PREP
  (e.g. `likes`, `total_clicks`); the **denominator** = an R7 **awareness/exposure** KPI (role
  `R7-awareness`; reach / impressions / views — e.g. `reach`). MODEL chooses the unit's target and **drops the other R7 KPIs + the target's own numerator
  & denominator** from the features (leakage; e.g. siblings `comments` / `shares` / `saves` /
  `video_views` dropped). **Tie-break + log** when a sub-role has multiple candidates (denominator:
  highest-coverage awareness KPI, ties by `reach > impressions > views`; numerator: per registry / scope).
  **Required per track: ≥ 1 `target_candidate` numerator *and* ≥ 1 awareness/exposure denominator** — else
  the rate cannot be formed → **fail-and-diagnose**.
- **R8 industry / sector** — the **within-industry binning** + per-industry interpretation key. This is a
  **required role bound upstream at DATA** (the R8-industry sub-attribute — [[data.methodology]]), so its
  absence is **caught early** at the DATA gate; MODEL **relies on it** and keeps a **defensive backstop**
  (if still unresolved → fail-and-diagnose). `industry` is **forced** into every model. (e.g. `industry`.)
- **R3 follower count** — split + bootstrap **stratification** (industry × follower-tier). (e.g.
  `followers`.)
- **R2 creator identity** — the **grouping key** for the leak-free split / CV (no creator in train and
  test). (e.g. `creator_name`.)
- **R4 content-type** — segments **TT-R** into the **Reels / TikTok** model units (inherited; `reel` →
  Reels, `tiktok` → TikTok); used to **subset**, then **excluded from the features**.
- **All other columns** — **candidate features**, subject to **DROP_COLS by role** + **complete-case**
  (*Procedure* step 2). A new / uncatalogued column rides the inherited role / NA contract.
- **DROP_COLS is expressed by role**, **never** by hard-coded dataset names.
- Every binding pass-through, every **drop**, and every **tuned choice** (K, top-N, hyperparameters,
  sign-stability threshold, sparse-industry handling) → [[decision-log]].

## Expected outputs

Per unit: a **fitted model** + **diagnostics** + **plots**. One block-level handoff: `MODEL_context.md`.
The context file is the sole **knowledge** input handed to [[business]]; the artifacts under `models/` +
`plots/` are the **data** artifacts it points to.

**Format & paths** ([[data-folder]], [[CLAUDE]] §10) — `<unit>` ∈ {`sto_fhrf`, `reels_fhrf`,
`tiktok_fhrf`} (*illustrative for the current scope*):
- `pipeline-data/output/data/model_ready_<unit>.parquet` — per-unit model-ready frame (**transient**).
- `pipeline-data/output/models/<unit>/` — the fitted artifacts (K−1 classifiers, encoder, train bounds,
  selected features, best config, selected train/test frames for the response bootstrap).
- `pipeline-data/output/plots/<unit>/` — confusion matrix, per-industry, SHAP-CI plots,
  variable-importance plots (`05_variable_importance_global.png`, `06_vi_<industry>.png`).
- `pipeline-data/output/findings/MODEL_prepspec_<unit>.md`, `MODEL_metrics_<unit>.md`,
  `MODEL_diag_<unit>.md` — **transient** per-unit findings, folded into `MODEL_context.md` by
  `model-summary`.
- `pipeline-data/output/findings/MODEL_context.md` — the handoff context file (assembled by
  `model-summary`): markdown with a YAML frontmatter header and the **fixed section structure** below, so
  [[business]] parses it deterministically.

**Frontmatter (YAML):**

```yaml
block: MODEL
status: OK              # mirrors the plan-contract status
generated_for: BA
tracks: [STO, TT-R]
unit_ids: [sto_fhrf, reels_fhrf, tiktok_fhrf]   # the enumerated model-unit ids (illustrative; detail in §1 units[])
artifacts:
  - pipeline-data/output/models/
  - pipeline-data/output/plots/
```

**Fixed sections** (stable headings, in this order):

1. `## 1. Model-unit inventory` — the inherited **`role_map`** (pass-through from PREP; R7 sub-roles +
   R8-industry) + **every model unit**; **must contain the machine-readable block below.**
2. `## 2. Performance & generalization` — per unit: Train / CV / Test QWK (+ accuracy), the gap, the
   per-industry breakdown.
3. `## 3. Interpretation` — per unit / industry: the response-bootstrap summary (sign-stable / significant
   lever effects, directions, stat form) **and the model composition** (which features enter each model,
   global + per-industry importance). **Must contain the machine-readable `shap_by_industry` AND
   `variable_importance` blocks** (below) — the sources [[business]] **gates on deterministically**, not by
   parsing prose / images; the prose + plot pointers *describe* them (the full SHAP matrices stay in the
   plots, not copied here).
4. `## 4. Methodology checks` — per unit: creator overlap == 0, fit-in-fold / train-only confirmation,
   sibling-KPI exclusion.
5. `## 5. Forward-pointers to BA / anomalies` — what [[business]] must surface (managerial implications,
   per-industry drivers), small-sample caveats, anomalies.

**Machine-readable block** — inside section 1, a fenced `yaml` block so [[business]] parses it without
prose heuristics. **§1 carries two blocks — the inherited `role_map` and the `units[]` inventory:**

```yaml
role_map:                                  # inherited from PREP (pass-through); R7 carries its sub-role
  <col>: <R-role or feature family>        # e.g. reach: R7-awareness, likes: R7-engagement, industry: R8-industry
units:
  - id: <unit id>                          # e.g. sto_fhrf
    track: STO | TT-R
    platform_segment: <R4 level | none>    # e.g. reel / tiktok / none
    model_family: <registry family_id>     # e.g. fhrf
    target:
      numerator_role: R7-engagement | R7-conversion    # the chosen target_candidate (sub-role from role_map)
      denominator_role: R7-awareness                    # sub-role from role_map (reach / impressions / views)
      formula: "<numerator> / <denominator>"            # rate; illustrative: likes/reach, total_clicks/reach
      n_classes: <int>                                  # the tuned, logged K
    selected_features: [<feature>, ...]    # re-derived (finding)
    hyperparameters_best: {<axis>: <value>, ...}        # finding
    metrics:                               # findings — headline = split-robust mean±sd (A)
      cv_qwk: <float>                      # canonical-seed CV (served tuning)
      train_qwk: <float>                   # canonical-seed train
      test_qwk: <float>                    # canonical-seed held-out (the shipped artifact's own split)
      test_qwk_robust_mean: <float>        # AUTHORITATIVE generalization: mean over R repeated holdout splits
      test_qwk_robust_sd: <float>          # its standard deviation (the single-split swing)
      train_qwk_robust_mean: <float>
      cv_qwk_robust_mean: <float>
      robust_n_splits: <int>
    artifacts: {model_path: pipeline-data/output/models/<unit>/, plots_path: pipeline-data/output/plots/<unit>/}
    methodology_ok: <bool>                 # creator overlap == 0 & leak-free checks passed
```

**Machine-readable block (§3)** — the **response bootstrap per industry**, the structured source [[business]]
gates on (per-driver `significant` + `sign_stable`). `mean` is the **response** (the within-sector lever
effect; `stat` names its form, `coverage` the valid bootstrap runs). A fenced `yaml` block inside section 3:

```yaml
shap_by_industry:                          # per unit → industry → drivers (BA's validated-diagnostics gating source)
  <unit id>:
    <industry value>:
      - {driver: <feature>, mean: <float>, ci_low: <float>, ci_high: <float>,
         pct_positive: <float>, significant: <bool>, sign_stable: <bool>, direction: up | down,
         stat: delta | corr, coverage: <int>}   # mean = RESPONSE (Δφ flag / corr continuous)
```

**Machine-readable block (§3, second)** — the **variable importance / model composition**, the structured
source for [[business]]'s "what enters the model" section and the VI-driven recommendations. A second
fenced `yaml` block inside section 3:

```yaml
variable_importance:                       # per unit → model composition + two importance axes
  <unit id>:
    selected_features: [<feature>, ...]    # the features entering the model (== units[].selected_features)
    global:                                # ranked by perm_qwk_drop_mean desc
      - {feature: <feature>, perm_qwk_drop_mean: <float>, perm_qwk_drop_std: <float>,
         perm_significant: <bool>,         # mean − 2·sd > 0 (significance from the model diagnosis)
         impurity_fhmax: <float>}          # F&H-max impurity (selection-coherent ranking)
    by_industry:                           # mean |SHAP| with bootstrap 95% CI (same resamples as shap_by_industry)
      <industry value>:
        - {driver: <feature>, mean_abs_shap: <float>, ci_low: <float>, ci_high: <float>}
    params: {perm_repeats: <int>, perm_metric: quadratic_kappa, perm_seed: <int>, n_boot: <int>}
```

**Single source of truth.** The machine-readable blocks inside `MODEL_context.md` — `role_map` + `units[]`
(§1) and `shap_by_industry` (§3) — are the **authoritative inventory + interpretation read by [[business]]**;
the artifacts under `models/` + `plots/` are the **authoritative data** they point to. The per-unit findings (`MODEL_prepspec/metrics/diag_<unit>.md`) and
`model_ready_<unit>.parquet` are **transient** inter-worker handoffs, folded into `MODEL_context.md`. **No
duplicated artifacts in the wiki** — knowledge pages link to `output/`. The context file contains
*descriptions*, not copied data; observed facts are kept distinct from inferences.

## Validation gate

Deterministic checks ([[validation-gates]]) to pass before handoff to [[business]] — an **orchestrator
step, not a worker**, and pass / fail **given the tuned parameters logged** (K, top-N, hyperparameters):

- **Per-unit artifacts exist:** for **every enumerated unit**, the fitted model dir
  (`models/<unit>/`), the plots dir (`plots/<unit>/`), and the per-unit findings exist. The plots dir of a
  fitted unit contains the **variable-importance plots**: `05_variable_importance_global.png` and at least
  one `06_vi_<industry>.png` per industry carried by `variable_importance.by_industry`.
- **Leak-free:** the methodology check recorded **creator overlap train∩test == 0** for every unit; the
  target's **sibling KPIs + components are absent** from the unit's feature set.
- **Target raw-source honored:** the target rate was computed from the **`target_candidate`** numerator and
  an **awareness/exposure** R7 denominator PREP passed raw (not from a transformed / scaled / encoded
  column); both resolved **by sub-role**.
- **Unit count reconciles:** the number of units with artifacts **==** N enumerated by the manager
  (logged); any `skip` is logged with reason.
- **Context-file conformance:** `MODEL_context.md` exists with the required YAML frontmatter; all **five
  fixed sections** are present, in order; the **machine-readable blocks parse** as valid YAML: the
  **`role_map`** (inherited, R7 sub-roles + R8-industry) and the **`units[]`** block in §1 (keys `id`,
  `track`, `model_family`, `target.{numerator_role,denominator_role,formula,n_classes}`,
  `metrics.{cv_qwk,train_qwk,test_qwk,test_qwk_robust_mean,test_qwk_robust_sd}` (A — the robust mean±sd is
  the authoritative generalization metric), `artifacts.{model_path,plots_path}`, `methodology_ok`), **and** the
  **`shap_by_industry`** block in §3 (per-driver keys `driver`, `mean`, `ci_low`, `ci_high`, `pct_positive`,
  `significant`, `sign_stable`, `direction`, `stat`, `coverage`), **and** the **`variable_importance`** block in §3 (per unit:
  `selected_features` non-empty and consistent with `units[].selected_features`; `global` rows with keys
  `feature`, `perm_qwk_drop_mean`, `perm_qwk_drop_std`, `perm_significant`, `impurity_fhmax`; `by_industry`
  rows with keys `driver`, `mean_abs_shap`, `ci_low`, `ci_high`; `params` present).

These are deterministic pass / fail checks, **distinct from the statistical diagnosis** (robustness / SHAP)
performed inside `diagnosis[u]`: a **poor QWK does *not* fail the gate** (it is a *finding* for
[[business]]); a **missing artifact or a creator leak *does*.**

> The [[orchestrator]] reaches these checks via the plan's `gate_ref` ([[CLAUDE]] §9) and applies them as a
> **control-plane step** ([[CLAUDE]] §11) — **not** as a worker.

## Block-specific deploy policy

**Fail-and-diagnose** ([[deploy-policy]]). **Stop, isolate the breaking point, and expose why** in the
[[decision-log]] if the input is *structurally* different: `PREP_context.md` is missing or non-conformant
(role map / `target_candidate` / NA contract unreadable); a column declared in the PREP `tracks_detail` is
**absent** from a parquet; **no R8 industry / sector role** resolves (normally caught earlier at the DATA
gate — defensive backstop here); **no usable `target_candidate` numerator or no R7 awareness/exposure
denominator** for a track (the target rate cannot be formed); the **R4 level** needed for a TT-R segment is
absent; or a **unit's frame empties** after the DROP_COLS / complete-case / target-NaN drops. **Not** a
structural break — handled normally, not failed: a **slimmer feature set** (fewer heavy columns); a
**sparse industry** (handled by the logged sensible binning choice); a **poor QWK** (a *finding*, not a
failure). Never silently adapt, never blind-retry. [[adaptive-binding]] (inherited from upstream) handles
column-*name* differences; this policy governs the *exceptional* missing-input / empty-unit case.

## What to log

Record in the [[decision-log]] (the **runtime** decision log — `decision_log_MODEL.jsonl`, distinct from
the vault's `log.md`):

- The **unit enumeration**: **N**, and for each unit (track, platform segment via R4, `target_candidate`
  chosen, model family) — and any unit pruned via **`skip`**, with reason.
- Every **drop**: the **DROP_COLS** components (columns + role + reason), the **complete-case rows** (count
  + the numeric columns that triggered them), the **target-NaN / non-finite rows** (count) — per unit.
- The **tuned choices**, each with rationale + downstream reasoning: **K** (class count + why, given sample
  size / balance), **top-N** (selection size), the **winning hyperparameters** (recorded as a *finding*,
  not frozen), the **sign-stability threshold**, the **sparse-industry handling** (which industries, what
  choice).
- The **target definition** per unit: the R7 engagement/conversion **numerator** + the R7
  awareness/exposure **denominator** (both by sub-role) + **any tie-break applied** when a sub-role had
  multiple candidates + the within-industry binning.
- The **leak-free assertions**: creator overlap == 0, fit-in-fold / train-only, sibling-KPI exclusion.
- The **per-unit metrics** (Train / CV / Test QWK) and the **response interpretation** handed to
  [[business]] — as **findings** — plus the response exclusions (insufficient support / coverage).
- Any **fail-and-diagnose** trigger and any fallback applied.
