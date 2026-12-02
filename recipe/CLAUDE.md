# CLAUDE.md — Vault schema (LLM Wiki)

> This file is the **schema**: it tells the agent how the vault is structured, what the
> conventions are and which workflows to follow. It is the configuration file that turns the agent
> from a generic chatbot into a **disciplined wiki maintainer**. I (the agent) read it
> at the start of every session. You and I evolve it together over time.
>
> The vault layout and workflows follow the LLM Wiki pattern described by Andrej Karpathy
> (https://gist.github.com/karpathy/442a6bf555914893e9891c11519de94f).

## 0. Identity and language

- **You are my LLM Wiki agent.** Every interaction follows the schema in this file.
- **Vault language: English.** All pages, logs and commits in English.
- **You curate and direct; I do the work.** I write and maintain the `wiki/`. You bring the
  sources, explore, ask the questions. You (almost) never write the pages by hand.

## 1. Purpose of the vault — dual role

This vault has **two functions that physically coincide in the `wiki/` folder**:

1. **Second brain (LLM Wiki).** Personal, interconnected knowledge base that grows richer
   with every source ingested. Knowledge is *compiled once and kept up to date*, not
   re-derived at every question.
2. **First pillar of the agentic pipeline**: the "knowledge base (markdown only)" that the pipeline agents
   read — context, glossary, split rule, LLM categories/prompts and a `methodology.md`
   for each block. See [[overview]] for the project map.

Practical consequence: the wiki is organized **around the 6 blocks of the pipeline**, not by
generic categories. The `methodology.md` files are the operational deliverable the agents will use.

## 2. The three layers

| Layer | Folder | Who writes | Rule |
|---|---|---|---|
| **Raw sources** | `raw/` | Only you (drop) | **Immutable.** I read, never modify. Source of truth. |
| **Wiki** | `wiki/` | Only me | Pages generated/maintained by the LLM. You read, I write. |
| **Schema** | `CLAUDE.md` (this file) | You + me | Rules and conventions. Co-evolves over time. |

`index.md` and `log.md` (at the root) are the two navigation files (see §6).

> **Note (public copy).** The raw sources, `index.md`, `log.md` and `wiki/03-entities/` **are not part
> of the public copy** of this repository: the sections that describe them (§2, §3, §5, §6) remain as
> documentation of the workflow.

**Read boundary (hard rule) — two distinct boundaries.**

1. **Knowledge.** The *runtime pipeline* (the project's agents) reads **only `wiki/`** —
   **never `raw/`**. `raw/` is input **exclusive to the wiki maintainer** (me, during the
   build phase). Consequence: the raw sources — including the notebooks with the models already built —
   **cannot directly influence the agents**; what guides them is only the recipe
   distilled in `wiki/01-methodology/`. This is the bulwark against overfitting on your manual analysis.
2. **Data and hand-off.** The rule "reads only `wiki/`" applies to **knowledge**, **not** to
   **data artifacts**: the pipeline reads the original data from `pipeline-data/input/` (**read-only**) and
   reads/writes the artifacts — datasets, plots, models, dashboards, hand-off context files between
   blocks — in `pipeline-data/output/` **by path**. Path convention and the
   wiki ↔ output relationship: see §10.

## 3. Folder conventions

```
.
├── CLAUDE.md                 # this schema
├── index.md                  # content catalog (what is in the wiki)
├── log.md                    # chronological record (what happened and when)
├── raw/                      # immutable sources
│   └── assets/               # images, html, pdf, attachments of the sources
└── wiki/                     # everything I maintain
    ├── overview.md           # living synthesis/map of the project (evolving thesis)
    ├── glossary.md          # domain terms (influencer marketing + pipeline)
    ├── 00-blocks/           # one page per pipeline block (descriptive)
    ├── 01-methodology/       # the operational methodology.md files the agents read
    ├── 02-concepts/          # cross-cutting concepts (orchestrator, gate, split, ...)
    └── 03-entities/            # entities: agents, datasets, tools, targets, features
```

**File naming:** `kebab-case.md`, lowercase, in English. The `methodology.md` files follow the
pattern `<block>.methodology.md` (e.g. `eda.methodology.md`). Blocks are prefixed by
flow order: `data`, `eda`, `fe`, `prep`, `model`, `business`.

## 4. Page conventions

Every wiki page starts with **YAML frontmatter** (for Dataview and for orientation):

```yaml
---
type: block | methodology | concept | entity | source | overview | glossary
title: Readable title
tags: [pipeline/eda, domain/influencer]
status: draft | in-progress | consolidated
updated: 2026-06-04
---
```

- **Status:** `draft` = stub/placeholder with content still "to be filled in"; `in-progress` =
  content present but evolving (or that will gain detail as the pipeline grows);
  `consolidated` = stable concept and complete page, unlikely to change without a new source or
  decision. Keep the field **faithful**: a Dataview view by `status` is reliable only if the field is.
- **Links:** use Obsidian wikilinks `[[file-name-without-extension]]`. Link
  generously: a `[[link]]` to a page that does not exist yet is perfectly fine, it flags a
  page to be written in the future.
- **Citations:** when a claim derives from a source, cite the `raw/` file
  (e.g. *source: name-of-the-source*). Always distinguish what is **written in the
  source** from what is **my synthesis/inference**.
- **Contradictions:** if a new source contradicts an existing page, **do not
  overwrite silently**: flag it with a `> [!warning] Contradiction` block that reports the
  old claim, the new one, and the sources, then update.

## 5. Workflow — the three operations

### Ingest (conceptual `/ingest`)
When you bring a source into `raw/` and tell me to process it:
1. **I read** the source in full (if it has images: I read the text first, then view the assets).
2. **I discuss with you** the key takeaways before writing (unless you say "batch").
3. **I write/update** the affected wiki pages: source page (if needed), block pages,
   methodology, concepts, entities. A single source can touch 5–15 pages.
4. **I update `index.md`** (new pages / changes).
5. **I update cross-references** on the linked pages.
6. **I append to `log.md`** a line `## [YYYY-MM-DD] ingest | <title>`.

### Query (conceptual `/query`)
When you ask a question:
1. I first read `index.md` to find the relevant pages, then go into the pages.
2. I synthesize the answer **with citations** to the wiki pages and to the sources.
3. **Good answers are filed back into the wiki** as new pages (analyses, comparisons,
   connections). I propose it to you: a discovery must not vanish in the chat.
4. I append to `log.md` a line `## [YYYY-MM-DD] query | <question>`.

### Lint (conceptual `/lint`)
When you ask for a health-check of the vault, I look for: contradictions between pages, claims
superseded by more recent sources, orphan pages (no inbound links), concepts mentioned but
without a page of their own, missing cross-references, gaps that a web search could fill. I propose
new questions to investigate and new sources to look for. I append to `log.md`.

## 6. index.md and log.md

- **`index.md` is content-oriented.** Catalog of everything, each page with link + one-line
  summary, organized by category. I update it at every ingest. It is the first thing I read
  to answer a query.
- **`log.md` is chronological.** Append-only. Every entry starts with a constant prefix
  `## [YYYY-MM-DD] <op> | <title>` so it is parsable: `grep "^## \[" log.md | tail -5`.
  Allowed `op` vocabulary: **`ingest` · `query` · `lint`** (the three operations of §5) +
  **`setup`** (initialization/structure of the vault) · **`schema`** (change to `CLAUDE.md`/conventions) ·
  **`exception`** (circumscribed, authorized exception to a rule, e.g. an edit to a `raw/` file). A composite
  `op` is written with `+` (e.g. `schema + lint`).

## 7. Pipeline specifics

Context: agentic workflow that replicates on a **new dataset** the performance analysis of
sponsored content (influencer marketing). Deploy **without reconfiguration**: robustness,
reproducibility and traceability of decisions are top-priority goals.

**Core principle — replicate the methodology, not the values.** The recipe (feature
definitions, target, models, validation scheme) is fixed and documented in the `md` files. On the new
dataset only the *binding* changes: the agent semantically maps the new columns onto the expected roles.
See [[adaptive-binding]].

**Distilling the notebooks (recipe vs values).** The notebooks of the manual analysis go in
`raw/` (I read them natively, `.ipynb` with outputs included) and I distill them into the `methodology.md` files
capturing the **recipe** — feature/target definitions, model *families* and the why,
validation scheme, diagnostics — and **not** the fitted **values** (coefficients, optimized
hyperparameters, winning model, PCA loadings, scaling parameters, encoding maps), which must be
**re-derived** on the new dataset.

> **Domain lexicons ≠ fitted values.** **Linguistic/domain knowledge** resources — e.g.
> disclosure-hashtag blacklists, CTA keyword lists, stopword lists — are **recipe**, not
> values estimated from the data: they are **copied verbatim** into the `md` files and **not** re-derived (just as
> public holidays are not "re-derived": the *calendar* is fixed, only the **years** of the dataset change). The
> values to re-derive are only the **fitted/tuned** ones listed above (coefficients, hyperparameters,
> scaling, encoding, thresholds tuned on the data). Operational distinction in [[fe.methodology]]; verbatim FE
> lexicons in [[fe.lexicons]].

**Role of the `md` files vs code vs agent:** the `md` files (in `01-methodology/`) are documentation
written by you — instructions and rationale. The code runs on the data. The agent reads the `md` to
know *what/why*, **writes and runs the code** doing the binding, and checks its
results. Your notebooks serve to *write the `md` files well*, not to be run as they are.

**The 6 blocks** (each with a block manager that reads its own `methodology.md`):
[[data]] · [[eda]] · [[fe]] · [[prep]] · [[model]] · [[business]].
From EDA onward the work runs on **two tracks**: Stories (STO) and Reels/TikTok (TT-R).

**Cross-cutting:** [[orchestrator]] · [[validation-gates]] · [[decision-log]] ·
[[split-rule]] · [[deploy-policy]] · [[block-manager]].

**Deploy policy (decided):** when the new dataset is *structurally* different →
**fail-and-diagnose** (stop and diagnose the cause; never adapt autonomously nor retry
blindly). See [[deploy-policy]]; each block spells it out in the *Block-specific deploy policy* section.

> Note: the *pipeline's* `decision-log` (binding and choices of the agents at runtime) is a different thing
> from the *vault's* `log.md` (record of the wiki operations). See [[decision-log]].

## 8. Current status

Vault under **construction**. Descriptive pages of the blocks and concepts created by the first ingest
(the original project summary, not included in this repository). Methodologies in `01-methodology/`: **all six block methodologies
compiled** — [[data.methodology]], [[eda.methodology]], [[fe.methodology]], [[prep.methodology]],
[[model.methodology]], [[business.methodology]] (+ the companion [[fe.lexicons]]) — in English, like
the rest of the vault; **no stubs**. Catalog updated in
`index.md`; chronology of the operations in `log.md`. **Plan execution** (control-plane:
spawn, barriers, gates, inter-block sequence, fail-and-diagnose) is specified in **§11**.

## 9. Plan contract — plan-contract

Defined **only once** here and shared by all blocks. It is the structured object that every
**manager** returns and that the [[orchestrator]] **parses to spawn the workers** (the manager does not
spawn — see [[block-manager]]). Without this contract the routing and the
[[validation-gates|gates]] are not deterministic. Every block `methodology.md` points
to it instead of re-describing the plan in words.

### Canonical schema (JSON)

```json
{
  "block": "DATA | EDA | FE | PREP | MODEL | BA",
  "binding": {
    "<actual_column_name>": "<role, e.g. R1..R10 or role label>"
  },
  "gate_ref": "<wikilink to the anchor of the *Validation gate* section of the block's methodology, e.g. [[fe.methodology#Validation gate]]>",
  "workers": [
    {
      "id": "<worker id>",
      "model": "haiku | sonnet | opus",
      "role_ref": "<wikilink with anchor to the sub-section of the single worker in the block's methodology, e.g. [[data.methodology#data-2]]>",
      "inputs": ["<path or upstream artifact>"],
      "outputs": ["<produced path>"],
      "depends_on": ["<id of another worker>"],
      "skip": false
    }
  ],
  "fallbacks_applied": ["<description of each adaptive fallback applied in binding/planning>"],
  "status": "OK | BLOCKED | FAILED",
  "reason": "<mandatory if status != OK; absent or empty if OK>"
}
```

Field notes:
- **block** — id of the block that produced the plan.
- **binding** — the map `{ actual_column: role }`. In **DATA** it is **inferred** by the manager via
  [[adaptive-binding]]; in the **downstream** blocks (EDA→BA), which **do not re-bind**, it is the **role_map
  inherited from upstream, copied over by pass-through** (not re-inferred), so every plan stays self-contained.
- **gate_ref** — **per-block** pointer to the *Validation gate* section of the block's
  `methodology.md` (analogous to `role_ref`, but **per-block** instead of per-worker). The [[orchestrator]] **follows** it after
  the terminal worker to apply the gate (§11): the checks stay **single-source** in the methodology, the
  plan carries only the pointer.
- **workers[].model** — one of `haiku | sonnet | opus`, chosen according to the capability the role requires.
- **workers[].role_ref** — **per-worker** anchor: points to the **sub-section dedicated to the single
  worker** in the block's `*.methodology.md` (e.g. `[[data.methodology#data-2]]`), **not** to the
  generic roles section. From there, via the *Procedure*, the how-to is reached.
- **workers[].inputs / outputs** — paths (or upstream artifacts) read and produced by the worker;
  path convention in the data workspace: §10.
- **workers[].depends_on** — ids of the workers that must complete first (serial constraint); empty list = no dependency (parallel).
- **workers[].skip** — `true` when the manager decides not to run that worker (role not
  applicable on this dataset); it must always be justified in `fallbacks_applied`.
- **fallbacks_applied** — trace of the adaptive deviations from the nominal recipe; feeds the [[decision-log]].
- **status / reason** — `OK` = executable plan; `BLOCKED` = an expected input is missing or ambiguous
  ([[deploy-policy]], fail-and-diagnose); `FAILED` = the manager could not produce a
  valid plan. `reason` is **mandatory** when `status != OK`.

### Filled-in example (DATA block — illustrative, values not frozen)

```json
{
  "block": "DATA",
  "binding": {
    "post_id": "R1",
    "creator_name": "R2",
    "profile_url": "R2",
    "creator_gender": "R3",
    "audience": "R3",
    "content_type": "R4",
    "post_datetime": "R5",
    "caption": "R6",
    "reach": "R7",
    "brand_name": "R8",
    "video_duration_sec": "R9"
  },
  "gate_ref": "[[data.methodology#Validation gate]]",
  "workers": [
    {
      "id": "data-1",
      "model": "sonnet",
      "role_ref": "[[data.methodology#data-1]]",
      "inputs": ["wiki/ (excl. 01-methodology/)"],
      "outputs": ["pipeline-data/output/findings/DATA_domain_digest.md"],
      "depends_on": [],
      "skip": false
    },
    {
      "id": "data-2",
      "model": "sonnet",
      "role_ref": "[[data.methodology#data-2]]",
      "inputs": ["pipeline-data/input/csv/<tabular_file>"],
      "outputs": ["pipeline-data/output/findings/DATA_schema.yaml"],
      "depends_on": [],
      "skip": false
    },
    {
      "id": "data-3",
      "model": "haiku",
      "role_ref": "[[data.methodology#data-3]]",
      "inputs": ["pipeline-data/input/video/"],
      "outputs": ["pipeline-data/output/findings/DATA_video_linkage.md"],
      "depends_on": [],
      "skip": false
    },
    {
      "id": "summary",
      "model": "sonnet",
      "role_ref": "[[data.methodology#summary]]",
      "inputs": ["pipeline-data/output/findings/DATA_domain_digest.md", "pipeline-data/output/findings/DATA_schema.yaml", "pipeline-data/output/findings/DATA_video_linkage.md"],
      "outputs": ["pipeline-data/output/findings/DATA_context.md"],
      "depends_on": ["data-1", "data-2", "data-3"],
      "skip": false
    }
  ],
  "fallbacks_applied": [
    "Bound 'audience' to R3 (audience size) via synonym of the expected follower-count role label"
  ],
  "status": "OK"
}
```

> Note: `DATA_schema.yaml` (output of `data-2`) is **transient** — `summary` folds it into the
> YAML block of `DATA_context.md`, the **single source of truth** of the schema read by [[eda]] (see *Expected
> outputs* in [[data.methodology]]).

## 10. Data workspace (`pipeline-data/`)

Besides the Obsidian vault there is a **sibling folder, separate from the vault**:
`pipeline-data/`. It is the **data workspace** (second pillar — see [[overview]], [[data-folder]]):
the vault is the **recipe** (knowledge), this folder is the **ingredients and the artifacts**
(data). It is **interchangeable at deploy**: it is enough to point to a new `pipeline-data/` with the **same
structure**, without touching code or methodology. Documentation: [[data-folder]] and the repository
`README`.

### Path convention

**Vault** paths are relative to its root (`wiki/`, `raw/`); **data workspace** paths
are prefixed with `pipeline-data/`.

```
pipeline-data/
├── input/                # ORIGINAL DATA — immutable, placed by the user/team, the pipeline only READS THEM
│   ├── csv/              # tabular datasets
│   │   └── heavy_features/   # HEAVY features precomputed OFFLINE by the team (3rd input type) — joined in FE on R1
│   └── video/            # .mp4 files
└── output/               # GENERATED ARTIFACTS of the pipeline — regenerable (Claude's workspace)
    ├── data/             # intermediate/final datasets, STO/TT-R splits, .parquet
    ├── findings/         # hand-off context files (e.g. DATA_context.md) + runtime decision-log (decision_log_<BLOCK>.jsonl, one per block)
    ├── plots/            # EDA plots and charts
    ├── models/           # model outputs
    └── dashboard/        # final BA deliverables: PDF report (report.pdf) + HTML dashboard (dashboard.html)
```

**Three input types (not two).** Besides the tabular dataset (`input/csv/`) and the video corpus
(`input/video/`), there is a **third input type**: the **heavy-feature files** precomputed
**offline by the team** (cleaned/translated IT+EN text, facial features, video summaries, audio features,
similarity indices, creator categories, etc.), in `input/csv/heavy_features/`. They are **immutable
and read-only** like the other inputs: the [[fe]] block **joins** them onto the split data via the
join-key role (R1) — **it does not recompute them**. At deploy the team **re-runs them offline** on the new dataset and
reloads the updated files (so the heavy components are re-derived outside the pipeline, without
inheriting old values — consistent with §7). If a heavy file is missing **entirely** or the join on R1 does not
reconcile → **fail-and-diagnose** (see [[fe.methodology]], [[data-folder]]).

**Schema contract of the heavy files — fixed names · optional presence.** Two **distinct** things:

1. **Names = fixed contract.** Unlike the tabular dataset — whose column *names* change and are
   resolved by **role** via [[adaptive-binding]] — in the heavy files **only the join-key (R1) is resolved
   by role**; all the **other content columns** (`transcription`, `cleaned_*_it/_en`,
   `creator_category`, `archetype_hook_code`, `tone_*`, BERT-5, audio, similarity…) have **stable
   literal names**, part of the contract that the team **preserves when it re-runs the heavy files offline**
   (just as the lexicons are *verbatim*, §7). They need to be fixed because the [[fe]] recipes use them **by name**.
2. **Presence = optional.** A deploy can bring a **leaner set of heavy features**: a heavy column that is
   **absent is not an error**. If it **feeds a built feature** → that feature is **skipped
   and logged** (conditional-skip, the same pattern as R9 / `has_human_face`); if it is **pass-through**
   (BERT-5, tone, audio, similarity, hook…) → it simply **does not appear downstream**. **fail-and-diagnose
   remains reserved** for **structural** failures (files/folder entirely absent, **join on R1 that does not
   reconcile**, rows not preserved, track emptied) — **not** for a reduced set. Operational detail
   in [[fe.methodology]].

### Wiki ↔ output relationship (single source of truth)

*(Project decision, 2026-06-04.)* The **artifacts** (datasets, plots, models, dashboards and the
**hand-off context files** between blocks) have their **single source of truth in
`pipeline-data/output/`**, which is also Claude's workspace. The **wiki does not duplicate artifacts**:
it receives only **knowledge** (insights/findings) as markdown pages that **refer by link** to the
artifacts in `output/`. **No duplicated files** between `output/` and `wiki/`.

- At the **end of a run**, a controlled **`results-ingest`** step folds the results into the wiki as
  knowledge pages (findings/insights) with the **links** to the artifacts in `output/`. It is
  an **explicit exception** to the rule "only the maintainer writes the wiki" (§0, §2): **only**
  during `results-ingest` is writing into the wiki by the pipeline allowed.
- **Every other pipeline agent does NOT write into the wiki** — it writes exclusively in
  `pipeline-data/output/` by path.

## 11. Plan execution — orchestrator (control-plane)

How the **plan** (§9) is **executed**. The [[orchestrator]] is the **deterministic control-plane** (the
*engine*): distinct from the project's LLM agents (the **managers** plan, the **workers** execute), it does **not** read the `methodology.md` files for domain logic — it executes what the §9 plan
declares. Its only **judgment surface** is *fail-and-diagnose* and the context hand-off.
[[orchestrator]] remains the descriptive page; **this section is the authoritative spec**.

### 11.1 Pipeline DAG (inter-block topology)

Just as the **Worker DAG** is the *intra*-block topology (fixed, copied into `depends_on`), the **Pipeline DAG**
is the *inter*-block topology: **fixed**, it does not change with the dataset.

```text
# Pipeline DAG — fixed inter-block topology. Start = DATA; a deterministic gate between consecutive blocks.
DATA →[gate]→ EDA →[gate]→ FE →[gate]→ PREP →[gate]→ MODEL →[gate]→ BA
```

- **Start = DATA**; **linear** order; a [[validation-gates|gate]] between every pair of consecutive
  blocks (it is the *Validation gate* of the **upstream** block, applied before moving on to the
  next one).
- The **×2 tracks** (STO, TT-R) live **inside** every block from [[eda]] onward ([[split-rule]]) — the
  inter-block axis stays linear.
- The `generated_for:` in the frontmatter of every context-file (e.g. `generated_for: EDA`) is a **redundant
  cross-check** of this topology, not its source: the source is here.
- **End of pipeline.** After the **BA gate** (terminal block) the DAG **ends**. A **controlled
  post-pipeline** step — **`results-ingest`** (§10) — folds the results into the wiki as knowledge pages with
  **links** to the artifacts in `output/`. **It is not a block** of the Pipeline DAG (no manager/gate of its own): it is
  the only wiki write allowed by the pipeline (§0, §2, §10).

### 11.2 Per-block loop

For every block in the Pipeline DAG the orchestrator runs:

```text
1. SPAWN the block's Manager (the only "by hand" spawn; everything else comes from the plan).
2. RECEIVE the PLAN (§9). If plan.status != OK → fail-and-diagnose (§11.5). Otherwise continue.
3. SPAWN the workers according to `depends_on` (§11.3): parallel where `[]`, barrier at the fan-ins.
4. When the TERMINAL worker completes → apply the GATE following `plan.gate_ref` (§11.4).
5. gate FAIL → fail-and-diagnose (§11.5).  gate PASS → advance to the next block of the Pipeline DAG.
# Cross-cutting for the whole loop: checkpoint · context-window hand-off · 5h limit (§11.6).
```

### 11.3 Barriers & parallelism

The orchestrator reads parallelism **only** from the plan's `depends_on` edges (copied from the Worker DAG —
§9, [[block-manager]]): it spawns a worker **as soon as all** of its `depends_on` are completed; a
worker with `depends_on: []` starts immediately (parallel fan-out); a **fan-in** worker waits for **all**
its predecessors (barrier). It does not infer the order from the prose of the *Playbooks* (that prose explains the *why*).

### 11.4 Applying the gate

The [[validation-gates|gate]] is **a step of the orchestrator, not a worker**. It applies it as follows:
1. It follows `plan.gate_ref` (§9) → the *Validation gate* section of the block's `methodology.md`.
2. It applies every **deterministic** check listed there against the **produced artifacts** (the context-file +
   the parquet files) and, where needed, the [[decision-log]] (for the "pass/fail **given** the tuned and
   logged parameter" checks, e.g. the `N` of `has_transcription`).
3. **Pass** → advance. **Fail** → fail-and-diagnose.

The gate rules are **not** duplicated in the plan nor here: they stay **single-source** in the methodology; the
plan carries only the pointer (`gate_ref`), this section says **how** to follow it.

### 11.5 Fail-and-diagnose

The orchestrator's only **judgment** surface, governed by [[deploy-policy]]: as soon as a trigger fires
— `plan.status != OK`, a failed **gate**, or a worker's **error** — the orchestrator **stops**, isolates
the breaking point, **exposes its why** in the [[decision-log]], and does **not** resume until there is a
diagnosis. **Never** a blind retry, **never** silent autonomous adaptation.

### 11.6 Cross-cutting

- **Checkpoints** along the flow (resume without redoing).
- **Context-window hand-off:** when the context fills up, hand over (consistent with the
  session-based nature of the runtime).
- **5h limit** on execution.
