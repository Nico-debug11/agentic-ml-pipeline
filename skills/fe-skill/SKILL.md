---
name: fe-skill
description: Deterministic helper toolkit for the FE (feature engineering) block of the agentic pipeline, on two tracks (STO/TT-R). Use ONLY when a pipeline-* agent is executing the FE block. Provides join-on-R1 + reconciliation with the heavy-feature files, the light-feature builders (generic flags, temporal/holiday, story-group core, text), conditional-skip for absent sources, verbatim lexicon loading (fe.lexicons.md), and the deterministic FE_context.md emitter that computes target_candidate as a pure function of the R7 sub-role (true iff R7-engagement/R7-conversion; R7-awareness=false) with a built-in self-check. Do not use outside the pipeline.
allowed-tools: Read, Write, Edit, Bash, Glob
---

# fe-skill — FE block

Deterministic "how" for FE. Single source of truth: `recipe/wiki/01-methodology/fe.methodology.md` (+ `fe.lexicons.md` verbatim). This skill points to them and provides reusable, self-checking code — it **never restates the domain rules**, and when this file and the methodology disagree, **the methodology wins**.

FE is where the historic bug lived: a summary-worker re-deriving `target_candidate` and occasionally marking an **R7-awareness denominator** (e.g. `reach`) as a target. This skill removes the possibility at the source — `target_candidate` is computed by **one pure function** and re-verified by the emitter's self-check. If FE's gate passes without hand-patching, the bug class is dead.

## Hard rules (non-negotiable)

- Inherit role_map from `EDA_context.md`; **no re-bind**; resolve by role.
- Heavy-feature files: join the **R1 key by role**; match every other column by its **fixed literal name** (schema contract); **optional presence** -> skip+log if it feeds a built feature.
- **`target_candidate` = (role in {R7-engagement, R7-conversion})**; `false` for R7-awareness and non-R7. NEVER `role.startswith("R7")`. **Self-check before writing** FE_context.md.
- Lexicons verbatim; holiday calendar regenerated for the dataset years; tuned thresholds chosen at runtime + logged to `decision_log_FE.jsonl`.
- fail-and-diagnose only on structural breaks (file/folder missing, R1 join not reconciling, rows not preserved).

## When to use

Only when a pipeline-* agent executes the FE block of the pipeline. Do not use outside that context.

## The FE block is a 5-worker, two-track DAG — which tool each worker runs

The methodology fixes the topology `fe-join-{sto,ttr} → fe-build-{sto,ttr} → fe-summary`. Each worker is a **separate spawned process** materializing its artifact in `pipeline-data/output/`; the transient `*_joined`/`*_built` parquet are the inter-worker handoffs; `fe-summary` promotes to the final `*_fe.parquet`.

| Worker | role_ref | Tool here | Contract artifact (its `outputs`) |
|--------|----------|-----------|-----------------------------------|
| **FE Manager** | — | *(planning)* read role_map + inspect heavy files → plan + `model` per worker | the PLAN (CLAUDE.md §9) |
| **fe-join-sto** | `[[fe.methodology#fe-join-sto]]` | `scripts/join_heavy.py` | `data/stories_joined.parquet` |
| **fe-join-ttr** | `[[fe.methodology#fe-join-ttr]]` | `scripts/join_heavy.py` | `data/reels_tiktok_joined.parquet` |
| **fe-build-sto** | `[[fe.methodology#fe-build-sto]]` | `scripts/build_fe_track.py --track STO` | `data/stories_built.parquet` (STO features) |
| **fe-build-ttr** | `[[fe.methodology#fe-build-ttr]]` | `scripts/build_fe_track.py --track TT-R` | `data/reels_tiktok_built.parquet` (TT-R features) |
| **fe-summary** | `[[fe.methodology#fe-summary]]` | `scripts/emit_fe_context.py` | `data/{stories,reels_tiktok}_fe.parquet`, `findings/FE_context.md` |

> `*_joined`/`*_built.parquet` are **transient**; the authoritative feature inventory read by PREP is the machine-readable block inside `FE_context.md` §1, and the two `*_fe.parquet` are the authoritative data. **No re-bind anywhere** — the inherited role_map flows from `EDA_context.md` via the plan binding.

## Design decisions baked into this skill

- **`target_candidate` is one pure function** (`scripts/inherit_and_target.py:target_candidate`) with a `--selftest`. **The role value carries its R7 sub-role suffix** (`R7-awareness`/`R7-engagement`/`R7-conversion`), so the rule is `role in {"R7-engagement","R7-conversion"}` — a single-arg function, **never** `role.startswith("R7")` (which flags the awareness denominator) and **never** `role=="R7"` (the bare bucket never occurs — roles are suffixed). The emitter recomputes it and refuses to write if a stored value disagrees or an R7-awareness column is `true`. This is the bug-killer.
- **FE stays pure on leakage.** Features are *built* here; deciding which to exclude from a target (numerator/denominator/sibling KPI) is **MODEL's job inside CV**. FE only records each feature's **origin** (built / heavy_input / inherited_eda).
- **Heavy-file presence is optional, not strict.** A missing **file/folder** → conditional-skip (light-only); an expected **column absent** → skip+log the feature it feeds; **extra / pass-through** heavy columns (BERT-5, tone, audio, similarity, hook, …) are **carried through, never a failure**. `fail-and-diagnose` is for structural breaks only (R1 not unique, join not reconciling, rows not preserved).
- **The build is fully deterministic — no LLM plan, no worker NLP.** `build_fe_track.py` implements the whole §3a–3e recipe (incl. all TextBlob sentiment/POS, emoji counts, word-token counts, regex tag/CTA counts) and computes its data-tuned thresholds as fixed functions of the data, so re-running FE yields **byte-identical** artifacts. The historic non-determinism (worker-authored `fe_plan.json`, hand-coded NLP, a `has_transcription` N that drifted between runs, pass-through bookkeeping that came and went) is gone. The lower-level `build_features.py` primitives are imported by the driver, not invoked by an improvised plan.
- **Holidays: Italy only**, regenerated for the dataset's actual years.

## The job, in order

### 1. Inherit the binding and compute targets (the bug-killer)

```bash
python3 scripts/inherit_and_target.py --eda-context <.../findings/EDA_context.md> \
  --out fe_targets.json --selftest
```
Lifts `role_map` from `EDA_context.md` §1 verbatim (no re-bind) and attaches `target_candidate` via the single pure function. `--selftest` asserts R7-awareness→false, R7-engagement/conversion→true, non-R7→false **before** any output. If the rule is ever broken it aborts.

### 2. Load lexicons verbatim (hash-guarded)

```bash
python3 scripts/load_lexicons.py --lexicons <wiki/01-methodology/fe.lexicons.md> \
  --out fe_lexicons.json --lockfile fe_lexicons.lock
```
Extracts `sponsored_tags` (set-membership blacklist) and `cta_keywords_it` (regex patterns) **verbatim** from their Python-literal blocks (comment-aware: inactive commented entries excluded), and writes a sha256 lockfile. A later hash change → **stop** (a lexicon edit is a deliberate methodology change).

### 3. Join the heavy-feature files per track (reconciling)

```bash
python3 scripts/join_heavy.py --base <.../output/data/stories.parquet> \
  --heavy-dir <.../input/csv/heavy_features> --r1-col <R1-name> \
  --out <.../output/data/stories_joined.parquet> \
  --report <.../output/findings/join_report_FE_sto.json>
```
Left-joins every heavy file on the **R1 key (by role)**, **preserves the base row count**, records match_rate / unmatched. Missing folder → conditional-skip (light-only); R1 not unique / row count changed → fail-and-diagnose. (Run once per track; TT-R uses `reels_tiktok.parquet` → `reels_tiktok_joined.parquet` → `join_report_FE_ttr.json`.)

> **Write the report to the canonical `output/findings/join_report_FE_{sto,ttr}.json`.** It is the **authoritative join reconciliation artifact** the terminal `fe-summary` reads verbatim (and that the FE gate cross-checks). If it is absent, `fe-summary` **refuses to emit** — it must never fabricate a perfect-join `1.0 / 0`. (`sto` for the stories base, `ttr` for `reels_tiktok`.)

### 4. Build the features — ONE deterministic script per track (no plan, no worker NLP)

`build_fe_track.py` implements the **entire** `fe.methodology.md` §3a–3e recipe end-to-end, deterministically. Run it as-is — **do NOT author an `fe_plan.json` and do NOT hand-code any NLP**: every feature (temporal, holiday, time_slot, flags, rolling counts, story-group core-or-pass-through, and ALL text/sentiment — `num_words`, `has_transcription`, `has_question`, `length`, `n_of_unique_tags`, `n_of_emojis`, `n_of_not_adv_hashtags`, `cta_count`/`has_cta_in_caption`/`question_count`, `adj_*`, `mood_score`/`personal_score`) is built inside the script. This is the reproducibility fix: two runs on the same input produce **byte-identical** `_built.parquet` + manifest.

```bash
python3 scripts/build_fe_track.py --track <STO|TT-R> --joined <..._joined.parquet> \
  --join-report <.../findings/join_report_FE_{sto,ttr}.json> --lexicons fe_lexicons.json \
  --eda-context <.../findings/EDA_context.md> \
  --out <..._built.parquet> --manifest <.../findings/feature_manifest_FE_{sto,ttr}.json> \
  --decision-log <.../findings/decision_log_FE.jsonl>
```
It resolves sources by role + heavy contract-name; **data-tuned params are deterministic functions of the data** (`has_transcription` N = round(q25 of positive letter-token counts); `time_slot` cut = conventional 0/7; holiday years = those observed) so they are reproducible *and* logged; **conditional-skips** any feature whose source is absent; and **detects pass-through** (story-group ids, `num_words`, `days_since_*` already present from the heavy join → `heavy_input`, not rebuilt). Every step asserts the R1 key + row count unchanged. The lower-level primitive toolkit (`build_features.py`) is still imported by this driver and remains available, but the worker runs **`build_fe_track.py`**, not an improvised plan.

### 5. Emit FE_context.md (fan-in, promote, + self-check)

```bash
python3 scripts/emit_fe_context.py --sto-built <stories_built.parquet> \
  --ttr-built <reels_tiktok_built.parquet> --eda-context <.../findings/EDA_context.md> \
  --data-out-dir <.../output/data> \
  --sto-join-report <.../findings/join_report_FE_sto.json> \
  --ttr-join-report <.../findings/join_report_FE_ttr.json> \
  --out <.../output/findings/FE_context.md> --decision-log <.../findings/decision_log_FE.jsonl>
```
**Reads** the two `_built` parquet + `EDA_context.md` (inherited role_map + EDA-split row counts) **+ each track's join report** (the `--*-join-report` flags; if omitted, auto-discovered at the canonical `findings/join_report_FE_{sto,ttr}.json` written by `fe-join-*`), classifies each column (`inherited_eda` if inherited / `built` if an FE family / `heavy_input` otherwise), **promotes** `_built → _fe`, and folds everything into the exact contract: frontmatter (`block/status/generated_for: PREP/tracks/artifacts`) + the **five fixed sections** (`## 1. Feature inventory per track` → `## 2. Join & build reconciliation` → `## 3. Missing-value / flag map` → `## 4. Forward-pointers to PREP` → `## 5. Anomalies / notes`), with the machine block in §1 (`role_map` mapping + `tracks_detail.{STO,TT-R}.{path,row_count,join.{key_role,match_rate,unmatched_rows},feature_count,columns[].{name,origin,dtype,role,target_candidate}}`). **`match_rate` / `unmatched_rows` are copied VERBATIM from the join report — there is no perfect-join default.** Before writing it runs a **self-check mirroring the FE gate**: recompute `target_candidate` (no R7-awareness may be `true` — the historic bug); both tracks present; each track's `row_count` reconciles with the EDA split; **each track's emitted join reconciliation equals its join report on disk** (a missing report or any divergence → refuse — this is the fix for the historic handoff lie where a partial join match was emitted as a perfect one); required machine keys present; both `*_fe.parquet` exist. On failure it **refuses to write** (and rolls back the promotion).

> **Contract alignment.** Section headings, frontmatter keys, the column key set and the required roles are pinned as top-of-file constants in `emit_fe_context.py` (`SECTION_HEADINGS`, `REQUIRED_FM_KEYS`, `COL_KEYS`) and the target rule lives once in `inherit_and_target.py` (`R7_TARGET_ROLES`). Single point of alignment with `fe.methodology.md`.

## fail-and-diagnose vs conditional-skip

- **fail-and-diagnose:** `EDA_context.md`/role_map missing, R1 join not reconciling (R1 not unique, rows not preserved), the heavy **file/folder** missing entirely when a build needs it, lexicon hash mismatch, target self-test or emitter self-check failing.
- **conditional-skip + log:** a heavy **column** absent (skip the feature it feeds), an inline R9 ratio absent (`has_human_face` skipped), the heavy folder absent (light-only run).

## What this skill provides

- `scripts/inherit_and_target.py` — role_map pass-through + the single pure `target_candidate(role)` with `--selftest`. **The bug-killer.**
- `scripts/load_lexicons.py` — verbatim, comment-aware lexicon loader (`sponsored_tags`, `cta_keywords_it`) with a sha256 hash-guard.
- `scripts/join_heavy.py` — per-track reconciling R1 join with the optional-presence policy (skip/skip+log/fail-and-diagnose).
- `scripts/build_fe_track.py` — **the deterministic per-track build** run by `fe-build-{sto,ttr}` (the whole §3a–3e recipe end-to-end: source resolution, data-tuned-but-reproducible params, conditional-skip, pass-through detection, all NLP). Byte-identical across runs.
- `scripts/build_features.py` — the lower-level row-preserving builder primitives, imported by `build_fe_track.py` (no longer driven by a worker-authored plan).
- `scripts/emit_fe_context.py` — `fe-summary`: promote `_built → _fe` + deterministic `FE_context.md` emitter with the target_candidate + two-track + row-reconciliation self-check, and a `log_decision()` helper.

See `references/features.md` for the builder catalogue, the `FE_context.md` shape, and the plan schema of the lower-level `build_features.py` toolkit (not used by the standard build).
