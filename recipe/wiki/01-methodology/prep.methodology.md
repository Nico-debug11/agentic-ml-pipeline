---
type: methodology
title: prep.methodology — PREP
tags: [pipeline/methodology, pipeline/prep]
status: in-progress
updated: 2026-06-11
---

# `prep.methodology.md` — block [[prep]]

> Operational recipe read by the **DP Manager** (Data Preparation). Structure: [[_template-methodology]].
> Written in English; the section headings follow the template.
> **Replicate the methodology, not the values** ([[CLAUDE]] §7) — and the load-bearing principle of this
> block: **PREP fits nothing.** No mean to impute, no scale, no encoding map, no winsor bound, no PCA
> loading. Everything *value-fitted* is **deferred to the per-model prep-specialist of [[model]]**, fitted
> **inside cross-validation (train-fold only)**, leak-free by construction. PREP **inherits** the role map
> (R1–R10) from [[fe]] and **does not re-bind** ([[adaptive-binding]]).

## Block objective

Fourth block of the pipeline, on **two tracks** ([[split-rule]]: **STO** stories, **TT-R**
reels/TikTok). Consume the two FE-enriched datasets + `FE_context.md` and apply a **deterministic,
model-agnostic light filter** that produces a *congruent* dataset each modelling notebook of [[model]]
can start from. PREP does four things and **nothing more**: (1) an **idempotent name guard**; (2) **exact
duplicate removal**; (3) removal of the **only** rows no model can use — those broken in a
**universally-required** role (join-key R1 / temporal R5) — plus **domain-validity** coercion of
impossible values; (4) the core deliverable — a **typed NA contract**: every NaN labelled `na_kind`
(**structural** vs **genuine**), with the **structural ones resolved in place** by a documented constant — a
**sentinel** (an out-of-range value for numeric columns, `'missing'` category for categoricals), **logged** —
while **genuine** NaN are left labelled for MODEL. PREP **does not data-fit anything** (no median-impute,
encoding, scaling, statistical-outlier treatment) and does not define the target — those are the per-model
prep-specialist of [[model]], fitted in CV; a **sentinel is a fixed constant (recipe), not a fit**, so
resolving structural NaN with it stays **leak-free and model-agnostic**. The design intent is to **keep as
many rows as possible** and hand MODEL the **maximal information** (per-column `na_kind`, `na_fill`, missing
counts, `target_candidate` flags) so the per-model step decides **per-target, with full context** — important
because **TT-R exposes multiple candidate target KPIs** (likes / comments / shares / saves …) and PREP is
**model-agnostic**: it cannot know which KPI a given model will use, so a global row-drop would discard rows
useful to one model only because useless to another.

## Expected inputs

Described as **roles + locations**, not as the current dataset's specific names.

1. **FE handoff** — `pipeline-data/output/findings/FE_context.md` ([[fe.methodology]] output): the
   **feature inventory per track** (`tracks_detail`), the **inherited role map** (R1–R10), the per-column
   `na`/flag hints and the **`target_candidate`** flags. PREP reads the role map from here; it **does not
   re-bind**.
2. **FE datasets** ([[data-folder]], paths per [[CLAUDE]] §10):
   - `pipeline-data/output/data/stories_fe.parquet` — the **STO** track.
   - `pipeline-data/output/data/reels_tiktok_fe.parquet` — the **TT-R** track.

Roles inherited from [[data]]/[[eda]]/[[fe]] (full list in [[data.methodology]] *Binding rules*). The
ones PREP **actively uses**: **R1** join-key and **R5** temporal (the two *universally-required* roles —
a row broken in either is unusable by any model), and **R7** performance KPIs (the **`target_candidate`**
columns, passed through **raw**). All other columns are handled **by name / family** for NA typing (see
*Procedure*).

## Subagent roles

The block follows the plugin's two-tier control model — **the [[orchestrator]] spawns; the manager
plans** (see [[block-manager]]). Each worker has its own stable sub-heading below, so the
plan-contract `role_ref` ([[CLAUDE]] §9) anchors to the **individual worker** (e.g. the plan's `role_ref`
for the STO worker is `[[prep.methodology#prep-sto]]`), not to this section as a whole. The *how-to* for
each worker is the matching step of *Procedure (what / why / how)*.

**The DAG is structured data, not prose.** The worker dependencies are a **fixed topology** — they do not
change with the dataset (unlike the binding, inferred upstream). The manager **copies** the **Worker DAG**
below into each worker's `depends_on` ([[CLAUDE]] §9) — it does **not** re-derive it — and prunes a node
only via `skip` (logged in the [[decision-log]]). The [[orchestrator]] reads parallelism and the
**fan-in barrier** from those edges. The pipeline is **×2 tracks** (STO, TT-R), so the DAG carries one
filter per track plus a single terminal fan-in.

```text
# Worker DAG — fixed topology (the PREP slice). Copy into `depends_on`; prune only via `skip`.
prep-sto:     []                       # parallel — deterministic filter + NA typing on STO
prep-ttr:     []                       # parallel — deterministic filter + NA typing on TT-R
prep-summary: [prep-sto, prep-ttr]     # fan-in barrier (terminal): reconcile + PREP_context.md
# ── Gate (orchestrator step, NOT a worker) on prep-summary's output → Log → handoff to model
```

> [!warning] Contradiction with the source diagram — intended deviation
> The original design diagram (PREP slice; not included in this repository) drew **two boxes**: "NA·dup·outlier
> cleaning" and "encoding·scaling transformation". This methodology **deliberately diverges**:
> 1. **Encoding and scaling are NOT in PREP** — they live in the **per-model prep-specialist** of [[model]],
>    fitted **inside CV** (on the train-fold only). They are **fitted values** ([[CLAUDE]] §7) and doing them here,
>    once on the whole dataset, would introduce **leakage** (the test would influence mean/scale/maps).
> 2. **Outliers are NOT in PREP** — winsorizing requires percentile bounds: global = leakage; and
>    outlier sensitivity is **model-dependent** (trees don't care, linear models do). So
>    they belong to the prep-specialist of [[model]]. PREP **observes and reports** only.
> 3. **NA-handling is *typing + light filter*, not resolution** — **genuine** NA are not
>    resolved here: they are **labelled and kept** (drop-per-target / imputation → [[model]], in CV).
>    PREP resolves only the obvious and universal (dups, rows broken in R1/R5, impossible values).
> The diagram's **"PREP input agent"** node is **absorbed** by the manager-planner and by the workers that
> read via the role map: the one-off note in [[block-manager]] applies (I don't re-explain it here).
> *Sources:* old topology = original design diagram; new = this methodology (source of
> truth; deviation tracked here, rule §4 of [[CLAUDE]]).

### DP Manager

Planner subagent. Spawned by the [[orchestrator]]. Reads this `prep.methodology.md` and the upstream
`FE_context.md` (the role map + the `target_candidate` flags + the per-track column inventory); performs a
*schema-level inspection* of the two FE parquet (which columns are present per track, which carry NaN) to
decide the plan and the **`depends_on` edges**; then **returns a structured PLAN — it spawns nothing.**
The plan is the canonical object defined once in the **plan contract** ([[CLAUDE]] §9). The [[orchestrator]]
then spawns the workers according to the plan. **Note on `model`:** every PREP worker is **purely
deterministic** (no semantic / judgement phase), so the manager may assign them a **light model**
(`haiku`).
*How-to:* [[prep.methodology#Procedure (what / why / how)|Procedure]] step 1.

### prep-sto

STO filter + NA typing. **Reads** `pipeline-data/output/data/stories_fe.parquet`, applies the deterministic
filter (name guard, exact-duplicate removal, universally-broken-row drop on R1/R5, domain-validity
coercion), **types every NaN** (`na_kind: structural | genuine`) and **resolves the structural ones with a
documented sentinel** (`na_fill`) per the family taxonomy (*Procedure* step 2); **writes** the filtered STO
dataset to `pipeline-data/output/data/stories_prep.parquet` **and** a **transient** findings artifact
`pipeline-data/output/findings/PREP_sto_findings.md` (the per-column `na_kind` / `na_fill` table + missing
counts + dropped-row counts) — the explicit handoff read by `prep-summary`, which runs as a separate worker
process. Does **not data-fit** anything (no median-impute / encode / scale) and does not define the target.
*How-to:* [[prep.methodology#Procedure (what / why / how)|Procedure]] step 2.

### prep-ttr

TT-R filter + NA typing. Same as `prep-sto` on `reels_tiktok_fe.parquet` → writes
`pipeline-data/output/data/reels_tiktok_prep.parquet` + the transient
`pipeline-data/output/findings/PREP_ttr_findings.md`.
*How-to:* [[prep.methodology#Procedure (what / why / how)|Procedure]] step 2.

### prep-summary

**Terminal fan-in** (`depends_on: [prep-sto, prep-ttr]`). **Reads** the two transient findings
(`PREP_sto_findings.md`, `PREP_ttr_findings.md`) **and the upstream `FE_context.md`** (for the FE-split
per-track `row_count` — needed by the reconciliation — and the `target_candidate` flags to propagate; a
separate worker process cannot receive them in memory). Runs the **reconciliation** (per-track:
`prep_rows + dropped_rows == FE_rows`; each track non-empty), **folds** the two `na_kind` tables, and
**assembles + writes** the **PREP context file** `pipeline-data/output/findings/PREP_context.md` for
[[model]]. This is the block's terminal node; its outputs cross the gate to [[model]]. It is a **worker**
(not the manager).
*How-to:* [[prep.methodology#Procedure (what / why / how)|Procedure]] step 3.

The **model per worker is part of the plan** — here, light (`haiku`) for all three, since none has a
judgement phase.

## Block playbook

The choreography is the PREP-specific instance of the [[block-manager]] contract. Order is carried
by the plan's `depends_on` edges ([[CLAUDE]] §9) — copied from the **Worker DAG** — not by this prose. PREP
runs on the **two tracks** ([[split-rule]]).

1. **Orchestrator → spawns the DP Manager.** ([[orchestrator]])
2. **Manager plans.** Reads `prep.methodology` + the upstream `FE_context.md` (role map + `target_candidate`)
   + inspects the two FE parquet → returns the structured plan (worker specs, light `model`, `depends_on`).
   It does **not** spawn and does **not** execute.
3. **Orchestrator → spawns the two filters in parallel** (`prep-sto`, `prep-ttr`, both `depends_on: []`):
   each filters + types NaN on its track → `…_prep.parquet` + a transient `PREP_{sto,ttr}_findings.md`.
4. **Barrier (fan-in) → `prep-summary`.** The orchestrator **waits for both** (the condition is exactly
   `prep-summary.depends_on`), then spawns `prep-summary`: reads the two findings **+ `FE_context.md`** (FE
   row counts + `target_candidate`), reconciles the row counts, folds the `na_kind` tables, and assembles +
   writes `PREP_context.md`.
5. **Gate → Log → handoff → [[model]].** The deterministic [[validation-gates|gate]] (an orchestrator
   step, **not** a worker) validates the handoff; choices are recorded in the [[decision-log]]; the
   handoff to [[model]] is **passive via `output/`** (model reads the context file + the two datasets —
   PREP does not "send" anything).

## Procedure (what / why / how)

**Conventions** (apply to both filter workers):
- **PREP fits nothing.** The single rule that places every operation: *does it learn a parameter from the
  data?* — **yes → [[model]]** (in CV, train-fold only); **no → PREP**. Dropping a row is **not** learning a
  parameter → PREP may do it freely. Imputing a value, fitting a scaler, building an encoding map, choosing
  a winsor bound **is** → those are MODEL's. This is why PREP can run **once, globally, leak-free**. A
  **sentinel** for *structural* NaN is likewise a **fixed constant** (recipe, not a learned parameter) → PREP
  applies it; only the **data-fit** fill of *genuine* NaN (median / most-frequent, train-fold) stays MODEL's.
- **Targets stay raw.** The `target_candidate` columns (R7 KPIs marked by [[fe]]) are **passed through
  untouched** — not scaled, not encoded, not imputed — so [[model]] defines/transforms the target
  leak-free. PREP does **not** compute any target (neither STO's `total_clicks/reach` nor any TT-R engagement
  ratio); it only **propagates the flag**. TT-R in particular exposes **multiple candidate target KPIs**
  (likes / comments / shares / saves …) and PREP is **model-agnostic** — it cannot know which a given model
  will use, which is why it **labels** (not globally drops) genuine NaN.
- **Domain-validity is recipe, not a fit.** Validity rules are **declared domain knowledge** (like the
  lexicons / the holiday calendar — [[CLAUDE]] §7), not learned from the data: counts `≥ 0`, ratios `∈
  [0,1]` (`face_frame_ratio`, `adj_density`, …), a parsable datetime for R5. A value that **violates** a
  rule is a data error → **coerced to NaN and labelled `genuine`** (it then rides the genuine-NA contract
  to MODEL). This is **not** statistical outlier clipping (which is leaky + model-dependent → MODEL).
  **Mass-coercion tripwire:** a declared rule that flags **more than 20% of a column's non-null values**
  is, overwhelmingly, a **mis-declared rule** (wrong scale — e.g. bounding a 0–255 `brightness` to `[0,1]`),
  not a data error → the worker **aborts (fail-and-diagnose)** instead of coercing en masse; the fix is a
  reviewed change to the declared rules in the skill, never a silent mass-NaN.

**1. DP Manager — planning, role-map inheritance & DAG.**
- *What:* read `FE_context.md` (role map + `target_candidate` + per-track column inventory) + a
  schema-level inspection of the two FE parquet → build the plan: worker specs, light `model` per worker,
  `depends_on` (two filters `[]`; `prep-summary` → both).
- *Why:* planning off the inherited role map avoids re-recognition and keeps deploy reconfiguration-free
  ([[adaptive-binding]]). Encoding the order as `depends_on` makes parallelism and the fan-in barrier
  deterministic, not inferred from prose.
- *How:* read the role map; confirm R1 (join-key) and R5 (temporal) are resolvable and the
  `target_candidate` set is known; set `depends_on`; emit the plan ([[CLAUDE]] §9). If `FE_context.md` is
  missing / non-conformant (the role map or `target_candidate` cannot be read) → **fail-and-diagnose**.
  On a **single-track deploy** (a track absent from `FE_context.md`), prune that track's `prep-*` worker
  via `skip` **and list only the present tracks' findings among `prep-summary`'s `inputs`** — the pruned
  track's findings file will never exist, and listing it primes the fan-in worker to misread the normal
  pruned case as an anomaly requiring custom handling.

**2. prep-{sto,ttr} — deterministic filter + NA typing.**
- *What:* on the track's FE dataset, apply the four deterministic actions and write the filtered parquet +
  the transient findings. **No fitting.**
- *Why:* a deduplicated, schema-uniform dataset with **every NaN typed** is the congruent base each
  modelling notebook restarts from; the typing is what lets MODEL treat structural vs genuine NaN
  oppositely without re-deriving the semantics.
- *How:*
  - **Mechanism A (binding).** The block's skill provides the canonical implementation of steps a–e
    (`prep-skill/scripts/prep_track.py`): the worker **executes it verbatim via Bash from its
    absolute path** under the plugin's `skills/` dir, parameterized by `--track` — it does **not** copy,
    rewrite, inline or extend it, and adds **no** validity rule at runtime (a new rule is a reviewed
    skill change). The script logs its own `script_provenance` (path + sha256) into the
    [[decision-log]]; the gate verifies it (see *Validation gate*). The sub-steps below describe **what the
    script does**, so the worker can verify its output — not a license to re-code them.
  - **a. Name guard (idempotent).** `df.columns = df.columns.str.strip().str.replace(' ', '_')` (lowercase
    if not already). Authoritative standardization is [[eda]]'s; here it is a **safety net** for the
    **heavy-feature columns** joined in [[fe]] (which EDA never saw). On already-clean names it is a no-op.
  - **b. Exact-duplicate removal.** Drop fully-duplicated rows (`df.drop_duplicates()`); record the count.
  - **c. Universally-broken-row drop.** Drop a row **only** when a *universally-required* role is unusable:
    **R1** (join-key) missing/duplicated-residual, or **R5** (temporal) **unparsable to datetime**. These
    rows are useless to **every** model (no identity, or no time → no temporal features). Record the count
    and the reason. **This is the only row-drop PREP performs.**
  - **d. Domain-validity coercion.** Apply the declared validity rules (*Conventions*); a violating value →
    set to `NaN`, to be typed `genuine` in step e. Record which values were coerced, by column.
  - **e. NA typing + structural resolution (`na_kind`, `na_fill`).** Label **every** column's NaN as
    **structural** or **genuine** per the **family taxonomy** below. **Structural NaN are resolved in place**
    with a **documented sentinel** — a fixed constant, **not** a data-fit: an **out-of-range** value for
    numeric columns (e.g. `-1` for the `[0,1]` face / media ratios — choose a value **below the column's
    observed range** so a tree isolates "missing" cleanly; **never** a blanket `-1` where `-1` is a legal
    value, e.g. `mood_score ∈ [−1,1]`) and the `'missing'` category for categoricals; the chosen sentinel is
    recorded as `na_fill` per column and **logged**. **Genuine NaN are kept and labelled** (their resolution —
    drop-per-target or median-impute, both **data-fit** — is MODEL's, in CV). A column **not** in the taxonomy
    (new on deploy) defaults to **`genuine`** (conservative) and the default is **logged**.

  **NA-kind family taxonomy** (recipe — declared, not fitted). The bulk of NA typing concerns the
  **inherited + heavy pass-through** columns; the [[fe]]-built features are mostly **0/neutral-filled by
  their FE recipe**, so they rarely carry NaN.

  | Family / column | Origin | `structural` NaN when… | `genuine` NaN when… |
  |---|---|---|---|
  | Face ratios (`face_frame_ratio`, `first_face_position_ratio`) + heavy visual | R9 inline + heavy | no face detected (indicator: `has_human_face=0`) | a present value is impossible → coerced (step d) |
  | Audio features | heavy pass-through | media has no audio track | — |
  | `transcription` (raw) | heavy | no **usable** speech (no speech, or speech too poor / noise-dominated — indicator: `has_transcription=0`) | — |
  | `cleaned_*_it` / `cleaned_*_en` | heavy | source text structurally absent (`transcription`/caption absent) | cleaning/translation failed on text that **was** present |
  | Similarity indexes | heavy | no reference available to compute | — |
  | Creator category / hook / tone / BERT-5 | heavy categorical | not applicable by design (e.g. no hook) | missing on a row that should carry it |
  | Recency `days_since_*` (`days_since_creator_last_post`, `days_since_brand_last_{story,post}`) | heavy pass-through | heavy source row absent (no R1 join match → all heavy cols NaN together) → out-of-range numeric sentinel below the observed range (min ≈ 0) | a present value is impossible → coerced (step d) |
  | FE-built features (temporal **rolling counts** `*_last_30d`, generic flags, story-group, text-derived) | built | — (FE neutralizes to 0/neutral) | source role NaN — but an R5-NaN row is **universally broken** (step c) |
  | KPI (R7) — `target_candidate` = `R7-engagement`/`R7-conversion` numerators (e.g. `total_clicks`, `likes`, `comments`); the `R7-awareness` denominator (e.g. `reach`) is R7 but **not** a target_candidate | inherited | a track-absent KPI is a **missing column**, not a NaN | a KPI that **should** be present is NaN (reporting/export error) |
  | Creator / brand attributes (R2/R3/R8) | inherited | — | missing on a row (e.g. follower count NaN) |
  | Join-key / temporal (R1/R5) | inherited | **never** structural | missing/unparsable → **universally broken → drop row** (step c) |

  Write the filtered frame to `pipeline-data/output/data/{stories,reels_tiktok}_prep.parquet` and the
  transient `pipeline-data/output/findings/PREP_{sto,ttr}_findings.md` (per-column `na_kind` + `na_fill` +
  `n_missing`, the dropped-row counts, the coercions).

**3. prep-summary — reconciliation + context file (terminal fan-in).**
- *What:* fan-in the two findings; run the **row reconciliation**; assemble the PREP context file for MODEL.
- *Why:* the block's terminal node produces the single self-contained, parsable handoff [[model]] depends on.
- *How:* read `PREP_sto_findings.md` + `PREP_ttr_findings.md` **+ `FE_context.md`** (its
  `tracks_detail.{STO,TT-R}.row_count` and the `target_candidate` flags); verify per track that
  `prep_row_count + rows_dropped == FE_split_row_count` and each track is non-empty; **fold** the two
  `na_kind` tables; **propagate** `target_candidate` from [[fe]]; assemble `PREP_context.md` (see *Expected
  outputs*). Keep observed facts distinct from inferences. **Self-check before writing `PREP_context.md`** (see
  *Expected outputs*): (1) **both** tracks' `columns[]` entries expose all seven keys incl. `dtype`, built by **one
  shared serialization routine** (never per-track); (2) §2 is rendered from §1 and every value matches; (3) each
  `target_candidate` equals the flag inherited from FE. If any check fails, fix and re-emit — never hand off a
  self-contradictory context file. **Mechanism A (binding)** applies here too: run the skill's canonical
  `prep-skill/scripts/emit_prep_context.py` **verbatim** (it logs its `script_provenance` and
  self-checks before writing); do not re-implement the emitter. **A single-track deploy is the normal
  pruned case, NOT an anomaly:** the absent track's findings file does not exist — invoke the canonical
  emitter **omitting that track's `--sto-findings`/`--ttr-findings` flag**; the emitter narrows its
  tracks to those present in `FE_context.md` natively. Hand-rolling a "single-track variant" of the
  emitter is exactly the Mechanism A violation the gate's `script_provenance` check fails.

## Binding rules

PREP **does not re-bind**: it consumes the role map (R1–R10) from `FE_context.md`. The only roles it
*actively uses* are **R1** (join-key) and **R5** (temporal) — the two universally-required roles — and
**R7** (the `target_candidate` KPIs, passed through raw). Everything else is handled **by name / family**
(the `na_kind` taxonomy). Names in parentheses are *illustrative examples only*.

> **How the role map reaches the workers.** The **DP Manager** reads it from `FE_context.md` to build the
> plan; each **worker** then receives it via the plan's `binding` field (orchestrator-passed, [[CLAUDE]]
> §9), so `prep-sto`/`prep-ttr` resolve R1/R5/R7 **from the plan binding**, **not** by re-opening
> `FE_context.md` for roles. (The only worker that opens `FE_context.md` is `prep-summary`, and only for the
> FE-split `row_count` + the `target_candidate` flags — see *Procedure* step 3.) Same convention as
> [[eda.methodology]] / [[fe.methodology]].

- **Universally-required roles (R1, R5)** — a row broken in either is unusable by any model → dropped
  (*Procedure* step 2c). (e.g. `filename` = R1, `post_creation_datetime` = R5.)
- **R7 KPIs (two sub-roles, passed through raw)** — `target_candidate = true` on the **`R7-engagement` /
  `R7-conversion`** KPIs (the rate **numerators** flagged by [[fe]]; e.g. `total_clicks`, `likes`,
  `comments`); the **`R7-awareness`** KPI (the **denominator**; e.g. `reach`) is R7 but **not** a
  `target_candidate`. All R7 KPIs (both ends) are **passed through raw**, never scaled/encoded/imputed; PREP
  does **not** define or compute the target. The **R7 sub-role is preserved** in the `role_map` for [[model]].
- **All other columns** — typed for NA by **family / name** per the taxonomy; **structural** NaN preserved,
  **genuine** NaN kept + labelled. A column **not** in the taxonomy → default **`genuine`**, logged.
- If `FE_context.md` cannot be read (role map / `target_candidate` unavailable), or R1/R5 cannot be
  resolved → **fail-and-diagnose**.
- Every NA-typing default applied to an uncatalogued column, every domain-validity coercion, and every
  dropped-row reason is recorded in the [[decision-log]].

## Expected outputs

Two filtered datasets (one per track) and a PREP context file. The context file is the sole **knowledge**
input handed to [[model]]; the two parquet are the **data** artifacts it points to.

**Format & paths** ([[data-folder]], [[CLAUDE]] §10):
- `pipeline-data/output/data/stories_prep.parquet` — STO filtered.
- `pipeline-data/output/data/reels_tiktok_prep.parquet` — TT-R filtered.
- `pipeline-data/output/findings/PREP_context.md` — the handoff context file (assembled by `prep-summary`):
  markdown with a YAML frontmatter header and the **fixed section structure** below, so [[model]] parses it
  deterministically.

**Frontmatter (YAML):**

```yaml
block: PREP
status: OK              # mirrors the plan-contract status
generated_for: MODEL
tracks: [STO, TT-R]
artifacts:
  - pipeline-data/output/data/stories_prep.parquet
  - pipeline-data/output/data/reels_tiktok_prep.parquet
```

**Fixed sections** (stable headings, in this order):

1. `## 1. Column inventory per track` — every column of the filtered dataset; **must contain the
   machine-readable block below.**
2. `## 2. NA contract` — per-column `na_kind` (structural / genuine) + `na_fill` (the sentinel applied to
   structural columns) + missing counts; structural NaN **resolved via sentinel**, genuine NaN **left
   labelled** for MODEL. **Rendered FROM the §1 machine-readable block** (filter its entries to those carrying
   NaN / a non-`none` contract) — do **not** re-state `na_kind` / `na_fill` / `n_missing` independently: every
   value here must match §1 **exactly** (the gate's `section2_prose_table_internal_consistency` check compares
   the two and fails on any divergence).
3. `## 3. Duplicates & row reconciliation` — duplicates removed, universally-broken rows dropped (with
   reason), and the per-track reconciliation against the [[fe]] split.
4. `## 4. Forward-pointers to MODEL` — the prep-specialist contract: **what MODEL must do in CV** (**resolve**
   the remaining **genuine** NaN train-only — **impute *or* complete-case drop**, the per-model choice; the
   current tree family of [[model]] uses **complete-case drop** for numeric + `'missing'` level for
   categorical; **re-map the structural sentinel** only if the model needs it — e.g. a non-tree family;
   encode categoricals; scale numerics; outlier policy; target definition + transformation) — **descriptions
   only**, no fitted decisions here.
5. `## 5. Anomalies / notes`.

**Machine-readable block** — inside section 1, a fenced `yaml` block so [[model]] parses it without prose
heuristics:

```yaml
role_map:                              # full column → role map (inherited from FE, pass-through); R7 carries its sub-role
  <col>: <R-role or feature family>    # e.g. filename: R1, reach: R7-awareness, likes: R7-engagement, total_clicks: R7-conversion
tracks_detail:
  STO:
    path: pipeline-data/output/data/stories_prep.parquet
    row_count: <int>                 # == FE-split STO row_count − rows_dropped
    rows_dropped: {duplicates: <int>, broken_universal: <int>}    # R1/R5 missing/unparsable
    columns:
      - {name: <col>, dtype: <string>, role: <R-role or feature family>,
         na_kind: structural|genuine|none, na_fill: <sentinel value | "missing" | none>,
         n_missing: <int>, target_candidate: <bool>}
  TT-R:
    path: pipeline-data/output/data/reels_tiktok_prep.parquet
    row_count: <int>                 # == FE-split TT-R row_count − rows_dropped
    rows_dropped: {duplicates: <int>, broken_universal: <int>}
    columns:
      - {name: <col>, dtype: <string>, role: <R-role or feature family>,
         na_kind: structural|genuine|none, na_fill: <sentinel value | "missing" | none>,
         n_missing: <int>, target_candidate: <bool>}
```

**Both tracks carry the identical key set.** Every entry in `tracks_detail.{STO,TT-R}.columns[]` — for **both**
tracks — must expose the **full key set** `{name, dtype, role, na_kind, na_fill, n_missing, target_candidate}`,
built by the **same serialization routine** so the two tracks cannot diverge. A track whose entries omit `dtype`
(or any key) is the exact defect the gate's `machine_readable_tracks_detail_keys_*` check rejects; take `dtype`
from the column itself (`str(df[col].dtype)`).

**Single source of truth.** The machine-readable block inside `PREP_context.md` §1 is the **authoritative
column/NA contract read by [[model]]**; the two `*_prep.parquet` are the **authoritative data** they point
to. The per-track findings (`PREP_{sto,ttr}_findings.md`) are **transient** inter-worker handoffs, folded
into `PREP_context.md` by `prep-summary` (the terminal fan-in); they are not a second source. **No
duplicated tables or artifacts in the wiki** — knowledge pages link to `output/`. The context file contains
*descriptions*, not copied data; observed facts are kept distinct from inferences.

## Validation gate

Deterministic checks ([[validation-gates]]) to pass before handoff to [[model]] — an **orchestrator
step, not a worker**:

- **NA contract complete:** **every** column carrying NaN has a declared `na_kind` (`structural | genuine`)
  in `PREP_context.md` — **no untyped NaN**. Structural NaN are **resolved in place with a documented
  sentinel** (`na_fill`, a fixed constant — **not** a data-fit impute) and **no structural NaN remains** in
  the parquet; genuine NaN remain labelled (no row drop).
- **Sentinel separable (out-of-range):** for every column with `na_kind: structural`, a numeric `na_fill`,
  and `n_missing > 0`, on the resolved parquet the sentinel must be a **strict extremum carried only by the
  resolved rows** — `na_fill == col.min()` (or `col.max()`) **and** the count of rows where `col == na_fill`
  equals that column's `n_missing`. This enforces "a value below (or above) the column's observed range" so a
  tree isolates *missing* cleanly, and **fails** a sentinel that collides with a legal value (e.g. a blanket
  `-1` on `mood_score ∈ [−1,1]`). For categorical structural columns, the sentinel category (`'missing'`)
  must **not** appear among the genuine observed levels.
- **Row drops are bounded:** the only rows removed are **exact duplicates** and **universally-broken** rows
  (R1/R5); genuine NaN on feature/target columns **did not** cause row drops.
- **Script provenance (Mechanism A):** `decision_log_PREP.jsonl` carries, for **each present track**, a
  `script_provenance` entry whose `script_sha256` equals the sha256 (e.g. `shasum -a 256`) of the skill's
  canonical `prep-skill/scripts/prep_track.py`, **plus** one from `prep-summary` matching
  `scripts/emit_prep_context.py`. A missing or mismatched provenance means non-canonical code produced the
  artifacts → **fail** (this check kills the "worker re-implements the deterministic script" bug class).
- **Coercion sanity (mass-coercion tripwire):** every coercion recorded under `d_domain_validity` affects
  **≤ 20% of the column's non-null values** and only columns named by the **declared** rules; a rule that
  would wipe a column must have aborted upstream (fail-and-diagnose), so any mass coercion appearing in
  the log or any silent near-total NaN-ing of a previously-populated column is a **fail**.
- **Row reconciliation:** per **present** track, `prep_row_count + rows_dropped == FE-split row_count`;
  **each present track non-empty**.
  > [!info] Single-track deploys (decision 2026-06-10 — see [[eda.methodology]])
  > PREP operates on the tracks **present in `FE_context.md`**; for an absent track the manager prunes
  > its `prep-*` worker via `skip`, and every check here applies to the present tracks only.
- **Targets raw:** every `target_candidate` column is **present and untransformed** (not scaled, not
  encoded, not imputed).
- **The present tracks' parquet exist** (`pipeline-data/output/data/stories_prep.parquet` for STO, `…/reels_tiktok_prep.parquet` for TT-R).
- **Context-file conformance** (the [[model]] handoff contract — see *Expected outputs*): `PREP_context.md`
  exists with the required YAML frontmatter; all **five fixed sections** are present, in order; the
  **machine-readable block parses** as valid YAML and contains the required keys: **`role_map`** (the
  inherited column→role map, carrying the **R7 sub-roles**) and
  `tracks_detail.{STO,TT-R}.{path,row_count,rows_dropped,columns[].{name,dtype,role,na_kind,na_fill,n_missing,target_candidate}}`.

These are deterministic pass / fail checks, distinct from any statistical diagnostics performed later in
[[model]].

> The [[orchestrator]] reaches these checks via the plan's `gate_ref` ([[CLAUDE]] §9) and applies them as a
> **control-plane step** ([[CLAUDE]] §11) — **not** as a worker.

## Block-specific deploy policy

**Fail-and-diagnose** ([[deploy-policy]]). If the input is *structurally* different — `FE_context.md` is
missing or non-conformant (the role map / `target_candidate` cannot be read), a column declared in the FE
`tracks_detail` is **absent** from the parquet, the **R1 or R5 role cannot be resolved** (so the
universally-required columns cannot even be identified), or a **track empties** after the duplicate /
universally-broken drops — **stop, isolate the breaking point, and expose why** in the [[decision-log]].
Never silently adapt, never blind-retry. **Not** a structural break — handled normally, not failed: a
**slimmer feature set** (fewer heavy columns) or a column with **many genuine NaN** — these are **labelled**
(`na_kind`), not failed; their resolution is MODEL's. [[adaptive-binding]] (inherited from
[[data]]/[[eda]]/[[fe]]) handles column-*name* differences; this policy governs the *exceptional* case
where a required input is missing or a step fails.

## What to log

Record in the [[decision-log]] (`decision_log_PREP.jsonl` — the **runtime** decision log, distinct from the vault's `log.md`):

- The **`script_provenance`** of every canonical skill script executed (absolute path + sha256) — what
  the gate's provenance check verifies.
- The **duplicate count** removed and the **universally-broken rows** dropped, **with reason** (R1 vs R5),
  per track.
- The **domain-validity coercions** (which values, in which columns, coerced to `NaN`-genuine).
- The **`na_kind` decision per column** — especially any column **defaulted to `genuine`** because it is
  **not in the taxonomy** (new on deploy): logged so an unknown NaN is never silently assumed "normal".
- The **structural-NaN resolution**: the **sentinel (`na_fill`) applied per structural column** (value +
  why it is out-of-range for that column).
- The **`target_candidate` set propagated** from [[fe]] (passed through raw).
- The **per-track row-count reconciliation** against the FE split.
- The **forward-pointers handed to [[model]]** (impute / encode / scale / outlier / target definition) —
  recorded as **deferred**, not implemented.
- Any **fail-and-diagnose** trigger and any fallback applied (e.g. a worker pruned via `skip`).
