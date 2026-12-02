---
type: methodology
title: fe.methodology — FE
tags: [pipeline/methodology, pipeline/fe]
status: in-progress
updated: 2026-06-08
---

# `fe.methodology.md` — block [[fe]]

> Operational recipe read by the **FE Manager**. Structure: [[_template-methodology]].
> Written in English; the section headings follow the template.
> **Replicate the methodology, not the values** ([[CLAUDE]] §7) — feature *definitions* are fixed;
> data-tuned thresholds, fills and the holiday-calendar *years* are **re-derived** on the new dataset,
> while **domain lexicons are recipe, copied verbatim** ([[fe.lexicons]]). FE **inherits** the role map
> (R1–R10) from [[eda]] and **does not re-bind** ([[adaptive-binding]]). The per-feature recipes below are
> distilled from the source notebooks (not included in this repository) via the build-vs-input feature catalog
> (which features the agent *builds* vs which arrive precomputed as input vs which are dropped).

## Block objective

Third block of the pipeline, on **two tracks** ([[split-rule]]: **STO** stories, **TT-R** reels/TikTok).
For each track: **join** the EDA split dataset with the **precomputed heavy-feature files** (read-only,
produced offline by the team) on the join-key role, then **build** the light engineered features
(generic flags, temporal, story-group [STO only], text), run a congruence check, and emit the **two
feature-enriched datasets** plus an **FE context file** for [[prep]]. FE **builds and *describes*** the
features (idea / why / how / role / origin) and marks the candidate target(s); it does **not** clean,
deduplicate, or impute — that is [[prep]] (a **deterministic light filter**: column-check, duplicates,
per-column NA handling with structural NAs preserved). **Encoding and scaling** are deferred further to
the **prep-specialist of [[model]]**, fitted inside cross-validation (train-only) to remain leak-free
by construction.

## Expected inputs

Described as **roles + locations**, not as the current dataset's specific names.

1. **EDA handoff** — `pipeline-data/output/findings/EDA_context.md` ([[eda.methodology]] output): the
   **split/track description** and the **inherited role map** (R1–R10, join-key, KPI roles, name
   standardization). FE reads the role map from here; it **does not re-bind**.
2. **Split datasets** ([[data-folder]], paths per [[CLAUDE]] §10):
   - `pipeline-data/output/data/stories.parquet` — the **STO** track.
   - `pipeline-data/output/data/reels_tiktok.parquet` — the **TT-R** track.
3. **Heavy-feature files** — the **third input type** ([[CLAUDE]] §10): precomputed **offline by the
   team**, **read-only**, in `pipeline-data/input/csv/heavy_features/`, **joined on role R1**. They
   carry the columns the agent does **not** build: the raw `transcription`; cleaned/translated text
   (`cleaned_*_it`, `cleaned_*_en`); visual/face-derived features (the inline R9 ratios
   `face_frame_ratio` / `first_face_position_ratio` used by `has_human_face` are **NOT** here — they come
   **inline with the dataset**, see [[data.methodology]] R9); video summaries; audio features; similarity
   indexes; `creator_category`; `has_cta` / `cta_type` / `narrative_arc`; `brand_signal` /
   `product_signal` / `accessibility_score`; `archetype_hook_code`; the numeric **recency** features
   `days_since_creator_last_post` (both tracks) and `days_since_brand_last_{story,post}` (STO `…_story`,
   TT-R `…_post` — see §3b [!info]); STO communicative tone (`tone_*`, `pkm_*`,
   `story_intent`); REEL BERT-5 personality.
   > **Schema contract — fixed names, optional presence** ([[CLAUDE]] §10). Only the **join-key (R1)** is
   > resolved by role; **every other heavy column is matched by its fixed literal name** (a schema contract
   > the team preserves when it re-runs the heavy pipeline offline), **not** by adaptive binding — the
   > recipes below use those names directly. **Presence is not guaranteed:** a deploy may ship a **slimmer
   > heavy set**. A heavy column that is **absent is NOT an error** — if it **feeds a built feature**, that
   > feature is **skipped + logged** (conditional, exactly like R9 / `has_human_face`); if it is
   > **pass-through** (BERT-5, tone, audio, similarity, hook, …) it simply does not appear downstream.
   > **fail-and-diagnose** is reserved for **structural** breaks only: the **file/folder missing entirely**,
   > the **join on R1 not reconciling**, rows not preserved (*Block-specific deploy policy*).

Roles inherited from [[data]]/[[eda]]: R1 identifier / **join-key**, R2 creator identity, R3 creator
attributes, R4 content-type discriminator (already split), R5 temporal stamp, R6 text, R7 performance
KPIs (**candidate targets**), R8 brand / campaign attributes, R9 pre-derived media features, R10 video
corpus.

## Subagent roles

The block follows the plugin's two-tier control model — **the [[orchestrator]] spawns; the manager
plans** (see [[block-manager]]). Each worker has its own stable sub-heading below, so the
plan-contract `role_ref` ([[CLAUDE]] §9) anchors to the **individual worker** (e.g. the plan's
`role_ref` for the STO builder is `[[fe.methodology#fe-build-sto]]`), not to this section as a whole.
The *how-to* for each worker is the matching step of *Procedure (what / why / how)*.

**The DAG is structured data, not prose.** The worker dependencies are a **fixed topology** — they do
not change with the dataset (unlike the binding, inferred at runtime). The manager **copies** the
**Worker DAG** below into each worker's `depends_on` ([[CLAUDE]] §9) — it does **not** re-derive it —
and prunes a node only via `skip` (logged in the [[decision-log]]). The [[orchestrator]] reads
parallelism and the **fan-in barrier** from those edges. From here on the pipeline is **×2 tracks**
(STO, TT-R), so the DAG carries one join + one build per track plus a single terminal fan-in.

```text
# Worker DAG — fixed topology (the FE slice). Copy into `depends_on`; prune only via `skip`.
fe-join-sto:  []                            # parallel — STO split  ⨝ heavy features, on role R1
fe-join-ttr:  []                            # parallel — TT-R split  ⨝ heavy features, on role R1
fe-build-sto: [fe-join-sto]                 # build the LIGHT features on the joined STO frame
fe-build-ttr: [fe-join-ttr]                 # build the LIGHT features on the joined TT-R frame
fe-summary:   [fe-build-sto, fe-build-ttr]  # fan-in barrier (terminal): congruence check + summary + writes outputs
# ── Gate (orchestrator step, NOT a worker) on fe-summary's output → Log → handoff to prep
```

> [!warning] Contradiction with the source diagram — intended deviation
> The original design diagram (FE slice; not included in this repository) drew **4 subagents that
> *computed* the features** — `Temporal sub`, `Video sub (HF)`, `Audio sub (py)`, `Text sub → LLM` —
> converging into a `Join` node. This methodology **deliberately diverges**:
> 1. **The heavy features are moved out of the pipeline** as **read-only offline input** (video
>    HF, audio, text→LLM, similarity, etc.; see *Expected inputs* §3): the heavy-feature subagents
>    **no longer exist**. Only the **light builders** (`fe-build-*`) remain. Rationale: token/GPU
>    cost **and** [[CLAUDE]] §7 — the heavy components are **re-derived offline** on the new dataset
>    (the old values are not inherited), so there is no breach of the anti-overfitting safeguard.
> 2. **The join precedes the build** (reverses the previous draft): the builders need the heavy
>    columns as *raw material* (text/transcription, cleaned IT/EN variants, facial features,
>    video summary for the story-group's semantic phase). First everything is joined on R1, then the
>    light ones are built on the complete frame.
> 3. **`fe-summary` (terminal fan-in)** absorbs congruence check + summary + output writing (the
>    diagram did not model it separately).
> The diagram's **"FE input agent"** node is **absorbed** by the manager-planner and by the workers that
> read via the role map: the one-off note in [[block-manager]] applies (I do not re-explain it here).
> *Sources:* old topology = original design diagram; new = this methodology
> (source of truth; deviation tracked here, rule §4 of [[CLAUDE]]).

### FE Manager

Planner subagent. Spawned by the [[orchestrator]]. Reads this `fe.methodology.md` and the upstream
`EDA_context.md` (the role map + split); performs a *schema-level inspection* (the two split parquet,
the **heavy-feature files** present in `input/csv/heavy_features/`, the textual role per track)
to decide the plan and the **`depends_on` edges**; then **returns a structured PLAN — it spawns
nothing.** The plan is the canonical object defined once in the **plan contract** ([[CLAUDE]] §9). The
[[orchestrator]] then spawns the workers according to the plan. **Note on `model`:** only
**`fe-build-sto`** is **not purely deterministic** (the story-group's semantic merge phase is STO-only —
see *Procedure* step 3), so the manager assigns it a **`sonnet`/`opus`** model; **`fe-build-ttr` has no
semantic phase** (no story-group on TT-R) and the join and summary workers are lighter — all can take a
cheaper model.
*How-to:* [[fe.methodology#Procedure (what / why / how)|Procedure]] step 1.

### fe-join-sto

STO join. Reads `stories.parquet` and joins the **heavy-feature files** on the **join-key role (R1)**;
verifies referential reconciliation (match rate, unmatched rows); **writes** the joined STO frame to
`pipeline-data/output/data/stories_joined.parquet` (**transient** intermediate — the explicit handoff
artifact read by `fe-build-sto`, which runs as a separate worker process). Does **not** build features.
*How-to:* [[fe.methodology#Procedure (what / why / how)|Procedure]] step 2.

### fe-join-ttr

TT-R join. Same as `fe-join-sto` on `reels_tiktok.parquet` (join on R1 with the heavy-feature files);
**writes** the joined TT-R frame to `pipeline-data/output/data/reels_tiktok_joined.parquet` (transient
intermediate read by `fe-build-ttr`).
*How-to:* [[fe.methodology#Procedure (what / why / how)|Procedure]] step 2.

### fe-build-sto

STO feature builder. **Reads** `pipeline-data/output/data/stories_joined.parquet` (the `fe-join-sto`
output), builds the **23 STO features** (generic flags, temporal, **story-group**, text from
`transcription`), and **writes** the enriched frame to `pipeline-data/output/data/stories_built.parquet`
(**transient** intermediate read by `fe-summary`). **Not purely deterministic:** the story-group's
semantic merge phase makes runtime judgements that are **logged to [[decision-log]]**.
*How-to:* [[fe.methodology#Procedure (what / why / how)|Procedure]] step 3.

### fe-build-ttr

TT-R feature builder. **Reads** `pipeline-data/output/data/reels_tiktok_joined.parquet`, builds the
**26 TT-R features** (generic flags, temporal, text from `post_caption` / its cleaned variants), and
**writes** `pipeline-data/output/data/reels_tiktok_built.parquet` (transient intermediate read by
`fe-summary`). No story-group on this track — **purely deterministic** (no semantic phase), so the
manager may assign it a lighter `model` than `fe-build-sto`.
*How-to:* [[fe.methodology#Procedure (what / why / how)|Procedure]] step 3.

### fe-summary

**Terminal fan-in** (`depends_on: [fe-build-sto, fe-build-ttr]`). **Reads** the two builders' transient
outputs (`stories_built.parquet`, `reels_tiktok_built.parquet`) **and the upstream `EDA_context.md`**
(for the EDA-split per-track `row_count`, needed by the reconciliation — a separate worker process
cannot infer it), runs the **congruence check** (row counts reconcile with the EDA split; expected
feature columns present per track), **promotes** them to
the final feature-enriched datasets (`stories_fe.parquet`, `reels_tiktok_fe.parquet`), and assembles +
writes the **FE context file** for [[prep]]. This is the block's terminal node; its outputs cross the
gate to [[prep]]. It is a **worker** (not the manager).
*How-to:* [[fe.methodology#Procedure (what / why / how)|Procedure]] step 4.

The **model per worker is part of the plan** — assigned to the capability the role needs.

## Block playbook

The choreography is the FE-specific instance of the [[block-manager]] contract. Order is carried
by the plan's `depends_on` edges ([[CLAUDE]] §9) — copied from the **Worker DAG** — not by this prose.
FE runs on the **two tracks** ([[split-rule]]).

1. **Orchestrator → spawns the FE Manager.** ([[orchestrator]])
2. **Manager plans.** Reads `fe.methodology` + the upstream `EDA_context.md` role map + inspects the
   split parquet and the heavy-feature files → returns the structured plan (worker specs, `model` per
   worker, `depends_on`). It does **not** spawn and does **not** execute.
3. **Orchestrator → spawns the two joins in parallel** (`fe-join-sto`, `fe-join-ttr`, both
   `depends_on: []`): each joins its split dataset with the heavy-feature files on R1.
4. **Build (per track).** As soon as a join returns, the orchestrator spawns its builder
   (`fe-build-sto` after `fe-join-sto`; `fe-build-ttr` after `fe-join-ttr`), which reads the join's
   `…_joined.parquet`, constructs the light features, and writes `…_built.parquet`. Handoff (explicit
   artifact): `…_joined.parquet` → its builder.
5. **Barrier (fan-in) → `fe-summary`.** The orchestrator **waits for both builders** (the condition is
   exactly `fe-summary.depends_on`), then spawns `fe-summary`: reads the two `…_built.parquet` **+
   `EDA_context.md`** (for the EDA-split row counts), runs the congruence check, **promotes** them to the
   final `…_fe.parquet`, and assembles + writes the context file to `output/`.
6. **Gate → Log → handoff → [[prep]].** The deterministic [[validation-gates|gate]] (an
   orchestrator step, **not** a worker) validates the handoff; choices and ambiguous runtime
   parameters are recorded in the [[decision-log]]; the handoff to [[prep]] is **passive via
   `output/`** (prep reads the context file + the two datasets — FE does not "send" anything).

## Procedure (what / why / how)

**Conventions** (apply to all build steps):
- **Deploy precondition — Italian-language content.** Target deploy domain = **Italian influencer
  content**. The CTA lexicon (`cta_keywords_it`, [[fe.lexicons]] §2) is Italian; the upstream IT→EN
  translation that produces `cleaned_*_en` assumes Italian source text. If a future deploy targets a
  non-Italian domain, **stop and re-derive** the lexicons / translation strategy — do not run blindly
  ([[deploy-policy]]).
- **Datetime** — every temporal feature derives from the temporal role (R5), parsed to datetime; build
  the calendar/windows on the **actual years** of the new dataset (the *calendar source* is fixed; the
  *years* are not — [[CLAUDE]] §7).
- **Text source per track — contract note.** TT-R's **raw** caption is the **role R6**, read **by role,
  never by name** ([[adaptive-binding]]): its standardized name varies by dataset, so `post_caption`
  below is *illustrative only*. Its **cleaned variants** (`cleaned_caption_it/_en`) are instead
  **heavy-feature columns matched by fixed literal name** ([[CLAUDE]] §10). So in 3e: read the raw
  caption by role R6, the cleaned variants by their contract name. STO uses the **`transcription` column
  from the heavy-feature files** — this is
  **NOT R6**: R6 (caption) is *absent for stories* by design (see [[data.methodology]] *Binding
  rules*). Calling STO's text-feature source "R6" is a contract mislabel — read the textual source
  from the joined heavy-feature columns, not from a hypothetical R6 caption that storage does not have.
- **English/cleaned text is INPUT.** The cleaned IT and translated EN variants (`cleaned_*_it`,
  `cleaned_*_en`) are provided in the heavy-feature files (translation = Google Translate via
  `deep_translator`, IT→EN, produced upstream). The agent **does not translate or clean at runtime** —
  it runs TextBlob / POS-tagging directly on the provided text.
- **Masks built** — **only** `has_human_face` (only when the inline R9 face ratios are present — see §3a)
  and `has_transcription`; all other flags are out of scope (input or dropped).
- **Heavy-derived features are conditional on their source column** (the [[CLAUDE]] §10 schema contract:
  fixed names, optional presence). A built feature whose **source column is absent on this deploy** — an
  inline R9 ratio **or** a heavy column — is **skipped, not failed**: it is **logged** to [[decision-log]]
  and the track's built-feature count drops by one. The machine-readable `feature_count` / `columns` in
  *Expected outputs* are **authoritative** and already absorb the skips. This generalizes the R9 /
  `has_human_face` rule to every source-dependent feature (see the per-feature *source* tags in step 3:
  `transcription` → `has_transcription` / `num_words` / `has_question`; `cleaned_*` → sentiment / CTA /
  adjective features). It is **not** fail-and-diagnose (which is for structural breaks — *Policy*).

**1. FE Manager — planning, role-map inheritance & DAG.**
- *What:* read `EDA_context.md` (role map + split) + a schema-level inspection of the two split parquet
  and the heavy-feature files → build the plan: worker specs, `model` per worker (**only `fe-build-sto`**
  needs sonnet/opus — STO-only semantic story-group phase; `fe-build-ttr`, the joins and the summary can
  be lighter — see the *FE Manager* sub-section), `depends_on` (two joins `[]`; each build → its join;
  `fe-summary` → both builds).
- *Why:* planning off the inherited role map avoids re-recognition and keeps deploy reconfiguration-free
  ([[adaptive-binding]]). Encoding the order as `depends_on` makes parallelism and the fan-in barrier
  deterministic, not inferred from prose.
- *How:* read the role map; confirm the join-key role (R1) and the textual role per track; confirm the
  heavy-feature files are present and identify their join-key; set `depends_on`; emit the plan
  ([[CLAUDE]] §9). If a required heavy-feature file is absent → **fail-and-diagnose** (do not plan a build).

**2. fe-join-{sto,ttr} — join split ⨝ heavy features on R1.**
- *What:* join the track's split dataset with the heavy-feature files on the **join-key role (R1)**;
  reconcile referentially (match rate, unmatched rows); **write** the joined frame as an explicit
  **transient** artifact (`pipeline-data/output/data/{stories,reels_tiktok}_joined.parquet`) — the
  handoff to the builder, which is a separate worker process and cannot receive an in-memory frame.
- *Why:* the builders need the heavy columns as raw material; joining first gives the build step the
  complete frame. The join is **by role, never by column name** (anti-overfitting, [[CLAUDE]] §7).
- *How:* left-join the split frame with each heavy-feature file keyed on R1; assert row count is
  preserved (one heavy row per split row); record match rate and any unmatched rows; **write** the
  result to `…_joined.parquet`. **A missing file or unmatched rows → fail-and-diagnose** (*Block-specific
  deploy policy*) — never silently drop rows.

**3. fe-build-{sto,ttr} — build the light features.**
- *What:* **read** the joined frame (`…_joined.parquet`), construct the engineered features by family
  (STO = 23, TT-R = 26), and **write** the enriched frame to the explicit **transient** artifact
  `pipeline-data/output/data/{stories,reels_tiktok}_built.parquet` (the handoff to `fe-summary`, a
  separate worker process).
- *Why:* these are the cheap, reproducible features that encode posting behaviour, calendar context,
  story-session structure and textual style — drivers of the performance KPIs.
- *How:* by family (recipes below). Per-feature template = **idea · why · how**. `has_transcription`'s
  threshold `N`, `time_slot`'s night/morning cut and the story-group's gap/Δ`C` thresholds are
  **data-tuned**: the old values are guidance only — at runtime the agent **chooses sensibly, reasons
  about downstream consequences, and logs the choice** to [[decision-log]] (the gate is then pass/fail
  *given* the chosen value — *Validation gate*).

  **3a. Generic flags (both tracks).**
  - `has_human_face` {0,1} — *idea:* a human face appears in the media. *why:* face presence is a strong
    attention driver. *how:* `1` if the **inline R9** face feature is non-null (`first_face_position_ratio` /
    `face_frame_ratio` not NaN) else `0`. These ratios come **inline with the dataset** (inherited via EDA),
    **not** from the heavy-feature join. **Conditional on R9:** if the inline face ratios are **absent from
    the dataset** (R9 is OPTIONAL — [[data.methodology]]), this feature is **skipped, not failed** (the
    track's built-feature count drops by 1); the skip is **logged** to [[decision-log]]. [R9]
    > [!info] R9 face-ratio names — accepted assumption (2026-06-06)
    > The two face ratios are read **by literal name**, not by role: R9 is a **bucket role** (many media
    > features share the label), so the role alone cannot single them out. We **assume the team preserves
    > these names on deploy** (same spirit as the heavy-feature name contract, [[CLAUDE]] §10). If a deploy
    > **renames** them, they are treated as **absent** → `has_human_face` is skipped: an **accepted loss of
    > one feature**, never a failure. This edge case is settled — do not re-flag it as a bug.
  - `has_transcription` {0,1} — *idea:* the media has "real" spoken/usable text. *why:* on **STO** it
    **gates** the text features (which read `transcription`); on **TT-R** the text features read the
    caption, so here it is a **standalone signal** ("does the reel have speech?") that gates nothing — it
    is built (and counts) on **both** tracks. "No speech" is itself a style. *how:* deterministic
    **proxy** — `1` if the `transcription`
    has **≥ N word-tokens** (`[a-zA-ZÀ-ɏ]+`) **and is not only digits/punctuation**, else `0`. **`N` is a
    tuned threshold → choose + log** (do not copy the old N). The deeper "is the transcription actually
    meaningful?" judgement is **not FE** — it is a candidate idea for [[prep]] (forward-pointer, not
    implemented here). [source: `transcription` from heavy-feature files; **not R6**]
  - `is_holiday` {0,1} — *idea:* posted on a non-working day. *why:* the calendar conditions audience
    availability; gates `is_working_hours`. *how:* `1 if dayofweek ∈ {5,6} OR date ∈ holidays.Italy(years)`.
    The **holiday calendar source is fixed; regenerate it for the dataset's years**. [R5]
  - `is_working_hours` {0,1} — *idea:* posted during office hours of a working day. *why:* separates
    "from-the-office" posting from leisure. *how:* `1 if (9 ≤ hour < 18) AND is_holiday == 0`. [R5 + `is_holiday`]

  **3b. Temporal (10, both tracks) — from R5 (`post_creation_datetime`).**
  - `hour_of_day` int 0–23 — `dt.hour`.
  - `day_of_week` int 0–6 (**Mon=0**) — `dt.dayofweek`.
  - `month` int 1–12 — `dt.month`.
  - `quarter` int 1–4 — `dt.quarter`.
  - `week_of_year` int 1–53 — `dt.isocalendar().week`.
  - `is_weekend` {0,1} — `1 if dt.dayofweek ∈ {5,6}`.
  - `time_slot` {night, morning, afternoon, evening} — hour bins: **afternoon `[13,18)` and evening
    `[18,24)`** (exact); **night `[0,7)` / morning `[7,13)`** (the night/morning cut is **conventional**
    — a tuned choice to make on the new data; log it).
  - `days_to_holiday` int ≥0 — distance in days to the **nearest** Italian holiday (`min |date − h|` over
    `holidays.Italy`); regenerate the calendar for the dataset's years.
  - `creator_posts_last_30d` int ≥0 — count of the **same creator's** posts in `(t−30d, t)`.
  - `brand_{stories,posts}_last_30d` int ≥0 — same, by **brand**.
  > These rolling features are **backward-looking** (only posts *before* `t`) → causal, no future leakage.
  > For first-occurrence rows the count is **naturally 0** (no fit, no fill).
  > [!info] Recency `days_since_*` — provided leak-controlled via heavy pass-through (decision 2026-06-05, **revised 2026-06-08**)
  > `days_since_creator_last_post` and `days_since_brand_last_{story,post}` are **NOT built by FE**: they
  > arrive as **numeric heavy pass-through columns** in the heavy-feature files (per track: STO
  > `days_since_brand_last_story`, TT-R `days_since_brand_last_post`; `days_since_creator_last_post` on
  > both), **joined on R1 (`filename`)** like every other heavy column (see *Expected inputs* §3 + *Binding
  > rules*). They carry a residual mild **global-fill-on-first-occurrence** leak (first occurrences are
  > filled offline from a within-group statistic) — **deliberate and accepted** (it does not re-enter FE's
  > build path; recency is also captured by the FE-built rolling `*_last_30d` counts). Being pass-through
  > (origin `heavy_input`) they do **not** enter FE's built-feature count and **flow downstream to MODEL**
  > like any other heavy column. The earlier "drop for leakage / sentinel rejected" decision is **superseded**.

  **3c. Story-group (STO only, 5) — two-phase, NOT purely deterministic.**
  - Features: `story_group_id`, `position_in_group`, `n_stories_in_group`, `is_first_in_group`,
    `is_last_in_group`. *idea:* group the stories published in the **same session** by the same creator
    for the same brand (a correlated "series") and place each in the sequence. *why:* stories in a
    session share product and narrative; series position/length (opening vs closing, long vs single)
    influence attention and must be controlled for.
  - *how — deterministic core:* the R1 identifier is expected in the form `A_B_C` (`A` = brand,
    `B` = creator+brand pair, `C` = progressive index). Group by **same creator (R2) + same brand (R8) + same `A_B` prefix**,
    consolidated by **temporal proximity** (a new group when the gap between stories is large / a
    different batch); handle degenerate timestamps (e.g. `00:00:00`) by leaning on filename + day.
    Then, within each group ordered by R5: `position_in_group` = time-rank 1..n; `n_stories_in_group` =
    group size; `is_first/last_in_group` from position; `story_group_id` = integer group id.
  - *how — semantic phase (best-effort refinement):* for **low-confidence** boundaries, compare the
    **transcription** + the **video summary** (both input) to **merge** groups that belong to the same
    session. This is a **runtime judgement** → assign `model` sonnet/opus and **log each merge** (with
    rationale/doubt) to [[decision-log]]. The exact gap/Δ`C` thresholds are **tuned** (choose + log; do
    not freeze old ones). [R1 + R2 + R8 + R5]
    > [!info] Semantic phase is conditional — the 5 features are **not** lost if its inputs are absent
    > The semantic phase only **refines** boundaries; the **5 story-group features are produced by the
    > deterministic core** (filename `A_B_C` + R2 + R8 + temporal proximity), which needs **no** heavy
    > column. If `transcription` and/or the `video summary` heavy columns are **absent on this deploy**
    > ([[CLAUDE]] §10 optional presence), the **refinement is skipped and logged** to [[decision-log]] —
    > the 5 features still build from the core (**skip the refinement, not the features**). This is the
    > same conditional-skip spirit as R9 / `has_human_face`, applied to a *phase* rather than a feature;
    > it is **not** fail-and-diagnose.

  **3d. Text — STO (4, from `transcription`).**
  - `has_question` {0,1} — `1 if transcription.count('?') > 0`; empty/non-text → 0.
  - `mood_score` float ∈ [−1,1] — TextBlob `.sentiment.polarity` on the **provided EN text**
    (`cleaned_transcription_en`, input); empty → 0.0.
  - `personal_score` float ∈ [0,1] — TextBlob `.sentiment.subjectivity` on `cleaned_transcription_en`.
  - `num_words` int ≥0 — normalize typographic apostrophes, then **count `[a-zA-ZÀ-ɏ]+` tokens**
    (letter-only sequences, accents included) in `transcription` — **NOT** a whitespace split (digits
    and punctuation do not count). `has_transcription == 0` → 0.

  **3e. Text — TT-R (12, from the R6 caption / its cleaned variants).**
  > **Naming:** `post_caption` denotes the **R6 caption column, resolved by role** (illustrative name —
  > read it by role, [[adaptive-binding]]); the `cleaned_caption_*` variants are **heavy columns matched
  > by fixed literal name** ([[CLAUDE]] §10). See *Conventions → Text source per track*.
  - `length` int ≥0 — `len(post_caption)` on the **raw** caption (characters).
  - `n_of_unique_tags` int ≥0 — `len(set(re.findall(r'@[\w._]+', caption.lower())))`; non-text → 0.
  - `n_of_emojis` int ≥0 — `emoji.emoji_count(post_caption)` (`emoji` library); non-text → 0.
  - `n_of_not_adv_hashtags` int ≥0 — extract `re.findall(r'#\w+', caption.lower())`, count those **not**
    in the disclosure blacklist `sponsored_tags`. **Lexicon = recipe, verbatim → [[fe.lexicons]] §1**
    (do not re-derive).
  - `cta_count` int ≥0 — `len(re.findall('|'.join(cta_keywords_it), cleaned_caption_it, flags=IGNORECASE))`.
    **Lexicon verbatim → [[fe.lexicons]] §2.**
  - `has_cta_in_caption` {0,1} — `1 if cta_count > 0`.
  - `question_count` int ≥0 — `cleaned_caption_it.count('?')`.
  - `adj_count` int ≥0 — POS-tag the **provided EN text** `cleaned_caption_en` with TextBlob
    (`blob.tags`, Penn-Treebank), count tags starting with `JJ` (`JJ/JJR/JJS`). Built by the
    deterministic **`adjectives`** primitive (`build_features.py`), not ad-hoc worker code.
  - `superlative_count` int ≥0 — count tags **== `JJS`** (superlative adjectives) in
    `TextBlob(cleaned_caption_en).tags`; 0 words → 0. *(Same `adjectives` primitive.)*
  - `adj_density` float ∈ [0,1] — `adj_count / total_words`, `total_words = len(TextBlob(cleaned_caption_en).words)`;
    0 words → 0.0.
  - `mood_score` float ∈ [−1,1] — TextBlob `.sentiment.polarity` on `cleaned_caption_en`; empty → 0.0.
  - `personal_score` float ∈ [0,1] — TextBlob `.sentiment.subjectivity` on `cleaned_caption_en`.
  > **In scope (restored 2026-06-09):** `superlative_count` — it was in the original
  > candidate set that fed the original models, so it is rebuilt by the pipeline (the `adjectives` primitive).
  > **Out of scope** (dropped by the feature catalog): `readability_score`, and all other
  > flags (`clicks_missing`, `has_video_brand_similarity_index`, `has_no_feature_audio`,
  > `has_n_likes_provided`, `flag_channel`).
  > **`cleaned_caption_en` source:** it lives in the **TT-R heavy-feature file** (the one under `input/csv/heavy_features/`,
  > matched by R1=`filename`), produced offline (cleaning + IT→EN translation) — a raw text INPUT, not a heavy
  > feature. The adjective/sentiment features are built FROM it by FE. If absent on a deploy → those features
  > are conditional-skipped + logged (unchanged behaviour).

**4. fe-summary — congruence check + context file + write outputs (terminal fan-in).**
- *What:* **read** the two builders' transient outputs (`…_built.parquet`); run the **congruence
  check**; **promote** them to the final enriched datasets; assemble + write the FE context file to
  `output/`.
- *Why:* the block's terminal node produces the durable data artifacts and the single self-contained,
  parsable handoff [[prep]] depends on.
- *How:* read `stories_built.parquet` and `reels_tiktok_built.parquet` **+ `EDA_context.md`** (its
  `tracks.{STO,TT-R}.row_count`); verify per-track row counts **reconcile with the EDA split** and the
  expected feature columns are present; build the `role_map` (full column → role/family map — inherited
  roles taken from the plan binding, [[CLAUDE]] §9) and `tracks_detail`
  (per-column `name / origin / dtype / role / target_candidate`); assemble `FE_context.md` (see *Expected
  outputs*); **promote** the validated frames to `stories_fe.parquet` and `reels_tiktok_fe.parquet`.
  Keep observed facts distinct from inferences; **mark `target_candidate = true` on the `R7-engagement` /
  `R7-conversion` KPIs** (the rate **numerators**) per track so [[prep]] protects them from leakage, and
  **preserve the R7 sub-role** in the `role_map` — including the **`R7-awareness` denominator**, which is
  **not** a `target_candidate` (both ends of the rate are bound by sub-role downstream, never by name).
  > **`target_candidate` is a deterministic function of the R7 sub-role — compute it, never pattern-match the
  > role string.** For every column: `target_candidate = (role in {"R7-engagement", "R7-conversion"})`; it is
  > `false` for `R7-awareness` **and** for every non-R7 role. **Never** derive it from `role.startswith("R7")` —
  > that wrongly flags the `R7-awareness` denominator (the exact defect the gate's `r7_target_candidate_marking`
  > check rejects). **Self-check before writing `FE_context.md`:** assert that **no** column with
  > `role == "R7-awareness"` carries `target_candidate: true`; if one does, fix and re-emit — never hand off a
  > context file that contradicts this rule.

## Binding rules

FE **does not re-bind**: it consumes the role map (R1–R10) from `EDA_context.md`. The only mappings FE
applies are light and join-related. Names in parentheses are *illustrative examples only*.

> **How the role map reaches the workers.** The **FE Manager** reads it from `EDA_context.md` to build
> the plan; each **worker** then receives it via the plan's `binding` field (orchestrator-passed,
> [[CLAUDE]] §9), so `fe-join`/`fe-build` resolve R1/R5/R6/R2/R8 **from the plan binding**, **not** by
> re-opening `EDA_context.md` for roles. (The only worker that opens `EDA_context.md` is `fe-summary`,
> and only for the EDA-split `row_count` used in the reconciliation — see *Procedure* step 4.)

- **Join-key (R1)** — the unique per-row identifier shared by the split datasets and the heavy-feature
  files; the join is **on this role, never on a column name**. (e.g. `filename`.) **Required.**
- **Heavy-feature files** — the join is **on role R1**; **every other heavy column is matched by its
  fixed literal name** (a schema contract the team preserves offline — [[CLAUDE]] §10), **not** by
  adaptive binding. Bind the join-key by role, **pass the content columns through** by their contract
  names (`transcription`, `cleaned_*_it/_en`, `creator_category`, `days_since_creator_last_post`,
  `days_since_brand_last_{story,post}`, `archetype_hook_code`, …).
  They are **not** built. **R1 is required**; the content columns have **optional presence** — an absent
  one that feeds a built feature → **skip + log** (not fail); an absent pass-through one → simply not
  carried downstream (see *Conventions* + *Block-specific deploy policy*).
- **Textual source per track — contract note** (see *Conventions*). **TT-R: R6** (`post_caption` and
  cleaned variants). **STO: `transcription` from the heavy-feature files — NOT R6** (R6/caption is
  absent for stories by design, see [[data.methodology]]). The cleaned IT and translated EN variants
  are **input** (provided), not produced here.
- **Domain lexicons** — `sponsored_tags`, `cta_keywords_it` are **recipe, copied verbatim**
  ([[fe.lexicons]]), **not** re-derived ([[CLAUDE]] §7). Distinguish three natures of "value":
  *(a)* **domain lexicon** → verbatim; *(b)* **calendar** (holidays) → fixed source, **regenerated for
  the dataset's years**; *(c)* **data-tuned threshold** (the `N` of `has_transcription`, `time_slot`'s
  night/morning cut, story-group gap/Δ`C`, semantic merges) → **not** copied from the old data; chosen at
  runtime and **logged** to [[decision-log]].
- If R1 cannot be resolved, a required heavy-feature file is absent, or the textual role is missing for a
  track → **fail-and-diagnose**.
- Every binding decision and every tuned-parameter choice is recorded in the [[decision-log]].

## Expected outputs

Two feature-enriched datasets (one per track) and an FE context file. The context file is the sole
**knowledge** input handed to [[prep]]; the two parquet are the **data** artifacts it points to.

**Format & paths** ([[data-folder]], [[CLAUDE]] §10):
- `pipeline-data/output/data/stories_fe.parquet` — STO enriched.
- `pipeline-data/output/data/reels_tiktok_fe.parquet` — TT-R enriched.
- `pipeline-data/output/findings/FE_context.md` — the handoff context file (assembled by `fe-summary`):
  markdown with a YAML frontmatter header and the **fixed section structure** below, so [[prep]] parses
  it deterministically.

**Frontmatter (YAML):**

```yaml
block: FE
status: OK              # mirrors the plan-contract status
generated_for: PREP
tracks: [STO, TT-R]
artifacts:
  - pipeline-data/output/data/stories_fe.parquet
  - pipeline-data/output/data/reels_tiktok_fe.parquet
```

**Fixed sections** (stable headings, in this order):

1. `## 1. Feature inventory per track` — every column of the final dataset; **must contain the
   machine-readable block below.**
2. `## 2. Join & build reconciliation` — per-track row counts (reconciled against the EDA split), the
   R1 join match rate and unmatched rows, the count of built features.
3. `## 3. Missing-value / flag map` — which features carry NA (structural vs genuine), the built flags
   (`has_transcription` with the **chosen `N`**, `has_human_face`), and the **runtime parameters chosen**
   (→ pointer to [[decision-log]]).
4. `## 4. Forward-pointers to PREP` — ideas deferred to [[prep]] (the deep "transcription meaningful?"
   check; outlier observations; missing-value handling) — **descriptions only**, no encoding/scaling
   decisions (those are PREP's).
5. `## 5. Anomalies / notes`.

**Machine-readable block** — inside section 1, a fenced `yaml` block so [[prep]] parses it without prose
heuristics:

```yaml
role_map:                                # full column → role map: inherited R1–R10 + FE-built families,
  <col>: <R-role or feature family>      # keys = final column names; R7 carries its sub-role (e.g. filename: R1, post_creation_datetime: R5, reach: R7-awareness, likes: R7-engagement, hour_of_day: temporal)
tracks_detail:
  STO:
    path: pipeline-data/output/data/stories_fe.parquet
    row_count: <int>                 # must equal the EDA-split STO row_count
    join: {key_role: R1, match_rate: <float>, unmatched_rows: <int>}
    feature_count: <int>
    columns:
      - {name: <col>, origin: built|heavy_input|inherited_eda, dtype: <string>,
         role: <R-role or feature family>, target_candidate: <bool>}
  TT-R:
    path: pipeline-data/output/data/reels_tiktok_fe.parquet
    row_count: <int>                 # must equal the EDA-split TT-R row_count
    join: {key_role: R1, match_rate: <float>, unmatched_rows: <int>}
    feature_count: <int>
    columns:
      - {name: <col>, origin: built|heavy_input|inherited_eda, dtype: <string>,
         role: <R-role or feature family>, target_candidate: <bool>}
```

**Single source of truth.** The machine-readable block inside `FE_context.md` §1 is the
**authoritative feature inventory read by [[prep]]**; the two `*_fe.parquet` are the **authoritative
data** they point to. The intermediate frames — `*_joined.parquet` (from `fe-join-*`) and
`*_built.parquet` (from `fe-build-*`) — are **transient** and **regenerable**: they are the explicit
inter-worker handoff artifacts (each worker is a separate process, so the handoff must be materialized,
not in-memory), not a second authoritative source. Only the two `*_fe.parquet` are authoritative.
**No duplicated tables or artifacts in the wiki** — knowledge pages link to `output/`. The
context file contains *descriptions*, not copied data; observed facts are kept distinct from inferences.

## Validation gate

Deterministic checks ([[validation-gates]]) to pass before handoff to [[prep]] — an
**orchestrator step, not a worker**, and **pass/fail *given* the runtime parameters logged** by the
build (e.g. the chosen `N`):

> [!info] Single-track deploys (decision 2026-06-10 — see [[eda.methodology]])
> FE operates on the tracks **present in `EDA_context.md`**. For an absent track the manager **prunes**
> its `fe-join-*`/`fe-build-*` workers via the plan's `skip` (logged in `fallbacks_applied`), and every
> check below — join, row-count, features, parquet, context conformance — applies to the **present
> tracks only** (`tracks_detail` lists only those).

- **Join reconciliation:** for each **present** track the join on R1 reconciles — match rate as expected, **no
  silently dropped rows**; row count **preserved** through the join.
- **Row-count reconciliation:** each track's final `row_count` **equals the EDA-split row count** for
  that track.
- **Expected feature columns present per track:** the built features exist for **every source column
  present on this deploy** (nominal STO = 23, TT-R = 26, names per *Procedure* step 3). A built feature
  whose source is **absent** — the inline R9 face ratios (`has_human_face`) **or** a heavy column it
  depends on (`transcription` → `has_transcription` / `num_words` / `has_question`; `cleaned_*` →
  sentiment / CTA / adjective features) — is a **logged skip, not a failure**. The gate validates against
  the **machine-readable `feature_count` / `columns`** (authoritative — they already absorb the skips),
  **not** against a fixed 23 / 26, plus the joined input columns and the inherited columns.
- **The present tracks' parquet exist** (`pipeline-data/output/data/stories_fe.parquet` for STO, `…/reels_tiktok_fe.parquet` for TT-R).
- **Context-file conformance** (the [[prep]] handoff contract — see *Expected outputs*): `FE_context.md`
  exists with the required YAML frontmatter; all **five fixed sections** are present, in order; the
  **machine-readable block parses** as valid YAML and contains the required keys (`role_map` carrying at
  least the inherited R1 / R5 / ≥ 1 R7 roles, and
  `tracks_detail.{STO,TT-R}.{path,row_count,join.key_role,feature_count,columns[].{name,origin,dtype,role,target_candidate}}`).

These are deterministic pass / fail checks, distinct from the build-time data validation `fe-summary`
performs as a worker, and from any statistical diagnostics performed later.

> The [[orchestrator]] reaches these checks via the plan's `gate_ref` ([[CLAUDE]] §9) and applies them as a
> **control-plane step** ([[CLAUDE]] §11) — **not** as a worker.

## Block-specific deploy policy

**Fail-and-diagnose** ([[deploy-policy]]). If the input is *structurally* different — a required
**heavy-feature file is missing**, the **join on R1 does not reconcile** (unmatched rows, duplicate
keys), the row count is **not preserved** through the join, a **track empties**, the temporal role
**cannot be parsed** to datetime, or the lexicon companion ([[fe.lexicons]]) is unreachable — **stop,
isolate the breaking point, and expose why** in the [[decision-log]]. Never silently adapt, never
blind-retry, never drop unmatched rows. A **slimmer heavy-feature set** — an individual heavy **column
absent** (as opposed to the **whole file** missing) — is **NOT** a structural break: the dependent built
feature is **skipped + logged** (*Conventions*; [[CLAUDE]] §10 schema contract), not failed.
[[adaptive-binding]] (inherited from [[data]]/[[eda]]) handles column-*name* differences; this policy
governs the *exceptional* case where the join (or a step) fails.

## What to log

Record in the [[decision-log]] (`decision_log_FE.jsonl` — the **runtime** decision log, distinct from the vault's `log.md`):

- The **join binding**: the R1 role used to join, the recognized heavy-feature files, the **match rate
  and unmatched-row counts** per track.
- The **ambiguous / data-tuned parameters chosen**, each **with rationale, doubts and reasoning about
  downstream consequences** (this is what makes the run traceable): the `N` of `has_transcription`;
  `time_slot`'s night/morning cut; the story-group **gap / Δ`C` thresholds**; **each semantic merge** of
  story-groups (low-confidence boundary → merge decision); the `holidays.Italy` **years** used.
- For **each source-dependent built feature**, whether it was **built or skipped** (and why): `has_human_face`
  (inline R9 ratios present/absent) and the heavy-derived features (`has_transcription` / `num_words` /
  `has_question` / sentiment / CTA / adjective features) when their heavy source column is absent on the deploy.
- The **per-track row-count reconciliation** against the EDA split.
- Any **fail-and-diagnose** trigger and any fallback applied (e.g. a worker pruned via `skip`).
- The forward-pointers handed to [[prep]] (deep transcription check, outliers) — recorded as deferred,
  not implemented.
