---
name: eda-skill
description: Deterministic helper toolkit for the EDA block of the agentic pipeline. Use ONLY when a pipeline-* agent is executing the EDA block. Provides the deterministic split on role R4 into the two tracks (STO stories / TT-R reels-tiktok), the name-standardization map writer (EDA_standardization.yaml), tabular/video/plot exploration helpers, and a deterministic emitter for EDA_context.md INCLUDING the inherited role_map (R1-R10 with R7/R8 sub-roles). EDA inherits the binding from DATA and does NOT re-bind. Do not use outside the pipeline.
allowed-tools: Read, Write, Edit, Bash, Glob
---

# eda-skill — EDA block

Deterministic "how" for EDA. Single source of truth: `recipe/wiki/01-methodology/eda.methodology.md`. This skill points to it and provides reusable, self-checking code — it **never restates the domain rules**, and when this file and the methodology disagree, **the methodology wins**.

EDA is the **second** block. It inherits the role_map from `DATA_context.md` (it **never re-binds**), applies light name standardization, **executes the split once on R4** into the two tracks **STO** / **TT-R**, explores both tracks, and freezes the result into `EDA_context.md` + the two parquet. From here on the pipeline runs ×2 (STO, TT-R).

## Hard rules (non-negotiable)

- Inherit the role_map from `DATA_context.md` and **pass it through** — **do not re-bind**.
- Resolve columns by role; replicate methodology, not values; `wiki/` only.
- The split is deterministic on **R4**; emit `EDA_context.md` (with `role_map`) + `EDA_standardization.yaml` via the deterministic emitters + self-check.
- fail-and-diagnose on structural breaks; log to `decision_log_EDA.jsonl`.

## When to use

Only when a pipeline-* agent executes the EDA block of the pipeline. Do not use outside that context.

## The EDA block is a 4-worker DAG — which tool each worker runs

The methodology fixes the topology `eda-standard-split ∥ eda-tabular ∥ eda-video → eda-plot` (the three explorers run in parallel; `eda-plot` is the terminal fan-in). Each worker is a **separate spawned process** materializing its artifact in `pipeline-data/output/`; `eda-plot` folds them into `EDA_context.md`.

| Worker | role_ref | Tool here | Contract artifact (its `outputs`) |
|--------|----------|-----------|-----------------------------------|
| **EDA Manager** | — | *(planning)* read role_map + inspect R4 levels → split mapping + DAG | the PLAN (CLAUDE.md §9) |
| **eda-standard-split** | `[[eda.methodology#eda-standard-split]]` | `scripts/split_and_standardize.py` | `data/stories.parquet`, `data/reels_tiktok.parquet`, `findings/EDA_standardization.yaml` |
| **eda-tabular** | `[[eda.methodology#eda-tabular]]` | `scripts/explore_eda.py` (aid) → write prose | `findings/EDA_tabular_findings.md` |
| **eda-video** | `[[eda.methodology#eda-video]]` | `scripts/explore_eda.py` (aid) → write prose | `findings/EDA_video_findings.md` |
| **eda-plot** | `[[eda.methodology#eda-plot]]` | `scripts/plot_eda.py` then `scripts/emit_eda_context.py` | `plots/*.png`, `findings/EDA_context.md` |

> `EDA_standardization.yaml`, `EDA_tabular_findings.md`, `EDA_video_findings.md` are **transient** intermediates folded into `EDA_context.md` by `eda-plot`. The **authoritative** split/track description read by FE is the machine-readable block inside `EDA_context.md` §1; the two parquet are the authoritative data. **No re-bind anywhere**: the post-standardization `role_map` is produced once by `eda-standard-split` (in `EDA_standardization.yaml`) and copied through by `eda-plot`.

## How the role_map reaches the workers (no re-bind)

The **EDA Manager** reads the inherited `role_map` from `DATA_context.md` to plan; each **worker** then receives it via the plan's `binding` field (orchestrator-passed, CLAUDE.md §9) — so `eda-standard-split` and the explorers resolve roles **from the plan binding** (original column names), never by re-opening `DATA_context.md`. `eda-plot` builds the EDA `role_map` by **pass-through copy** of `EDA_standardization.yaml`. The role values carry the **R7/R8 sub-role suffix** (`R7-awareness`, `R8-industry`, …) verbatim — EDA preserves them, it does not re-infer.

## The job, in order

### 1. eda-standard-split — standardize + split (deterministic, parallel)

```bash
python3 scripts/split_and_standardize.py --input <.../input/csv/THE_TABULAR_FILE> \
  --role-map <role_map.json> [--track-map track_map.json] \
  --data-out-dir <.../output/data> \
  --std-out <.../output/findings/EDA_standardization.yaml> \
  --decision-log <.../output/findings/decision_log_EDA.jsonl>
```
Standardizes names (lowercase, spaces/dashes→`_`; naming only), consolidates the temporal role and derives a platform flag (light helpers), **executes the split on R4** → `stories.parquet` + `reels_tiktok.parquet`, and writes `EDA_standardization.yaml` carrying the renaming map **and the complete post-standardization `role_map`** (incl. consolidated datetime as R5 and the platform helper) + `split` + per-track blocks. `--role-map` is the inherited binding (JSON `{col: role}` or `{col: {role}}`; role values keep the suffix). Mixed-type object columns that are mostly numeric are **coerced to numeric** (dtype fix only, logged) so the columnar parquet can be written — genuine-NA imputation stays deferred to PREP. R4 unmappable / a track empty / rows not reconciling → fail-and-diagnose.

### 2. eda-tabular & eda-video — explore (parallel), then write findings prose

```bash
python3 scripts/explore_eda.py --input <THE_TABULAR_FILE> --role-map <role_map.json> \
  [--track-map track_map.json] --out eda_stats.json
```
A **descriptive-only aid**: full-dataset and per-track (it derives the track from R4 itself, since it runs parallel to the split) shape, missingness map, KPI distributions (median/skew — KPIs are heavily right-skewed, so median + Spearman are the robust statistics), categorical breakdowns, Spearman correlations vs the `R7-awareness` role, and the R9 media-feature distributions/missingness. Read the JSON and **write the prose findings** — `EDA_tabular_findings.md` (distributions, correlations, two-track differences) and `EDA_video_findings.md` (R9 distributions, KPI relations, missingness, candidate FE ideas) — keeping observed facts distinct from inferences. The aid grounds the prose; it does not replace it.

### 3. eda-plot — plots (terminal fan-in)

```bash
python3 scripts/plot_eda.py --data-dir <.../output/data> --plan eda_plan.json \
  --out-dir <.../output/plots>
```
Reads the two split parquet (tagging `__track__` = STO / TT-R) and renders a plan of charts **per track** (PNG, seaborn/matplotlib; `kind:"auto"` picks the chart from the column dtypes). Writes `plot_manifest.json` for the emitter. See `references/plotting.md` for the representation rules and the `eda_plan.json` schema.

> **Visual identity (shared).** The plotter applies the shared design tokens from `../_shared/viz_theme.py` — the same identity as the BA dashboard — plus reader-grade defaults: human titles (a `title` per plan entry, else prettified from the id), compact axis numbers (`12.4K`, never `1e7` offsets), per-track colors, annotated medians on distributions, and a deterministic log-scale rule for heavy-tailed measures (p99/median > 50, noted on the chart).

After the charts, render the themed self-contained companion:

```bash
python3 scripts/render_eda_overview.py --manifest <.../output/plots/plot_manifest.json> \
  --out <.../output/findings/eda_overview.html>
```
It assembles every rendered chart (track variants side by side) into `eda_overview.html` with the shared design system, the optional logos (any PNG in `../_shared/assets/`; none ship with the repository), and an **Agent interpretations** section embedding verbatim the analysts' written readings of the charts — `EDA_observations.md`, `EDA_tabular_findings.md`, `EDA_video_findings.md` (auto-discovered next to `--out`, override with `--findings-dir`). An **additive** artifact (the PNG + manifest contract for the emitter is unchanged); being a findings-side companion, it is exempt from the BA reader-clean rule.

### 4. eda-plot — emit EDA_context.md (fan-in fold, + self-check)

```bash
python3 scripts/emit_eda_context.py \
  --standardization  <.../output/findings/EDA_standardization.yaml> \
  --tabular-findings <.../output/findings/EDA_tabular_findings.md> \
  --video-findings   <.../output/findings/EDA_video_findings.md> \
  --plots-dir <.../output/plots> --data-dir <.../output/data> \
  [--observations observations.md] --status OK \
  --out <.../output/findings/EDA_context.md> \
  --decision-log <.../output/findings/decision_log_EDA.jsonl>
```
**Folds** the four upstream artifacts into the exact contract — YAML frontmatter (`block/status/generated_for: FE/tracks: [STO, TT-R]/artifacts`) + the **five fixed sections** in order (`## 1. Split & tracks` → `## 2. Standardization` → `## 3. Tabular exploration` → `## 4. Video exploration` → `## 5. Plots & observations`), with the machine-readable block in §1 (`role_map` mapping, `split.{executed,r4_levels_to_track}`, `input_row_count`, `tracks.{STO,TT-R}.{path,row_count,columns,kpi_roles_available}`, `name_standardization`). §3/§4 embed the findings prose; §5 lists the plot index + your observations. Before writing it runs a **self-check that mirrors the EDA gate** (frontmatter; 5 sections; machine keys; required roles bound incl. both ends of the R7 rate; split reconciliation `STO+TT-R==input`; each track exposes an `R7-awareness` denominator + ≥1 `R7-engagement`/`R7-conversion` numerator; both parquet exist). On failure it **refuses to write** and prints why — converting "summary emits a malformed/incoherent context" into a deterministic, caught error.

> **Contract alignment.** The section headings, frontmatter keys, required-role set and machine-block shape are pinned as top-of-file constants in `emit_eda_context.py` (`SECTION_HEADINGS`, `REQUIRED_FM_KEYS`, `REQUIRED_ROLES`) and the valid role set in `split_and_standardize.py` (`VALID_ROLES`). These are the single point of alignment with `eda.methodology.md` — change them here and nowhere else if the recipe changes.

## fail-and-diagnose vs conditional-skip

- **fail-and-diagnose:** `DATA_context.md`/role_map missing, an inherited role invalid, R4 absent or with levels that cannot map to the two tracks, a track empty, split rows not reconciling, both-ends KPI missing on a track, emitter self-check failing.
- **conditional-skip + log:** an optional helper not derivable (e.g. no clean date+time pair to consolidate, no channel-like column for the platform flag) or an optional exploration source absent — log to `decision_log_EDA.jsonl` and proceed.

## What this skill provides

- `scripts/split_and_standardize.py` — `eda-standard-split`: name standardization + temporal/platform helpers + **the split** → two parquet + the rich `EDA_standardization.yaml` (renaming map + complete post-standardization role_map + split + per-track blocks).
- `scripts/explore_eda.py` — descriptive per-track stats aid for `eda-tabular`/`eda-video` (assigns no roles, fits nothing).
- `scripts/plot_eda.py` — type-aware per-track plotter (PNG, `kind:"auto"`) + `plot_manifest.json`, themed via `../_shared/viz_theme.py` (human titles, compact axes, log-scale rule, track colors, median annotations).
- `scripts/render_eda_overview.py` — the themed, self-contained `eda_overview.html` companion assembled from the manifest (additive artifact).
- `scripts/emit_eda_context.py` — `eda-plot`: deterministic `EDA_context.md` emitter (fold + 5-section contract + machine block) with a gate-mirroring self-check + a `log_decision()` helper.

See `references/plotting.md` for the representation-by-type guide and the `eda_plan.json` schema.
