---
name: data-skill
description: Deterministic helper toolkit for the DATA block of the agentic pipeline. Use ONLY when the pipeline-manager/pipeline-worker/pipeline-gate agent is executing the DATA block. Provides schema inspection of the tabular input + video corpus, adaptive binding scaffolding (infer columns -> roles R1-R10 with R7 sub-roles awareness/engagement/conversion and R8 brand/industry), video-linkage, and a deterministic emitter for DATA_context.md (machine-readable schema block). DATA is the ONLY block that infers the binding. Do not use outside the pipeline.
allowed-tools: Read, Write, Edit, Bash, Glob
---

# data-skill — DATA block

Deterministic "how" for the DATA block. The "what/why" is the single source of truth in the vault: `recipe/wiki/01-methodology/data.methodology.md`. This skill points to it and provides reusable, self-checking code — it **never restates domain rules**, and when this file and the methodology disagree, **the methodology wins**.

DATA is the **first** block and the **only** block that *infers* the role binding. Everything downstream (EDA → FE → PREP → MODEL → BA) inherits `role_map` from the `DATA_context.md` this block emits and never re-binds. So DATA's job is singular: **understand the inputs correctly, then freeze that understanding into a clean, machine-readable contract.** If DATA mislabels a column, every later block inherits the error. Comprehension first, emission second.

## Hard rules (non-negotiable — keep the pipeline coherent)

- Read the recipe **and the domain context** from `wiki/` only (**never `raw/`** — that is the maintainer's input, off-limits to the runtime pipeline, CLAUDE.md §2); resolve columns **by role**, never by hard-coded name.
- **Replicate the methodology, not the values**: no fitted/old values; data-tuned choices made at runtime and logged.
- Emit `DATA_context.md` via the deterministic emitter (machine-readable block complete + self-checked) — never free-hand the YAML.
- **fail-and-diagnose** on structural breaks; conditional-skip (+log) for an optional source missing. Log every binding choice to `decision_log_DATA.jsonl`.

## When to use

Only when a pipeline-* agent (manager/worker/gate) executes the DATA block of the pipeline. Do not use outside that context.

## The DATA block is a 4-worker DAG — which tool each worker runs

The methodology defines a fixed topology (`data-1 ∥ data-2 ∥ data-3 → summary`). Each worker is a **separate spawned process** that materializes its artifact in `pipeline-data/output/findings/`; `summary` folds the three into `DATA_context.md`. This skill provides one tool per deterministic step:

| Worker | role_ref | Tool here | Contract artifact (its `outputs`) |
|--------|----------|-----------|-----------------------------------|
| **DATA Manager** | — | `scripts/profile_dataset.py` (binding inspection aid) | the PLAN (CLAUDE.md §9) |
| **data-1** | `[[data.methodology#data-1]]` | *(no script — prose synthesis)* read `wiki/` domain pages and write the digest | `DATA_domain_digest.md` |
| **data-2** | `[[data.methodology#data-2]]` | `scripts/profile_dataset.py` then `scripts/emit_data_schema.py` | `DATA_schema.yaml` |
| **data-3** | `[[data.methodology#data-3]]` | `scripts/inventory_videos.py` | `DATA_video_linkage.md` |
| **summary** | `[[data.methodology#summary]]` | `scripts/emit_data_context.py` | `DATA_context.md` |

> `DATA_schema.yaml` and `DATA_video_linkage.md` are **transient** intermediate artifacts folded into `DATA_context.md` by `summary`; the **authoritative schema** read by EDA is the machine-readable block inside `DATA_context.md` §2 (data.methodology *Single source of truth*). A `.json` sidecar (`DATA_schema.json`, `video_linkage_DATA.json`) is written next to each so `summary` folds them without re-reading the dataset.

## Inputs this block reads

| Source | Location (convention) | Read by | If absent |
|--------|----------------------|---------|-----------|
| Recipe (methodology) | `recipe/wiki/01-methodology/data.methodology.md` | manager (domain logic) | fail-and-diagnose |
| Role schema | `recipe/wiki/` (CLAUDE.md §9 role contract) | manager | fail-and-diagnose |
| **Domain context** | `recipe/wiki/` (overview, glossary, `00-blocks/`, `02-concepts/` — **excl. `01-methodology/`**) | `data-1` | conditional-skip + log (digest is thinner) |
| Tabular input | `pipeline-data/input/csv/` — the **single** tabular file | `data-2`, manager | fail-and-diagnose |
| Video corpus | `pipeline-data/input/video/` (`.mp4` keyed by R1) | `data-3` | conditional-skip + log |

> **`raw/` is never read by the pipeline** (CLAUDE.md §2). Domain context that must inform `data-1` lives in `wiki/`; if a needed domain page is not yet in `wiki/`, the digest is thinner and that is logged — it is **not** a reason to read `raw/`.

## The job, in order

A **comprehension phase** (mostly reasoning, helped by deterministic profiling) then an **emission phase** (fully deterministic). Never emit before you understand.

### 0. Preflight — start-conditions check (the DATA Manager runs this during planning)

```bash
python3 scripts/preflight.py --data-root <pipeline-data>
```
Read-only, deterministic: certifies the deploy is launchable BEFORE any worker is spawned — base tabular file present and non-empty; every heavy file carries a unique R1 `filename` (normalized, dtype-proof); base↔heavy key-overlap estimate; expected tracks vs the base content-type levels (single-track deploys are legitimate and reported as such); video-corpus match estimate. It also reads `input/DEPLOY_NOTES.md` and reports whether its `applies_when` fingerprint matches the current input (if not, the notes are to be ignored and logged). Writes `findings/preflight_report.json`; **exit 2 = hard failure → the manager returns `status: BLOCKED` with the reason** (fail-and-diagnose at planning time, not mid-pipeline). Warnings are planning context (e.g. prune the absent track's workers via `skip`), never fatal.

### 1. Profile the tabular input (comprehension aid)

```bash
python3 scripts/profile_dataset.py --input <pipeline-data/input/csv/THE_TABULAR_FILE> --out profile_DATA.json
```
Per column: name, dtype, non-null / `n_missing` / `pct_missing`, `n_unique`, sample values, cheap structural hints (id-like, binary, categorical, numeric, datetime-like, mixed-type-numeric). **Descriptive only** — assigns no roles, fits nothing. This is your evidence base. *(Point `--input` at the one DATA tabular file the manager identified — not the heavy-feature CSVs in `heavy_features/`, which belong to FE.)*

### 2. Read meaning + decide the binding (the part only the model can do)

Profiling gives *shape*, not *meaning*. Read `data.methodology.md`, the role contract, and the `wiki/` domain pages, then for each column answer: **(1) meaning** (its real-world referent in the words of the domain context), **(2) role** R1–R10 — **encode the R7 sub-role and the R8 sub-type INTO the role value** (`R7-awareness` / `R7-engagement` / `R7-conversion`; `R8-brand` / `R8-industry`), since downstream binds the rate target by sub-role; **(3) implications** (numerator/denominator pairs, sibling KPIs, join key, split column); **(4) NaN semantics** (structural vs genuine — DATA reads, PREP resolves). Write the result to `role_map_DATA.json` and log each choice (see `references/binding.md` for the catalogue + the exact JSON shape).

### 3. Materialize the recognized schema (`data-2`) and the video linkage (`data-3`)

```bash
python3 scripts/emit_data_schema.py --input <THE_TABULAR_FILE> --role-map role_map_DATA.json \
  --out   <.../output/findings/DATA_schema.yaml> --json-out <.../output/findings/DATA_schema.json> \
  --decision-log <.../output/findings/decision_log_DATA.jsonl>

python3 scripts/inventory_videos.py --videos <.../input/video> --dataset <THE_TABULAR_FILE> \
  --r1-col <name-of-R1-key> \
  --out <.../output/findings/DATA_video_linkage.md> --json-out <.../output/findings/video_linkage_DATA.json> \
  --decision-log <.../output/findings/decision_log_DATA.jsonl>
```
`emit_data_schema.py` computes the role-annotated schema, the recognized split basis (R4 levels → tracks + differential KPI availability), and the recognized anomalies — all deterministic from the data + binding. `inventory_videos.py` auto-picks filename-vs-stem matching by coverage (logged); a video folder absent → conditional-skip; videos present but **0% R1 linkage → fail-and-diagnose**.

### 4. Emit `DATA_context.md` deterministically (`summary`, + self-check)

```bash
python3 scripts/emit_data_context.py \
  --domain-digest  <.../output/findings/DATA_domain_digest.md> \
  --schema-json    <.../output/findings/DATA_schema.json> \
  --video-linkage  <.../output/findings/video_linkage_DATA.json> \
  --status OK \
  --out <.../output/findings/DATA_context.md> \
  --decision-log <.../output/findings/decision_log_DATA.jsonl>
```
The emitter **folds** the three worker artifacts into the exact contract — YAML frontmatter (`block/status/generated_for: EDA/artifacts`) + the **five fixed sections** in order (`## 1. Domain digest` → `## 2. Role-annotated schema` → `## 3. Video inventory & linkage` → `## 4. Recognized split basis` → `## 5. Structural notes / anomalies`), with the machine-readable schema block in §2 (`role_map` as a `{column: role}` mapping, `row_count`, `join_key`, `join_key_unique`, `columns[].{name,dtype,non_null}`, `anomalies`). Before writing it runs a **self-check that mirrors the DATA gate** (frontmatter + 5 sections + machine keys + required roles bound incl. both ends of the R7 rate + unique R1 + R4 levels mapped with **≥1 non-empty track** — single-track deploys are legitimate, data.methodology). If the self-check fails it **refuses to write** and prints why — converting the old "summary emits a malformed block" bug class into a deterministic, caught error.

> **Contract alignment.** The section headings, frontmatter keys, machine-block keys, and required-role set are pinned as top-of-file constants in `emit_data_context.py` (`SECTION_HEADINGS`, `REQUIRED_FM_KEYS`, `MACHINE_KEYS`, `REQUIRED_ROLES`) and the valid role set in `emit_data_schema.py` (`VALID_ROLES`). These are the single point of alignment with `data.methodology.md` — if the recipe changes, change them here and nowhere else; never silently diverge.

## fail-and-diagnose vs conditional-skip

- **fail-and-diagnose** (stop + diagnose, never blind-retry): recipe/role-schema missing, tabular input missing or not a single file, a **required** role unbindable (R1, R2, R4, R5, R8-brand, R8-industry, an R7-awareness denominator + an R7-engagement/conversion numerator), R1 missing/non-unique, R4 levels unmappable or NO track non-empty (a single empty track is a logged condition, not a failure), video corpus present-but-0%-linkage, emitter self-check failing.
- **conditional-skip + log**: an *optional* source absent (a `wiki/` domain page not yet ingested, the video folder absent, optional R9 features absent). Log to `decision_log_DATA.jsonl` and proceed.

## What this skill provides

- `scripts/profile_dataset.py` — descriptive schema/NaN profiler (assigns no roles, fits nothing).
- `scripts/emit_data_schema.py` — `data-2`: role-annotated schema + recognized split basis + anomalies → `DATA_schema.yaml` (+ `.json`).
- `scripts/inventory_videos.py` — `data-3`: raw-video inventory + R1 linkage (auto match-mode, conditional-skip/fail-and-diagnose) → `DATA_video_linkage.md` (+ `.json`).
- `scripts/emit_data_context.py` — `summary`: deterministic `DATA_context.md` emitter with a gate-mirroring self-check + a `log_decision()` helper appending to `decision_log_DATA.jsonl`.

See `references/binding.md` for the role catalogue (R1–R10, R7 sub-roles, R8 sub-types), the `role_map_DATA.json` shape, and worked examples of reading meaning / implications / NaN semantics.
