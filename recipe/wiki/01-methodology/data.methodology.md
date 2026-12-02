---
type: methodology
title: data.methodology — DATA
tags: [pipeline/methodology, pipeline/data]
status: in-progress
updated: 2026-06-11
---

# `data.methodology.md` — block [[data]]

> Operational recipe read by the **DATA Manager**. Structure: [[_template-methodology]].
> Written in English by explicit project convention. **Replicate the methodology, not the
> values** — everything below describes column *roles* and binding heuristics; dataset-specific column
> names appear only as *labelled examples* and must never be hard-coded as fixed ([[adaptive-binding]]).

## Block objective

First block of the pipeline. Ingest the three raw inputs — the knowledge-base context (Obsidian),
the tabular dataset, and the video corpus (local data folder) — recognize the tabular schema, bind
its columns to the expected **roles**, inventory the video assets and their linkage to the table,
and emit a single **context file** that hands [[eda]] a faithful, validated description of *what the
data is*. The DATA block **does not transform, clean, or split** the data: it loads, recognizes,
binds, and validates.

## Expected inputs

Described as **roles + locations**, not as the current dataset's specific names.

Two stores feed the block:

1. **Knowledge base (Obsidian).** Domain and business context: influencer-marketing and market
   context, glossary, audience/brand framing. **Excludes the methodology md** — those are read by
   managers, not by data workers. Source for the domain digest.
2. **Local data folder** ([[data-folder]], swappable in deploy):
   - `pipeline-data/input/csv/` — one tabular file, one row per published sponsored content.
     *Illustrative:* `dataset.xlsx` / `.csv`, a single sheet.
   - `pipeline-data/input/video/` — media assets in `.mp4`, each named by its content identifier.

Expected tabular **roles** (the binding target — see *Binding rules*): record identifier /
join-key, creator identity, creator attributes, content-type discriminator (split basis), temporal
stamp, textual content, performance KPIs (candidate targets), brand / campaign attributes, and
*optional* pre-derived media features.

## Subagent roles

The block follows the plugin's two-tier control model — **the [[orchestrator]] spawns; the manager
plans** (refined design, 2026-06-04). Each worker has its own stable sub-heading below, so the
plan-contract `role_ref` ([[CLAUDE]] §9) anchors to the **individual worker**, not to this section
as a whole. The *how-to* for each worker is the matching step of *Procedure (what / why / how)*.

**The DAG is structured data, not prose.** The worker dependencies are a **fixed topology** — they
do not change with the dataset (unlike the binding, which is inferred at runtime). The manager
**copies** the **Worker DAG** below into each worker's `depends_on` in the plan ([[CLAUDE]] §9) — it
does **not** re-derive it — and prunes a node only via `skip` (logged in the [[decision-log]]). The
[[orchestrator]] reads parallelism and the **fan-in barrier** from those edges.

```text
# Worker DAG — fixed topology (the DATA slice of the pipeline diagram). Copy into `depends_on`; prune only via `skip`.
data-1:  []                          # parallel — Obsidian context digest
data-2:  []                          # parallel — tabular recognition & binding
data-3:  []                          # parallel — video inventory & linkage
summary: [data-1, data-2, data-3]    # fan-in barrier (terminal → DATA_context.md)
```

### DATA Manager

Planner subagent. Spawned by the [[orchestrator]]. Reads this `data.methodology.md`; performs a
*schema-level inspection* of the real inputs (table header, dtypes, a few sample rows, the distinct
values of the candidate content-type column, the video folder listing) to decide the
[[adaptive-binding]]; then **returns a structured PLAN — it spawns nothing.** The plan is the
canonical object defined once in the **plan contract** ([[CLAUDE]] §9): it lists the worker specs
and carries the **binding map** (column → role) the manager inferred. The [[orchestrator]] then
spawns the workers according to the plan.
*How-to:* [[data.methodology#Procedure (what / why / how)|Procedure]] step 1.

### data-1

Obsidian context digest. Reads the knowledge-base context **excluding the methodology md**; distills
the domain digest.
*How-to:* [[data.methodology#Procedure (what / why / how)|Procedure]] step 2.

### data-2

Tabular recognition & binding. Reads the tabular file; applies the binding map from the plan;
produces the recognized schema + role map + detected schema/typing anomalies.
*How-to:* [[data.methodology#Procedure (what / why / how)|Procedure]] step 3.

### data-3

Video inventory & linkage. Inventories the `.mp4` corpus; computes its linkage to the table via the
join-key role (coverage, orphans, missing).
*How-to:* [[data.methodology#Procedure (what / why / how)|Procedure]] step 4.

### summary

Context file (fan-in). Receives the three outputs and assembles the **context file** for [[eda]].
*How-to:* [[data.methodology#Procedure (what / why / how)|Procedure]] step 5.

The **model per worker is part of the plan** — assigned to the capability the role needs — not fixed
here.

## Block playbook

The choreography is the DATA-specific instance of the [[block-manager]] contract. Order
follows the **Worker DAG** in *Subagent roles* (copied into the plan's `depends_on`); the steps
below mirror those edges.

1. **Orchestrator → spawns the DATA Manager.** ([[orchestrator]])
2. **Manager plans.** Reads `data.methodology` + inspects the real inputs for binding → returns the
   structured plan (worker specs + binding map — see the plan contract, [[CLAUDE]] §9). It does
   **not** spawn and does **not** execute.
3. **Orchestrator → spawns the workers per the plan, in parallel (fan-out):** `data-1` (Obsidian
   context), `data-2` (tabular), `data-3` (video).
4. **Fan-in → summary.** Once the three return, the orchestrator spawns the summary worker, which
   assembles the context file. Handoff: the three workers' outputs → summary.
5. **Gate.** The deterministic [[validation-gates|gate]] validates the context file before
   handoff (see *Validation gate*).
6. **Log.** The binding map and the choices are recorded in the [[decision-log]].
7. **Handoff → [[eda]].** The context file is the EDA input.

DATA is **single-track**: there is no STO / TT-R split here. The block only *recognizes and
documents* the split basis — the content-type discriminator and the differential KPI availability
across content types. The actual partition is executed **once** in [[eda]] and propagated downstream
([[split-rule]]).

## Procedure (what / why / how)

**1. Manager binding inspection.**
- *What:* a lightweight, schema-level read of the inputs to build the binding map and the plan.
- *Why:* the recipe is fixed but column names change across datasets; binding is what makes
  deploy-without-reconfiguration possible ([[adaptive-binding]]).
- *How:* read the table header, dtypes, a few sample rows, the distinct values of the candidate
  content-type column, and list the video folder; map each column to a role; flag unmapped columns
  and any unbindable required role.

**2. Data agent 1 — domain context digest.**
- *What:* distill the Obsidian knowledge base (excl. methodology md) into a compact context digest.
- *Why:* EDA and downstream reasoning need the business framing — what *success* means along the
  IM funnel (awareness / engagement / conversion) and the brand/audience context — not raw market
  reports.
- *How:* read the context pages; summarize the domain framing, KPI semantics, and the glossary terms
  relevant to the data; keep it source-grounded and concise.

**3. Data agent 2 — tabular recognition & binding.**
- *What:* read the full table; apply the binding map; produce the recognized schema with the role of
  every column, the row count, key uniqueness, and detected typing / availability anomalies.
- *Why:* a faithful, role-annotated schema is the contract EDA depends on.
- *How:* load the file; verify the join-key role is unique; record per-column dtype and non-null
  counts; note columns whose availability depends on the content type (a *track signal*, not an
  error); flag mixed-type columns for [[prep]] (recognize, do not fix).

**4. Data agent 3 — video inventory & linkage.**
- *What:* enumerate the `.mp4` corpus and compute its referential relationship to the table via the
  join-key role.
- *Why:* the video corpus is an input to later media feature engineering; its coverage and
  mismatches must be known up front.
- *How:* list the media files; derive their identifiers; compute rows-with-video, rows-without-video,
  and orphan-videos; report the counts. Do not delete or move anything — the input is immutable.

**5. Summary agent — context file.**
- *What:* fan-in the three outputs into one context file for EDA.
- *Why:* EDA must receive a single, self-contained description.
- *How:* assemble the domain digest + the role-annotated schema + the video linkage + the detected
  anomalies + the recognized split basis (content-type role + differential KPI availability). Keep
  observed facts distinct from inferences.

## Binding rules

Map the new dataset's columns onto the expected roles. Names in parentheses are *illustrative
examples only*, never fixed.

- **R1 — Record identifier / video join-key.** One value per row, unique; matches the media
  filenames. (e.g. `filename`, `post_id`.) **Required.**
- **R2 — Creator identity.** Handle / name and/or profile URL identifying the creator account.
  (e.g. `creator_name`, `profile_url`.) **Required.**
- **R3 — Creator attributes.** Creator descriptors and audience size at posting time. Synonyms for
  the follower count vary (e.g. *audience_size* vs `followers`).
  (e.g. `creator_gender`; `followers`.)
- **R4 — Content-type / format discriminator → SPLIT basis.** The column whose categories separate
  ephemeral story-type content from feed-video content. (e.g. `content_type`: story vs reel vs
  tiktok → STO vs TT-R.) **Required;** drives [[split-rule]] (executed in [[eda]]).
- **R5 — Temporal stamp.** Posting date and/or time. (e.g. `post_datetime`, or a
  separate `post_date` + `post_time`.) **Required.**
- **R6 — Textual content.** Caption / text; availability may be track-dependent. (e.g. `caption` —
  present for feed-video, absent for stories.)
- **R7 — Performance KPIs, recorded with their sub-role.** Reach / visibility, engagement counts, and
  click / conversion signals. **The role_map records the R7 *sub-role*, not just the `R7` bucket** — so the
  awareness/exposure vs engagement/conversion distinction **survives downstream** ([[model]] needs it to bind
  the target *rate* by role, not by literal name): **`R7-awareness`** (exposure — the rate **denominator**:
  reach / impressions / views), **`R7-engagement`** (likes / comments / shares / saves) and **`R7-conversion`**
  (clicks / taps / swipe-ups) (the latter two are the rate **numerators**, later flagged `target_candidate`
  by [[fe]]). **Availability differs by content type** — this differential is itself the structural signal
  for the two tracks, *not* an error. (e.g. `reach` → `R7-awareness`, always present; `likes` / `comments` →
  `R7-engagement`, feed-video only; `total_clicks` → `R7-conversion`, stories only.) **At least one
  `R7-awareness` KPI *and* at least one `R7-engagement`/`R7-conversion` KPI are required** (a rate target
  needs both ends). *(Both-ends required because the current [[model]] registry builds rate targets; revisit
  if a future family targets a raw KPI — same coupling caveat as R8-industry.)*
- **R8 — Brand / campaign attributes.** Brand identity, **sector / industry**, brand audience size,
  brand country. (e.g. `brand_name`, `industry`, `brand_followers`, `brand_country`.) **Two sub-attributes are required:**
  **(R8-brand)** the **brand-identity** — the grouping key for [[fe]]'s story-group (STO) and the
  `brand_*_last_30d` features on both tracks; and **(R8-industry)** the **sector / industry** — the binning
  key for [[model]]'s **within-industry** target, its forced feature and its per-industry diagnostics. If
  **either** cannot be bound, a downstream block breaks (FE for R8-brand, MODEL for R8-industry), so the
  absence is caught **here** (fail-and-diagnose), **not late** — symmetric treatment of both load-bearing
  sub-roles. *(R8-industry is required because the current [[model]] registry is built on within-industry
  binning; if a future model family drops that, revisit the requirement.)*
- **R9 — Pre-derived media / aesthetic features (OPTIONAL, inline only).** Numeric features already
  computed from the media and present **inline in the tabular file**. **May be absent on a new
  dataset** — if present, bind and pass them through; if absent, do not fail. (e.g.
  `video_duration_sec`, `brightness`, `colorfulness`, `edge_density`, `motion_score`,
  `face_frame_ratio`, `first_face_position_ratio`.)
  > **Heavy-feature files** (`pipeline-data/input/csv/heavy_features/`, [[CLAUDE]] §10) are the
  > **third input type** and are NOT DATA's responsibility — they are loaded and joined by [[fe]] on
  > R1 (see [[fe.methodology]]). DATA does not read, validate, or inventory them.
- **R10 — Media asset corpus.** The `.mp4` files keyed by R1.

Heuristics & ambiguous cases:
- Bind by **semantics + dtype + value patterns**, never by exact name. (URL-shaped → profile /
  permalink; datetime → temporal; low-cardinality categorical → discriminator / sector;
  high-magnitude integer → audience size or reach.)
- A categorical with story / reel / tiktok-like levels → R4. If no such discriminator exists, the
  two-track structure cannot be established → **fail-and-diagnose**.
- Track-dependent NULLs are *expected* (R6 / R7), not anomalies.
- Synonyms: follower size, audience, fan count → R3; views / impressions / reach → **`R7-awareness`**;
  likes / comments / shares / saves → **`R7-engagement`**; taps / link-clicks / swipe-ups →
  **`R7-conversion`**. **Record the sub-role in the role_map** (not just `R7`) — downstream binds the target
  rate by it.
- Every binding decision (and every unmapped / new column) is recorded in the [[decision-log]].

## Expected outputs

A single **context file** — the sole input handed to [[eda]]. It is the `summary` worker's
`outputs` entry in the plan contract ([[CLAUDE]] §9).

**Format & path.** `pipeline-data/output/findings/DATA_context.md` (the run output workspace — [[data-folder]]):
markdown with a YAML frontmatter header and the **fixed section structure** below, so [[eda]] parses
it deterministically rather than by prose heuristics.

**Frontmatter (YAML):**

```yaml
block: DATA
status: OK              # mirrors the plan-contract status
generated_for: EDA
artifacts:              # the intermediate worker outputs folded in
  - pipeline-data/output/findings/DATA_domain_digest.md
  - pipeline-data/output/findings/DATA_schema.yaml
  - pipeline-data/output/findings/DATA_video_linkage.md
```

**Fixed sections** (stable headings, in this order — they mirror the five required contents):

1. `## 1. Domain digest` — business framing and KPI semantics from the knowledge base.
2. `## 2. Role-annotated schema` — the bound schema; **must contain the machine-readable block below.**
3. `## 3. Video inventory & linkage` — corpus size, rows-with-video, rows-without-video, orphan-videos.
4. `## 4. Recognized split basis` — the R4 discriminator and the differential KPI availability, handed
   to [[eda]] for the split (not executed here — [[split-rule]]).
5. `## 5. Structural notes / anomalies` — anything downstream blocks must know.

**Machine-readable schema block** — inside section 2, a fenced `yaml` block carrying the binding map,
row count, join-key uniqueness, per-column dtype / non-null, and recognized anomalies:

```yaml
role_map:               # { real_column: role } — R7 carries its sub-role, not just the bucket
  <column>: <role>      # e.g. filename: R1, reach: R7-awareness, likes: R7-engagement, total_clicks: R7-conversion
row_count: <int>
join_key: <column>      # the R1 column
join_key_unique: <bool>
columns:                # one entry per column
  - name: <column>
    role: <role>
    dtype: <string>
    non_null: <int>
anomalies:              # recognized, NOT fixed here (handed to [[prep]])
  - <string>
```

**Single source of truth (schema).** The machine-readable block inside `DATA_context.md` §2 is the
**authoritative schema read by [[eda]]**. `pipeline-data/output/findings/DATA_schema.yaml` is only
`data-2`'s **intermediate output**, folded into `DATA_context.md` by the `summary` worker — it is
**not** a second authoritative source and is **transient** (it may be ignored or discarded after the
fold). There are never two schema copies to keep in sync.

The context file contains *descriptions* of the data, not transformed data; observed facts are kept
distinct from inferences.

## Validation gate

Deterministic checks ([[validation-gates]]) the context file must pass before handoff to [[eda]]:

- The tabular input loads; there is ≥ 1 row.
- All **required roles** are bound: R1, R2, R4, R5, R8 (**both** the brand-identity and the
  sector/industry sub-attributes), and ≥ 1 **`R7-awareness`** KPI (rate denominator) **and** ≥ 1
  **`R7-engagement`/`R7-conversion`** KPI (rate numerator).
- The **join-key (R1) is present and unique** (or duplicates are explicitly reported).
- The **content-type discriminator (R4) maps every level to exactly one track** (STO / TT-R), and
  **at least ONE track is non-empty**.
  > [!info] Single-track deploys are legitimate (decision 2026-06-10 — see [[eda.methodology]])
  > The tracks are those **present in the R4 levels**. A deploy whose content is all feed-video (e.g.
  > TikTok + Reels only — no Stories) yields **one** populated track already at recognition time: the
  > empty track is a **reported condition** in the recognized split basis (§4 of the context file),
  > **not** a failure — downstream, [[eda]] logs it as `track_absent_on_deploy` and the absent track's
  > workers are pruned via the plan's `skip`. Only an R4 whose levels cannot be mapped, or a split
  > basis where **no** track has rows, is a structural break.
- The **video corpus, when provided, is non-empty and its referential coverage is computed and
  reported** (rows-with / without-video, orphans). A non-zero mismatch is *reported*, not silently
  dropped. An **absent corpus is a logged condition, not a failure** (media features can still arrive
  inline via R9 / via the heavy files — see [[CLAUDE]] §10); a corpus **present but with 0% R1
  linkage** *is* a failure (fail-and-diagnose: the assets cannot be tied to the rows).
- All three workers produced their outputs and the summary assembled the context file.

**Context-file conformance** (the [[eda]] handoff contract — see *Expected outputs*):

- The context file exists at `pipeline-data/output/findings/DATA_context.md` and carries the required YAML frontmatter.
- All **five fixed sections** are present, by their stable headings, in order.
- The **machine-readable schema block parses** as valid YAML and contains the required keys:
  `role_map`, `row_count`, `join_key`, `join_key_unique`, `columns[].{name, dtype, non_null}`,
  `anomalies`.

These are deterministic pass / fail checks, distinct from any statistical diagnostics performed later.

> The [[orchestrator]] reaches these checks via the plan's `gate_ref` ([[CLAUDE]] §9) and applies them as a
> **control-plane step** ([[CLAUDE]] §11) — **not** as a worker.

## Block-specific deploy policy

**Fail-and-diagnose** ([[deploy-policy]]). If the input is *structurally* different — a required role
cannot be bound (no identifier, no content-type discriminator, no brand identity, **no sector/industry**, no usable KPI pair — **an `R7-awareness` denominator + an `R7-engagement`/`R7-conversion` numerator**), the join-key is missing or
non-unique, the content-type cannot be mapped to the two tracks, or the data-folder structure is
absent — **stop, isolate the breaking point, and expose why** in the [[decision-log]]. Never
silently adapt, never blind-retry. [[adaptive-binding]] remains the *normal* tool for column-*name*
differences; this policy governs the *exceptional* case where binding (or a step) fails. Distinguish
the *type* of difference (missing vs new variable; key vs secondary feature) in the diagnosis, but
the response is always the same: stop + explain.

## What to log

Record in the [[decision-log]] (`decision_log_DATA.jsonl`):

- The **binding map**: every column → role, with the heuristic / rationale.
- The **content-type → track mapping** (R4 levels → STO / TT-R).
- The **join-key choice** (R1) and its uniqueness result.
- The **video referential-coverage** stats (rows-with / without-video, orphans).
- Any **unmapped or new columns**, and any required role left unbound (→ fail-and-diagnose).
- The **presence / absence of the optional pre-derived media features** (R9).
