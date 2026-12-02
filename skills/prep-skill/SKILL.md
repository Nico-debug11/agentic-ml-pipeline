---
name: prep-skill
description: Deterministic helper toolkit for the PREP (data preparation) block of the agentic pipeline, on two tracks (STO/TT-R). Use ONLY when a pipeline-* agent is executing the PREP block. Provides the ONE shared per-track filter + NA-typing routine (name guard, exact-duplicate removal, universally-broken-row drop on R1/R5, conservative domain-validity coercion, structural-vs-genuine NA typing with in-place sentinel resolution) and the deterministic PREP_context.md emitter with a built-in self-check that mirrors the PREP gate (no structural NaN left unresolved, sentinel separability, targets raw, row reconciliation). Do not use outside the pipeline.
allowed-tools: Read, Write, Edit, Bash, Glob
---

# prep-skill — PREP block

Deterministic "how" for PREP. Single source of truth: `recipe/wiki/01-methodology/prep.methodology.md`. This skill points to it and provides reusable, self-checking code — it **never restates the domain rules**, and when this file and the methodology disagree, **the methodology wins**.

PREP is where the divergence bug lived: `prep-sto` and `prep-ttr` were two independent LLM workers each writing their own Python, and they **diverged** — `prep-ttr` resolved structural NaN correctly by writing sentinels into the parquet, while `prep-sto` declared `na_kind=structural` in the context but **never wrote the sentinel** (thousands of NaN left in columns that do not exist for that track), the exact defect the gate's `structural_nan_resolved_in_parquet_STO` check rejects. This skill removes the possibility at the source: **both per-track workers run the SAME `prep_track.py`**, so the two tracks are identical and correct by construction, and the emitter's self-check mirrors the gate. If PREP's gate passes without hand-patching, the bug class is dead.

## Hard rules (non-negotiable)

- **Execute, don't reimplement (Mechanism A).** The per-track workers and `prep-summary` RUN the canonical scripts in this skill's `scripts/` **verbatim, via Bash, from their absolute path** under the plugin's `skills/prep-skill/scripts/`. They never copy, rewrite, inline or "improve" them, and never add a validity rule at runtime — a new rule is a **reviewed skill change**. Each script logs its own `script_provenance` (absolute path + sha256) to `decision_log_PREP.jsonl`; the PREP gate recomputes the sha256 of the canonical files and **fails on absence or mismatch**. (It happened once: a worker re-implemented `prep_track.py` with hallucinated `[0,1]` bounds on 0–255-scale image-measure columns — silently NaN-ing almost every value; MODEL's complete-case then left one model unit with almost no rows.)
- **Mass-coercion tripwire.** A declared validity rule that would coerce **> 20% of a column's non-null values** aborts the run (fail-and-diagnose, logged as `trigger: mass_domain_coercion`): a rule wiping a column is a mis-declared rule (wrong scale), not a data error.
- **PREP fits nothing** (prep.methodology §Conventions): no impute, no scale, no encode, no winsor, no PCA. The *only* value PREP writes is a **structural sentinel** — a fixed out-of-range constant (recipe, not a learned parameter), leak-free. Everything value-fitted is MODEL's, inside CV.
- Inherit role_map from `FE_context.md`; **no re-bind**; resolve R1/R5/R7 by role.
- **Targets stay raw.** Every `target_candidate` KPI (R7-engagement/R7-conversion numerator) is passed through **untouched** — `na_kind=genuine`, `na_fill=none`, never sentinel-filled. A track-absent target (100% NaN) is left genuine; MODEL's `enumerate_units` skips it (`usable_coverage == 0`).
- **The only row drops** are exact duplicates and universally-broken rows (R1 null / R5 unparsable). Genuine NaN on feature/target columns never causes a row drop.
- **Structural NaN are resolved in place** with a separable sentinel (numeric below the observed range; `'missing'` for categoricals) and **no structural NaN remains** in the parquet. Genuine NaN are kept + labelled.
- Domain-validity coercion is **declared, exact-name** knowledge (never substring — `"ratio" in name` falsely catches `media_du**ratio**n_sec`, `aspi**ratio**nal`, and mis-bounds `audio_hook_ratio`); on clean data it is a no-op.
- fail-and-diagnose only on structural breaks (FE_context missing/non-conformant, R1/R5 unresolvable, a declared column absent, a track empties).

## When to use

Only when a pipeline-* agent executes the PREP block of the pipeline. Do not use outside that context.

## The PREP block is a 3-worker, two-track DAG — which tool each worker runs

The methodology fixes the topology `prep-sto ∥ prep-ttr → prep-summary`. Each worker is a **separate spawned process** materializing its artifact in `pipeline-data/output/`; the transient `PREP_{sto,ttr}_findings.md` are the inter-worker handoffs; `prep-summary` folds them into the final `PREP_context.md`.

| Worker | role_ref | Tool here | Contract artifact (its `outputs`) |
|--------|----------|-----------|-----------------------------------|
| **DP Manager** | — | *(planning)* read role_map + `target_candidate` from FE_context, inspect the two FE parquet → plan + light `model` (haiku) per worker | the PLAN (CLAUDE.md §9) |
| **prep-sto** | `[[prep.methodology#prep-sto]]` | `scripts/prep_track.py --track STO` | `data/stories_prep.parquet`, `findings/PREP_sto_findings.md` |
| **prep-ttr** | `[[prep.methodology#prep-ttr]]` | `scripts/prep_track.py --track TT-R` | `data/reels_tiktok_prep.parquet`, `findings/PREP_ttr_findings.md` |
| **prep-summary** | `[[prep.methodology#prep-summary]]` | `scripts/emit_prep_context.py` | `findings/PREP_context.md` |

> `PREP_{sto,ttr}_findings.md` are **transient** (each carries a fenced ```json block read by the emitter); the authoritative column/NA contract read by MODEL is the machine-readable block inside `PREP_context.md` §1, and the two `*_prep.parquet` are the authoritative data. **No re-bind anywhere** — the inherited role_map flows from `FE_context.md`.

## Design decisions baked into this skill

- **One shared per-track routine** (`scripts/prep_track.py`) runs for BOTH `prep-sto` and `prep-ttr` (parameterized by `--track`). This is the bug-killer: the two tracks can no longer diverge because they execute identical code.
- **NA typing keys off the FE-context per-column `origin`/`role`/`target_candidate`** (the authoritative provenance), implementing the methodology family taxonomy deterministically:
  - `target_candidate` KPI and `R7-awareness` denominator → **genuine, raw, unfilled**.
  - `origin == heavy_input` (heavy pass-through) → **structural** (source absent / no R1 join match) → sentinel.
  - inherited **feature** (R9 face/visual ratios, R6 caption) → **structural** → sentinel; inherited **attribute** (R2/R3/R8) partial NaN → **genuine**, 100% NaN (track-absent) → **structural**.
  - FE-built / uncatalogued → **genuine** (conservative), logged.
- **Numeric sentinel = `genuine_min − 1.0`** (strictly below the observed range → the gate's separability check `na_fill == col.min()` and `count(col==na_fill)==n_missing` hold by construction; reproduces `−1.0` for the `[0,1]` ratios); all-NaN numeric → `−1.0`. **Categorical sentinel = `'missing'`** (escaped if it already exists as a genuine level). Object columns holding booleans (e.g. `has_cta`) are normalized to a uniform string dtype after the fill so they serialize to parquet.
- **The emitter self-check mirrors the gate** (`emit_prep_context.py`): NA contract complete, **no structural NaN remains**, sentinel separability (numeric extremum + count; categorical no collision), row reconciliation `prep + dropped == FE-split`, targets present and **raw** (na_fill=none), both tracks carry the identical 7-key set, §2 rendered from §1. On any failure it **refuses to write** (fail-and-diagnose).

## The job, in order

### 1. DP Manager — plan (no execution)
Read `FE_context.md` (role_map + `target_candidate` + per-track inventory); confirm R1/R5 resolvable; copy the **Worker DAG** verbatim into `depends_on` (`prep-sto: []`, `prep-ttr: []`, `prep-summary: [prep-sto, prep-ttr]`); assign light `model` (haiku) to all three; emit the PLAN. `gate_ref = [[prep.methodology#Validation gate]]`.

### 2. prep-sto / prep-ttr — deterministic filter + NA typing (parallel)
Each runs `scripts/prep_track.py` on its track — **from its absolute path under this skill's directory** (`<skill_dir>/scripts/…`), never from a copy:
```bash
python <skill_dir>/scripts/prep_track.py --track {STO|TT-R} \
  --fe-parquet pipeline-data/output/data/{stories|reels_tiktok}_fe.parquet \
  --fe-context pipeline-data/output/findings/FE_context.md \
  --out-parquet pipeline-data/output/data/{stories|reels_tiktok}_prep.parquet \
  --out-findings pipeline-data/output/findings/PREP_{sto|ttr}_findings.md \
  --decision-log pipeline-data/output/findings/decision_log_PREP.jsonl
```
It applies, in order: (a) name guard, (b) exact-duplicate removal, (c) universally-broken-row drop (R1 null / R5 unparsable), (d) conservative exact-name domain-validity coercion, (e) NA typing + in-place structural sentinel resolution; writes the filtered parquet + the transient findings; logs every drop / coercion / sentinel to `decision_log_PREP.jsonl`.

### 3. prep-summary — reconcile + emit context (terminal fan-in)
Runs `scripts/emit_prep_context.py` (same rule: **absolute path under this skill's directory**), reading the present tracks' findings + `FE_context.md` (FE-split row counts + `target_candidate` to verify propagation), reconciling, folding the NA tables, assembling `PREP_context.md` (frontmatter + 5 fixed sections + machine block), and running the self-check that mirrors the gate.
```bash
python <skill_dir>/scripts/emit_prep_context.py \
  --sto-findings pipeline-data/output/findings/PREP_sto_findings.md \
  --ttr-findings pipeline-data/output/findings/PREP_ttr_findings.md \
  --fe-context pipeline-data/output/findings/FE_context.md \
  --data-out-dir pipeline-data/output/data \
  --out pipeline-data/output/findings/PREP_context.md \
  --decision-log pipeline-data/output/findings/decision_log_PREP.jsonl
```
**Single-track deploys are the normal pruned case, NOT an anomaly.** If a track is absent from `FE_context.md` (its `prep-*` worker was pruned via `skip`), its findings file does not exist: **omit that track's flag** (e.g. drop `--sto-findings` entirely) — each findings flag is required *iff* its track is present, and the emitter narrows `TRACKS` to the present tracks natively. Do **not** write a custom "single-track" emitter: the gate's `script_provenance` check fails any `PREP_context.md` not produced by this canonical script.

On self-check failure it exits non-zero **without writing** `PREP_context.md` (fail-and-diagnose) and prints the violated checks to stderr.
