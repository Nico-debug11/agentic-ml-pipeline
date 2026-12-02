---
type: methodology
title: eda.methodology — EDA
tags: [pipeline/methodology, pipeline/eda]
status: in-progress
updated: 2026-06-08
---

# `eda.methodology.md` — block [[eda]]

> Operational recipe read by the **EDA Manager**. Structure: [[_template-methodology]].
> Written in English by explicit project convention. **Replicate the methodology, not the
> values** — distilled from the manual EDA notebooks; dataset-specific categories/columns appear only as
> *labelled examples* and must never be hard-coded as fixed. EDA **consumes** the role-annotated
> schema produced by [[data]] and does not re-recognize it ([[adaptive-binding]]).

## Block objective

Second block of the pipeline. Consume the DATA context file (the role-annotated schema) **without
re-recognizing or re-binding**, load the data, apply **light column-name standardization** (for
understanding only — real cleaning is [[prep]]), run **exploratory analysis** over both the tabular
data and the pre-derived video features, and **execute the split once** — per [[split-rule]], on
the **R4 content-type discriminator** — into the two tracks **STO** (stories) and **TT-R**
(reels / TikTok). From this block onward the pipeline runs on **two tracks** with different targets
and features. Emit the two split datasets, an EDA context file for [[fe]], and the plots. EDA does
**naming + exploration + split**, not real cleaning/encoding (that is [[prep]]).

## Expected inputs

Described as **roles + locations**, not as the current dataset's specific names.

1. **DATA handoff** — `pipeline-data/output/findings/DATA_context.md` ([[data.methodology]] output):
   the **role-annotated schema** (binding map R1–R10, join key, per-column dtype / availability,
   recognized split basis). EDA reads the role map from here; it **does not re-bind**.
2. **Local data folder** ([[data-folder]], paths per [[CLAUDE]] §10):
   - `pipeline-data/input/csv/<tabular_file>` — the tabular dataset, loaded per the role map.
   - `pipeline-data/input/video/` — the media corpus (referenced for the video exploration).

Roles inherited from [[data]] (see its *Binding rules*): R1 identifier / join-key, R2 creator
identity, R3 creator attributes, **R4 content-type discriminator (the split basis)**, R5 temporal,
R6 text, R7 performance KPIs (candidate targets), R8 brand / campaign attributes, R9 *optional*
pre-derived media features, R10 video corpus.

## Subagent roles

The block follows the plugin's two-tier control model — **the [[orchestrator]] spawns; the manager
plans** (see [[block-manager]]). Each worker has its own stable sub-heading below, so the
plan-contract `role_ref` ([[CLAUDE]] §9) anchors to the **individual worker** (e.g. the plan's
`role_ref` for the tabular worker is `[[eda.methodology#eda-tabular]]`), not to this section as a
whole. The *how-to* for each worker is the matching step of *Procedure (what / why / how)*.

**The DAG is structured data, not prose.** The worker dependencies are a **fixed topology** — they
do not change with the dataset (unlike the binding and the split mapping, which are inferred at
runtime). The manager therefore **copies** the **Worker DAG** below into each worker's `depends_on`
in the plan ([[CLAUDE]] §9) — it does **not** re-derive it from this text — and prunes a node only
via `skip` (a worker whose role is not applicable on the new dataset; logged in the
[[decision-log]]). The [[orchestrator]] reads parallelism and the **fan-in barrier** from those
edges (it waits for every worker in a worker's `depends_on` before spawning it).

```text
# Worker DAG — fixed topology (the EDA slice of the pipeline diagram). Copy into `depends_on`; prune only via `skip`.
eda-standard-split: []                                          # parallel — deterministic (role map only)
eda-tabular:        []                                          # parallel — explore
eda-video:          []                                          # parallel — explore
eda-plot:           [eda-standard-split, eda-tabular, eda-video] # fan-in barrier (terminal)
```

> [!warning] Contradiction with the source diagram — intentional deviation
> The original design diagram (EDA slice; not included in this repository) draws a **serial** chain:
> `EDA input agent → {Tabular EDA sub, Video EDA sub} → [Name cleanup · summary · SPLIT] → EDA plot`,
> where the split box receives the edges **from the two explorations** (split *after* the exploration).
> This methodology **deliberately diverges** on three points:
> 1. **No `eda-input` node** — loading is absorbed by the manager-planner and each worker reads
>    via the role-map (general rule for EDA/FE/PREP/MODEL/BA: see [[block-manager]]).
> 2. **Split in parallel, not in series** — `eda-standard-split` has `depends_on: []`: the split is
>    **deterministic** (it depends only on the R4 role-map inherited from [[data]], not on the results
>    of the exploration), so chaining it downstream of the explorations would be a needless
>    coupling between a deterministic step and a statistical one.
> 3. **Summary in the terminal fan-in** — the diagram puts "summary" in the split box; here
>    the assembly of the context file is folded into `eda-plot` (terminal), to keep the split
>    decoupled from the exploration.
> *Sources:* old topology = original design diagram; new = this methodology.
> The methodology is the **source of truth**; the deviation is tracked here (rule §4 of [[CLAUDE]]).

### EDA Manager

Planner subagent. Spawned by the [[orchestrator]]. Reads this `eda.methodology.md` and the upstream
`DATA_context.md` (the role map); performs a *schema-level inspection* (which R4 levels are present,
which KPI roles are available, the video folder) to decide the plan, the **split mapping** (R4 levels
→ tracks) and the **`depends_on` edges**; then **returns a structured PLAN — it spawns nothing.** The
plan is the canonical object defined once in the **plan contract** ([[CLAUDE]] §9). The
[[orchestrator]] then spawns the workers according to the plan.
*How-to:* [[eda.methodology#Procedure (what / why / how)|Procedure]] step 1.

### eda-standard-split

Standardize names + **execute the split** — a **deterministic** step: it depends only on the role map
and the dataset, **not** on the exploration, so it runs **in parallel** with the explorers. Applies
**light name standardization** (a renaming map, for understanding only), consolidates the temporal
role, derives a platform flag, and **executes the split** once on R4 ([[split-rule]]) → writes the
two track datasets `stories.parquet` and `reels_tiktok.parquet`. It **also writes the standardization
artifact** — the renaming map (old→new) **and the complete post-standardization `role_map`** (every
standardized column → its inherited role, including the consolidated datetime as R5) — to
`pipeline-data/output/findings/EDA_standardization.yaml` (**transient**): the explicit, **self-contained**
handoff `eda-plot` reads and **copies through** as the EDA `role_map`, **without re-binding and without
re-reading `DATA_context.md`** (a separate worker process cannot receive it in memory, and the datetime
consolidation / platform flag are **not** pure string transforms, so the map is not re-derivable from the
parquet alone). It does **not** summarize the findings — that is folded in at the fan-in (`eda-plot`).
*How-to:* [[eda.methodology#Procedure (what / why / how)|Procedure]] step 2.

### eda-tabular

Tabular exploration. Reads the dataset **by role** (resolving roles from the **plan's `binding`**,
orchestrator-passed — [[CLAUDE]] §9; no dependency on the standardized output); produces distributions, summary statistics, categorical
breakdowns, correlations, relationships — read **by content type and by
platform**, the conceptual two-track view. Writes a **transient** findings artifact
(`pipeline-data/output/findings/EDA_tabular_findings.md`) consumed by the fan-in.
*How-to:* [[eda.methodology#Procedure (what / why / how)|Procedure]] step 3.

### eda-video

Video exploration. Explores the pre-derived media / aesthetic features (R9) and the corpus (R10):
their distributions and relation to the KPI roles; characterizes missingness in the media features.
Writes a **transient** findings artifact (`pipeline-data/output/findings/EDA_video_findings.md`)
consumed by the fan-in.
*How-to:* [[eda.methodology#Procedure (what / why / how)|Procedure]] step 4.

### eda-plot

**Terminal fan-in** (`depends_on: [eda-standard-split, eda-tabular, eda-video]`). Produces the
exploratory plots **per track** (distributions, correlation heatmap, boxplots by content type /
platform, scatter relationships), saved as files under `pipeline-data/output/plots/`,
**and** assembles the **EDA context file** for [[fe]] — folding in the two transient findings
artifacts, the split / track information, the plot index, and the **role_map** — **copied pass-through
from `EDA_standardization.yaml`** (the complete post-standardization role_map written by
`eda-standard-split`); `eda-plot` does **not** re-read `DATA_context.md` for roles and does **not**
re-infer any role (EDA does not re-bind). This is the block's **terminal node**: its outputs cross the
gate to [[fe]].
*How-to:* [[eda.methodology#Procedure (what / why / how)|Procedure]] step 5.

The **model per worker is part of the plan** — assigned to the capability the role needs — not fixed
here.

## Block playbook

The choreography is the EDA-specific instance of the [[block-manager]] contract. Order is
carried by the plan's `depends_on` edges ([[CLAUDE]] §9) — copied from the **Worker DAG** in *Subagent
roles* — not by this prose; the steps below mirror those edges.

1. **Orchestrator → spawns the EDA Manager.** ([[orchestrator]])
2. **Manager plans.** Reads `eda.methodology` + the upstream `DATA_context.md` role map + inspects
   the inputs → returns the structured plan: worker specs, split mapping, and the **`depends_on`
   edges** (the DAG). See the plan contract, [[CLAUDE]] §9. It does **not** spawn and does **not**
   execute.
3. **Orchestrator → spawns three workers in parallel (fan-out, all `depends_on: []`):**
   - `eda-standard-split` — standardizes names + **executes the split** on R4 →
     `pipeline-data/output/data/stories.parquet` + `…/reels_tiktok.parquet` **+ the standardization
     artifact `pipeline-data/output/findings/EDA_standardization.yaml`** (the full post-standardization
     role_map; deterministic, needs only the role map + dataset).
   - `eda-tabular` — explores the data by role → transient `EDA_tabular_findings.md`.
   - `eda-video` — explores the media features → transient `EDA_video_findings.md`.
4. **Barrier (fan-in).** The orchestrator **waits for all three** (the condition is exactly
   `eda-plot.depends_on`), then spawns `eda-plot`.
5. **`eda-plot` (terminal).** Reads the two parquet + the two transient findings **+
   `EDA_standardization.yaml`**; saves the per-track plots to `pipeline-data/output/plots/`; **assembles**
   `pipeline-data/output/findings/EDA_context.md` (folding the findings, the split / track info, the plot
   index, and the role_map copied through from `EDA_standardization.yaml`).
6. **Gate → Log → handoff → [[fe]].** The deterministic [[validation-gates|gate]] validates the
   split and the context file (see *Validation gate*); choices are recorded in the
   [[decision-log]]; the context file + two parquet are the FE inputs.

**The split is executed here, once, and propagated** ([[split-rule]]): from this block onward
**everything is ×2** — [[fe]], [[prep]], [[model]], [[business]] each operate on both tracks (STO,
TT-R) with track-specific targets and features.

## Procedure (what / why / how)

**1. EDA Manager — planning, split mapping & DAG.**
- *What:* read `DATA_context.md` (role map) + a schema-level inspection of the inputs to build the
  plan: the **split mapping** (which R4 levels → STO vs TT-R) and the **`depends_on` edges** (three
  parallel workers; `eda-plot` as the single fan-in).
- *Why:* the recipe is fixed but the data's specific categories change across datasets; planning off
  the inherited role map avoids re-recognition and keeps deploy reconfiguration-free
  ([[adaptive-binding]]). Encoding the order as `depends_on` makes parallelism and the fan-in barrier
  deterministic, not inferred from prose.
- *How:* read the role map; enumerate the distinct R4 levels and map ephemeral story-type → STO,
  feed-video types → TT-R; confirm a KPI role exists for each track; set `depends_on` (the three
  workers `[]`; `eda-plot` → the three); emit the plan ([[CLAUDE]] §9).

**2. eda-standard-split — standardization & split (deterministic).**
- *What:* light name standardization + temporal consolidation + platform-flag derivation + **the
  split**. It depends only on the role map + dataset — **not** on the exploration — so it runs in
  parallel with the explorers.
- *Why:* consistent, readable names make the handoff legible; the split is the single point where the
  two tracks are materialized and propagated ([[split-rule]]). The split is *deterministic*
  (role-map driven), so it must not be gated by exploratory output.
- *How:* standardize headers (strip whitespace, spaces→`_`, lowercase) into a **renaming map**;
  consolidate the date + time roles into one datetime; derive a platform flag from the channel role;
  **execute the split on R4** — story-type → STO, feed-video types → TT-R — writing
  `pipeline-data/output/data/stories.parquet` and `pipeline-data/output/data/reels_tiktok.parquet`;
  **write the standardization artifact** — the renaming map (old→new) **plus the complete
  post-standardization `role_map`** (every standardized column → its inherited role, datetime as R5) — to
  `pipeline-data/output/findings/EDA_standardization.yaml` (transient), so `eda-plot` composes the EDA
  role_map by **pass-through copy** (no re-read of `DATA_context.md`, no re-binding). This is **light**
  standardization for understanding; real cleaning, imputation, encoding and scaling are [[prep]].

**3. eda-tabular — tabular exploration.**
- *What:* understand and profile the tabular data: shape, duplicates, per-column unique counts, the
  missing-value map; distributions of the numeric roles; summary statistics; categorical breakdowns;
  correlations among numeric roles; key relationships — **split-aware** (by
  content type and platform). Writes a transient findings artifact for the fan-in.
- *Why:* EDA must surface the structure, skew, and relationships that inform FE / modeling, and the
  two-track differences that justify the split.
- *How:* use pandas / seaborn / matplotlib, accessing columns **by role** (resolved from the plan's
  `binding`, [[CLAUDE]] §9) so there is no dependency on the standardized output. Performance KPIs (reach, engagement) are
  **heavily right-skewed** → use **robust statistics (median)**. Compare reach /
  engagement **by content type and platform**; correlate engagement vs media features; relate
  audience size (R3) to reach (R7). Characterize the
  **missing-value semantics** (e.g. engagement-count / caption / permalink roles absent for the story
  track; the click metric absent for the feed-video track) — *describe*, do not impute (that is
  [[prep]]). Emit `pipeline-data/output/findings/EDA_tabular_findings.md` (transient).

**4. eda-video — video / media-feature exploration.**
- *What:* explore the pre-derived media features (R9) and the corpus (R10): distributions and their
  relation to the KPI roles; missingness of the face-related features. Writes a transient findings
  artifact for the fan-in.
- *Why:* media features feed [[fe]] / [[model]]; their shape and coverage must be known up front.
- *How:* profile each media feature's distribution; relate them to reach / engagement; note where a
  media feature is missing (e.g. a face-position feature absent when no face is detected) as a
  **candidate FE idea** (a presence flag) **deferred to [[fe]]** — not computed authoritatively here.
  Emit `pipeline-data/output/findings/EDA_video_findings.md` (transient).

**5. eda-plot — plots + context file (terminal fan-in).**
- *What:* fan-in the split outputs and the two transient findings; produce the per-track plots **and**
  assemble the EDA context file for FE.
- *Why:* the block's terminal node produces its durable artifacts (the plots) and the single
  self-contained, parsable handoff FE depends on; folding the findings here (instead of in the
  deterministic split worker) keeps the split decoupled from the exploration.
- *How:* read the two parquet + `EDA_tabular_findings.md` + `EDA_video_findings.md` +
  `EDA_standardization.yaml`; produce distributions, correlation heatmap,
  boxplots by content type / platform, audience-vs-reach scatter — saved to
  `pipeline-data/output/plots/` (do not embed images in the wiki); then assemble `EDA_context.md` (see
  *Expected outputs*), folding the findings, the split / track block, the plot index, and the **role_map** —
  obtained by **pass-through copy** of the complete post-standardization role_map that
  `eda-standard-split` wrote to `EDA_standardization.yaml` (so `eda-plot` does **not** re-read
  `DATA_context.md` for roles and **no role is re-inferred** — EDA does not re-bind). Keep observed facts
  distinct from inferences.

## Binding rules

EDA **does not re-bind**: it consumes the role map (R1–R10) from `DATA_context.md`. The only mappings
EDA applies are the **split rule** and **light name standardization**. Names in parentheses are
*illustrative examples only*, never fixed.

> **How the role map reaches the workers.** The **EDA Manager** reads it from `DATA_context.md` to build
> the plan; each **worker** then receives it via the plan's `binding` field (orchestrator-passed,
> [[CLAUDE]] §9), so the explorers and `eda-standard-split` resolve roles **from the plan binding**, not
> by re-opening `DATA_context.md`. (`eda-plot` builds the post-standardization role_map by pass-through
> copy of `EDA_standardization.yaml` — see its sub-section.) Same convention as [[data.methodology]] /
> [[fe.methodology]].

- **Split rule (R4 → tracks)** — map the content-type discriminator's categories to the two tracks
  ([[split-rule]]): ephemeral story-type → **STO**; feed-video types → **TT-R**.
  *Illustrative:* `story` → STO; `reel`, `tiktok` → TT-R. The split is
  justified by **differential KPI availability**: STO carries reach + the click metric; TT-R carries
  reach + engagement counts + caption. **Each track must expose an `R7-awareness` denominator *and* at least
  one `R7-engagement`/`R7-conversion` numerator** (the rate's two ends — the R7 sub-roles are inherited
  pass-through from DATA, not re-inferred).
- **Name standardization (old → new)** — a deterministic renaming map for legibility: strip
  whitespace, spaces → `_`, lowercase. *Illustrative:* `Content Type` → `content_type`,
  `Total Clicks` → `total_clicks`. This is naming only — no value changes, no imputation.
- **Derived helpers (light, for exploration)** — consolidate the temporal role (date + time → one
  datetime) and derive a platform flag from the channel role (e.g. instagram vs tiktok). These aid
  understanding; authoritative feature construction is [[fe]].
- If R4 is absent or has categories that cannot be mapped to the two tracks, the split cannot be
  executed → **fail-and-diagnose**.
- Every mapping (split rule, renaming map) is recorded in the [[decision-log]].

## Expected outputs

Two split datasets, an EDA context file, and the plots. The context file is the sole **knowledge**
input handed to [[fe]]; the parquet are the **data** artifacts it points to.

**Format & paths** ([[data-folder]], [[CLAUDE]] §10):
- `pipeline-data/output/data/stories.parquet` — the **STO** track.
- `pipeline-data/output/data/reels_tiktok.parquet` — the **TT-R** track.
- `pipeline-data/output/plots/` — the saved exploratory plots. Charts carry the shared visual
  identity (the same design tokens as the BA dashboard — single-source theme) with reader-grade
  defaults: human titles, compact axis numbers, per-track colors, annotated medians, and a
  deterministic log-scale rule for heavy-tailed measures (noted on the chart).
- `pipeline-data/output/findings/eda_overview.html` — an **additive** self-contained themed companion
  (every chart, track variants side by side, assembled from the plot manifest; added 2026-06-10). It
  carries **optional logos** (none ship with the repository) and **embeds the agents' written
  interpretations verbatim** (`EDA_observations.md`, `EDA_tabular_findings.md`,
  `EDA_video_findings.md`) in an *Agent interpretations* section, so the reading that guided the later
  phases travels with the charts. Its absence is not a gate failure; the PNG + manifest contract is
  unchanged.
- `pipeline-data/output/findings/EDA_context.md` — the handoff context file (assembled by `eda-plot`,
  the terminal fan-in): markdown with a YAML frontmatter header and the **fixed section structure**
  below, so [[fe]] parses it deterministically.

**Frontmatter (YAML):**

```yaml
block: EDA
status: OK              # mirrors the plan-contract status
generated_for: FE
tracks: [STO, TT-R]
artifacts:
  - pipeline-data/output/data/stories.parquet
  - pipeline-data/output/data/reels_tiktok.parquet
  - pipeline-data/output/plots/
```

**Fixed sections** (stable headings, in this order):

1. `## 1. Split & tracks` — the executed split; **must contain the machine-readable block below.**
2. `## 2. Standardization` — the renaming map, temporal consolidation, platform flag, and the
   characterized missing-value semantics (deferred to [[prep]]).
3. `## 3. Tabular exploration` — distributions, summary statistics, categorical breakdowns,
   correlations, relationships (per track).
4. `## 4. Video exploration` — media-feature distributions and their relation to the KPI roles.
5. `## 5. Plots & observations` — index of saved plot paths + preliminary observations and candidate
   FE ideas (deferred to [[fe]]) + anomalies.

**Machine-readable block** — inside section 1, a fenced `yaml` block carrying the role map, the split
and the two tracks, so [[fe]] parses it without prose heuristics:

```yaml
role_map:                                  # inherited from DATA, keys post-standardization (R7 sub-roles preserved)
  <standardized_col>: <role>               # e.g. filename: R1, creator_name: R2, reach: R7-awareness, likes: R7-engagement, ...
split:
  rule: R4 content-type discriminator     # see [[split-rule]]
  executed: true
  r4_levels_to_track:                      # { content-type level: STO | TT-R }
    <level>: <STO|TT-R>
input_row_count: <int>                     # must equal STO.row_count + TT-R.row_count
tracks:
  STO:
    path: pipeline-data/output/data/stories.parquet
    row_count: <int>
    columns: [<col>, ...]
    kpi_roles_available: [<R7 sub-role>, ...]  # R7 sub-roles present (≥1 awareness + ≥1 engagement/conversion)
  TT-R:
    path: pipeline-data/output/data/reels_tiktok.parquet
    row_count: <int>
    columns: [<col>, ...]
    kpi_roles_available: [<R7 role>, ...]
name_standardization:                      # { original_name: standardized_name }
  <old>: <new>
```

**Single source of truth.** The machine-readable block inside `EDA_context.md` §1 is the
**authoritative split/track description read by [[fe]]**; the two `*.parquet` are the **authoritative
data** they point to; the plots are **files** referenced by path. The intermediate worker outputs —
the explorers' findings (`EDA_tabular_findings.md`, `EDA_video_findings.md`) and the standardization
map (`EDA_standardization.yaml`) — are **transient** inter-worker handoffs, folded into `EDA_context.md`
by `eda-plot` (the terminal fan-in); they are not a second source.
**No duplicated tables or artifacts in the wiki** — knowledge pages link to `output/`. The context
file contains *descriptions*, not copied data; observed facts are kept distinct from inferences.

## Validation gate

Deterministic checks ([[validation-gates]]) to pass before handoff to [[fe]]:

- **Split correctness:** the sum of the **present** tracks' `row_count` `== input_row_count`; **each
  present track non-empty**; no row duplicated across tracks.
  > [!info] Single-track deploys are legitimate (decision 2026-06-10)
  > The tracks are those **present in the R4 levels**. A deploy whose content is all feed-video (e.g.
  > TikTok + Reels only — no Stories) produces **one** track: the **absent track is a logged
  > condition** (`track_absent_on_deploy` in the [[decision-log]]), **not** a failure; its parquet is
  > not written, its downstream workers are **pruned via the plan's `skip`**, and every per-track
  > check (here and in [[fe]]/[[prep]]) applies to the **present tracks only**. Only a split where
  > **no** track has rows is a structural break.
- **R4 mapping complete:** every R4 level present in the data is mapped to exactly one track.
- **Expected columns per track:** the per-track KPI availability holds — each track exposes an
  **`R7-awareness` denominator** *and* **≥ 1 `R7-engagement`/`R7-conversion` numerator** (the rate's two ends,
  so [[model]]'s target is formable; catch-early, not deferred to MODEL); the track-specific roles are
  consistent with the inherited role map.
- **The present tracks' parquet exist** (`pipeline-data/output/data/stories.parquet` for STO,
  `…/reels_tiktok.parquet` for TT-R — only those of tracks present on this deploy).
- **Context-file conformance** (the [[fe]] handoff contract — see *Expected outputs*): `EDA_context.md`
  exists at `pipeline-data/output/findings/EDA_context.md` with the required YAML frontmatter; all
  **five fixed sections** are present, in order; the **machine-readable block parses** as valid YAML
  and contains the required keys (`role_map` with at least the required roles
  R1/R2/R4/R5/R8 (incl. the brand-identity **and** sector/industry sub-attributes)/≥1 R7,
  `split.executed`, `split.r4_levels_to_track`, `input_row_count`,
  `tracks.STO.{path,row_count,columns}`, `tracks.TT-R.{path,row_count,columns}`).

These are deterministic pass / fail checks, distinct from any statistical diagnostics performed later.

> The [[orchestrator]] reaches these checks via the plan's `gate_ref` ([[CLAUDE]] §9) and applies them as a
> **control-plane step** ([[CLAUDE]] §11) — **not** as a worker.

## Block-specific deploy policy

**Fail-and-diagnose** ([[deploy-policy]]). If the input is *structurally* different — `DATA_context.md`
is missing or non-conformant (the role map cannot be read), R4 is absent or has categories that
cannot be mapped to the two tracks, the split row counts do not reconcile with the input, or no track
is present (an absent track alone is a logged condition, see the gate above) — **stop, isolate the breaking point, and expose why** in the [[decision-log]]. Never
silently adapt, never blind-retry. [[adaptive-binding]] (inherited from [[data]]) handles
column-*name* differences; this policy governs the *exceptional* case where the split (or a step)
fails. Distinguish the *type* of difference in the diagnosis, but the response is always the same:
stop + explain.

## What to log

Record in the [[decision-log]] (`decision_log_EDA.jsonl`):

- The **split rule applied** (R4 levels → STO / TT-R) and the **per-track row counts** (with the
  reconciliation against the input row count).
- The **name-standardization map** (original → standardized), the temporal consolidation, and the
  platform-flag derivation.
- The **characterized missing-value semantics** deferred to [[prep]] (which roles are track-specific).
- The **plot index** (saved paths) and any **candidate FE idea** deferred to [[fe]].
- Any **anomaly** that triggered fail-and-diagnose, and any fallback applied.
