---
type: methodology
title: business.methodology — BUSINESS / DASH
tags: [pipeline/methodology, pipeline/business]
status: in-progress
updated: 2026-06-13
---

# `business.methodology.md` — block [[business]]

> Operational recipe read by the **BA Manager** (Business Analytics). Structure: [[_template-methodology]].
> Written in English; the section headings follow the template.
> **Replicate the methodology, not the values** ([[CLAUDE]] §7). **Load-bearing principle of this block —
> EVIDENCE-BOUND / NO-INVENTION:** every observation, number, driver and implication in the report **and** the
> dashboard **must** derive from a value in `MODEL_context.md` or a plot in `pipeline-data/output/plots/<unit>/`.
> **Never** fabricate a trend, number or recommendation. Insufficient evidence → an explicit
> `[insufficient evidence]` / caveat, **never** a manufactured fact. Only diagnostics and model outputs are
> used; **domain knowledge may frame the *language* but adds no quantitative claim.** BA **inherits** the role
> map from [[model]] and **does not re-bind** ([[adaptive-binding]]); it writes **only** to
> `pipeline-data/output/` — the wiki fold-back is the separate **`results-ingest`** step ([[CLAUDE]] §10), not
> this block.

## Block objective

Sixth and **final** block. Turn the validated modelling results into **one** management-facing deliverable:
read `MODEL_context.md` (all model units + their diagnostics) and produce **one PDF report + one HTML
dashboard**, both **evidence-bound**, **sectioned by track** (**STO** / **TT-R**) and **stratified by model
(unit) and by industry (R8)**. BA is a **simple 2-worker serial chain** — `ba-insights` → `ba-design` —
**not** a replicated-per-unit block: a single pair of agents reads **all** units and emits **one** unified
report + **one** dashboard. The two tracks ([[split-rule]]) are honoured as **report sections**, not as
separate worker chains.

## Expected inputs

Described as **roles + locations**, not as the current dataset's specific names.

1. **MODEL handoff** — `pipeline-data/output/findings/MODEL_context.md` ([[model.methodology]] output): the
   frontmatter + the **five fixed sections** + the machine-readable **`units[]`** inventory (per unit: `id`,
   `track`, `platform_segment`, `model_family`, `target.{numerator_role,denominator_role,formula,n_classes}`,
   `selected_features`, `metrics.{cv_qwk,train_qwk,test_qwk}`, `artifacts.{model_path,plots_path}`,
   `methodology_ok`) and the **`role_map`** (R7 sub-roles, R8-industry). BA reads the role map from here; it
   **does not re-bind**. It reads in particular **§2** (performance / generalization), **§3** (response
   bootstrap per-industry: sign-stable / significant **lever effects** + directions — from the
   **machine-readable `shap_by_industry`** block, whose `mean` is the **response**: `stat: delta` → Δφ for
   flags, `stat: corr` → corr(x, φ) for continuous)
   and **§4** (methodology checks).
2. **MODEL artifacts** ([[data-folder]], paths per [[CLAUDE]] §10):
   - `pipeline-data/output/plots/<unit>/` — confusion matrix, per-industry, **SHAP-CI** plots (embedded where
     they support an implication).
   - `pipeline-data/output/models/<unit>/` — the fitted artifacts (referenced for provenance only; BA does
     **not** re-run them).

Roles BA *actively uses* (inherited, **no re-bind**): **R8-industry** — the **stratification axis** of every
insight, report section and dashboard view; **R7 sub-roles** — the **meaning of the target rate** (what a
driver moving the `R7-engagement`/`R7-conversion` numerator ÷ the `R7-awareness` denominator *means*
commercially); **R4** — the **segment label** for the TT-R Reels / TikTok sub-sections; **R3** — follower-tier
**context** (if present). Everything else is provenance only.

## Subagent roles

The block follows the plugin's two-tier control model — **the [[orchestrator]] spawns; the manager plans**
(see [[block-manager]]). Each worker has a stable **ASCII** sub-heading below, so the plan-contract
`role_ref` ([[CLAUDE]] §9) anchors to the **individual worker** (e.g. `[[business.methodology#ba-insights]]`),
not to this section as a whole. The *how-to* for each worker is the matching step of *Procedure*.

**The DAG is structured data, not prose.** BA's topology is **fixed** — a **2-worker serial chain**, not a
replicated graph. The manager **copies** the **Worker DAG** below into each worker's `depends_on` ([[CLAUDE]]
§9) — it does **not** re-derive it — and prunes a node only via `skip` (logged). The [[orchestrator]] reads
the serial order from those edges.

```text
# Worker DAG — fixed topology (the BA slice). Copy into `depends_on`; prune only via `skip`.
ba-insights: []                 # extract data-validated, actionable insights from MODEL_context + diagnostics + plots
ba-design:   [ba-insights]      # terminal — ONE PDF report + ONE HTML dashboard, built ONLY from BA_insights
# ── Gate (orchestrator step, NOT a worker) on ba-design's output → Log → end of pipeline (handoff to results-ingest)
```

### BA Manager

Planner subagent. Spawned by the [[orchestrator]]. Reads this `business.methodology.md` and the upstream
`MODEL_context.md` (the `units[]` inventory + the `role_map`); **returns a structured PLAN — it spawns
nothing** (block `BA`; `binding` = the role_map **pass-through** from MODEL; `gate_ref`; two workers
`ba-insights` `[]` and `ba-design` `[ba-insights]`). The plan is the canonical object of [[CLAUDE]] §9. **Note
on `model`:** `ba-insights` involves **interpretation + diagnostic gating** (judgement) → heavier model;
`ba-design` is **design synthesis**, evidence-bound and adding no new claim → capable model.
*How-to:* [[business.methodology#Procedure (what / why / how)|Procedure]] step 1.

### ba-insights

> **EVIDENCE-BOUND:** every insight must carry an `evidence` field pointing to an exact source in
> `MODEL_context.md` / a plot file; **no claim without evidence**.

**Reads** `MODEL_context.md` (**all** units) — §2 performance, §3 response per-industry (the machine-readable
**`shap_by_industry`** block: per-driver significant / sign-stable / direction / stat / coverage), §4
methodology checks — **and** the plots. **Extracts the data-validated,
actionable business insights:** per industry (R8), interprets the **response effects** — the within-sector
lever reading (**sign = direction**,
**magnitude / CI = strength**), what they mean on the **target rate** (per R7 sub-role), **WHERE** to aim and
**ON WHOM / WHAT**, and **WHICH concrete actions** management can take — statistically founded. **Gating on
validated diagnostics:** an actionable implication is emitted **only** from a driver that is **significant**
(95% CI excludes 0) **and** **sign-stable** (≥ the logged threshold) on a unit with **`methodology_ok ==
true`** and **acceptable generalization** (Test-QWK); a **weak / unvalidated / leaky** model → a **documented
caveat**, **never** an actionable claim. **Writes** one materialized intermediate artifact
`pipeline-data/output/findings/BA_insights.md` (frontmatter + machine-readable `insights[]`, each with an
`evidence` field [unit, industry, feature, SHAP stats, plot file] + prose per track / unit / industry).
*How-to:* [[business.methodology#Procedure (what / why / how)|Procedure]] step 2.

### ba-design

> **EVIDENCE-BOUND:** reads **only** `BA_insights.md` (+ the plots it references); **adds nothing** not
> already in `BA_insights.md` — no new number, trend or recommendation.

Specialized designer. **Reads only** `BA_insights.md` (+ the referenced plots) for the **model claims**, and
produces **one PDF report** + **one self-contained HTML dashboard**, both in `pipeline-data/output/dashboard/`
(`report.pdf`, `dashboard.html`). **One** report and **one** dashboard, divided into **sections: STO and TT-R**
(with **Reels / TikTok sub-sections**), **stratified by model unit and by industry**. **Embeds**
the plots from `plots/<unit>/` where they support an implication. **Terminal** worker (no fan-in).

> **First-time-reader framing (added 2026-06-10).** The report is the **first and possibly only source** a
> reader sees: it must be **self-sufficient** (the `findings/` folder is the technicians' audit layer, never
> required reading). It opens with three framing sections, built deterministically **before** the
> evidence-bound core: **(1) Background & context** (the business question, the data, the two tracks, the
> KPIs), **(2) the decision trail** — ALL the per-phase runtime decision logs retold in plain reader
> language, phase by phase, **plus the written phase findings mined from `findings/`** (the exploration
> observations/anomalies of `EDA_observations.md`, the domain-digest and video-linkage notes of DATA, the
> per-unit tuned diagnostic settings of `MODEL_diag_<unit>.md`) — every logged decision appears explicitly
> (a named, contentful sentence or table row), **never a bare tally** ("N decisions recorded" is banned),
> and **(3) the modelling approach** (idea / why this family / leak-free design / what the reader gains),
> including a **"How to read the diagnostics"** explainer (QWK, train/CV/test gap, confusion matrix,
> sparse industries, SHAP-CI bars). Then: Executive summary → Part I diagnostics → Part II managerial
> implications → cross-cutting caveats → **Conclusions** (a closing synthesis: recurring validated levers
> per track with direction counts, how far to trust each model, how to use the report).
>
> **Model composition & variable importance (added 2026-06-11).** It must be **extremely clear which
> variables enter each model, how much they matter, and how they act**. Part I carries, per unit, a
> **"What enters the model"** passage: the `selected_features` list, the **global variable-importance
> table** (permutation QWK-drop mean ± sd with its significance, next to the impurity ranking) and the
> embedded `05_variable_importance_global.png`. Part II opens each track section with the **global
> managerial implications** (the `vi_global` insight) and closes each industry subsection with the
> **per-industry variable importance** (the `vi_industry` insight + `06_vi_<industry>.png`), so the
> importance ranking and the response direction always read side-by-side. The **dashboard** mirrors this:
> the validity gallery embeds the VI plots and the per-unit feature list; the action cards include the
> **variable-importance cards** (global + per industry) carrying the **recommended action tied to the
> top-importance driver**, under the same actionability gating.
> The decision-log files and written findings are **read-only additional inputs** of `ba-design`; the
> evidence-bound rule is unchanged — every **model claim** still comes solely from `BA_insights.md`.
>
> **Prose, plots and placeholders.** Part II is **flowing prose composed from the structured insight
> fields** (driver, direction, response mean ± CI, action kind, unit confidence) — never a mechanical
> "result → implication:" concatenation; redundant canned actions are folded away. Every available
> diagnostic plot is embedded; a **missing plot is silently omitted, never announced with a placeholder**;
> `ba-design` MAY render **derived form-only charts** from numbers already in `BA_insights.md` (e.g. the
> per-unit Train/CV/Test QWK bar chart) — form only, no new fact.
>
> **Reader-clean rule.** The deliverables are for a first-time human reader: their visible text must carry
> **no internal-machinery references** (worker/agent ids, the block handoff filenames
> `{DATA,EDA,FE,PREP,MODEL}_context[.md]`, role codes, internal check flags, pipeline policy terms). The
> renderers run a deterministic reader-clean self-check and refuse to emit on violation; internal
> traceability stays in `findings/` (decision logs + handoffs). **Machinery ≠ data vocabulary:** a dataset
> column whose *name* merely resembles machinery (e.g. `has_context`) is legitimate reader-visible
> vocabulary, not a violation — the ban targets the handoff *filenames*, never column names.

*How-to:* [[business.methodology#Procedure (what / why / how)|Procedure]] step 3.

The **model per worker is part of the plan** — heavier for `ba-insights` (judgement), capable for `ba-design`
(design synthesis).

## Block playbook

The choreography is the BA-specific instance of the [[block-manager]] contract. Order is carried by the
plan's `depends_on` edges ([[CLAUDE]] §9) — copied from the **Worker DAG** — not by this prose.

1. **Orchestrator → spawns the BA Manager.** ([[orchestrator]])
2. **Manager plans.** Reads `business.methodology` + `MODEL_context.md` (`units[]` + `role_map`) → returns the
   plan (block `BA`, role_map pass-through binding, `gate_ref`, the two workers). It does **not** spawn /
   execute.
3. **Orchestrator → spawns `ba-insights`** (`depends_on: []`): reads `MODEL_context.md` + the diagnostics + the
   plots, applies the validated-diagnostics gating, and writes `BA_insights.md`.
4. **Serial → `ba-design`** (`depends_on: [ba-insights]`): reads **only** `BA_insights.md` (+ the referenced
   plots) and writes `report.pdf` + `dashboard.html`.
5. **Gate → Log → end.** The deterministic [[validation-gates|gate]] (an orchestrator step via
   `plan.gate_ref`, **not** a worker) validates the deliverables; runtime choices are recorded in the
   [[decision-log]]; the **pipeline ends**. The wiki fold-back is the separate **`results-ingest`** step
   ([[CLAUDE]] §10), **not** part of this block.

## Procedure (what / why / how)

**Conventions** (apply to both workers):
- **EVIDENCE-BOUND / NO-INVENTION.** Every observation, number, driver and implication **must** trace to a
  value in `MODEL_context.md` or a plot in `plots/<unit>/`. Insufficient evidence → `[insufficient evidence]`
  / caveat, **never** a fabricated fact. **Domain frames the language only — no quantitative claim from it.**
- **Gating on validated diagnostics.** Actionable implications come **only** from **significant** (CI excludes
  0) **and** **sign-stable** (≥ logged threshold) drivers on units with **`methodology_ok == true`** and
  acceptable Test-QWK. Otherwise → caveat. **The Test-QWK that gates is the split-robust mean** (A —
  `metrics.test_qwk_robust_mean`, the mean over R repeated leak-free holdout splits), **never the single
  split**: it de-randomises the small-segment lottery so the gate is reproducible across runs/datasets. A
  unit whose robust mean clears the floor but whose **mean − sd** dips below it is **borderline** (kept
  actionable, with a provisional caveat). Deliverables display Test-QWK as **mean ± sd**.
- **Embed the charts.** Include the supporting plots in **both** the PDF and the HTML wherever possible.
- **No re-bind.** Roles come **pass-through** from the MODEL `role_map` via the plan `binding` ([[CLAUDE]] §9).
- **Output boundary.** BA writes **only** to `pipeline-data/output/` (`results-ingest` is the separate
  wiki-fold step). Every runtime choice is logged to `decision_log_BA.jsonl` (see *What to log*).
- **Recipe vs values** ([[CLAUDE]] §7). Drivers, numbers and directions in the report are **findings
  re-derived on this dataset**, never frozen here; column names are *illustrative only*.

**1. BA Manager — planning.**
- *What:* read `MODEL_context.md` (`units[]` + `role_map`) + `business.methodology` → emit the plan (the two
  workers, `binding` pass-through, `gate_ref`).
- *Why:* planning off the inherited contract keeps deploy reconfiguration-free ([[adaptive-binding]]);
  encoding the order as `depends_on` makes the serial chain deterministic.
- *How:* confirm `MODEL_context.md` is present and conformant and that **≥ 1 unit** has `methodology_ok ==
  true`; set `depends_on` (`ba-insights []`; `ba-design [ba-insights]`); emit the plan. If `MODEL_context.md`
  is missing / non-conformant (`units[]` / `role_map` unreadable) or **no unit is validated** →
  **fail-and-diagnose**.

**2. ba-insights — extraction + diagnostic gating.**
- *What:* turn the validated diagnostics into actionable, evidence-bound business insights, per unit and per
  industry; write `BA_insights.md`.
- *Why:* the management value is the *interpreted, validated* signal — not the raw model. Traceability matters.
- *How:* for each unit, read §2 (Train/CV/Test QWK gap) and §4 (methodology checks) to decide whether the
  unit is **usable** (`methodology_ok == true` + acceptable Test-QWK); for each **industry** (R8), read each
  driver's response stats from the **machine-readable `shap_by_industry`** block in §3 (mean, 95% CI,
  %positive, significant, sign-stable, direction, stat, coverage). **Emit an actionable
  implication only** when the driver is **significant AND sign-stable** on a **usable** unit: state the
  **direction** (sign), the **strength** (magnitude / CI), what it means on the **target rate** (per the R7
  sub-roles — e.g. raising an `R7-engagement`/`R7-awareness` rate), **where** to aim (which industry / segment)
  and **which action** management can take. A weak / unvalidated / leaky unit, or a non-significant /
  non-sign-stable driver → a **caveat** (`confidence: caveat`), **never** an actionable claim. **Every** record
  carries an `evidence` field (the exact `MODEL_context.md` section + unit + industry + feature + the
  supporting plot file). **EVIDENCE-BOUND:** no number or claim that is not in `MODEL_context.md` / a plot.
  Write `BA_insights.md` (schema in *Expected outputs*). **Log** the gating (drivers kept / excluded with reason),
  the per-unit target interpretation, and every caveat.

**3. ba-design — report + dashboard.**
- *What:* render **one** PDF report + **one** self-contained HTML dashboard from `BA_insights.md`.
- *Why:* a single, navigable, evidence-bound deliverable is what management consumes.
- *How:* read **only** `BA_insights.md` (+ the plots it references); lay out **one** `report.pdf` and **one**
  `dashboard.html` in `pipeline-data/output/dashboard/`, divided into **STO** and **TT-R** sections (TT-R with
  **Reels / TikTok** sub-sections), **stratified by unit (model) and by industry**; **embed** the SHAP-CI /
  per-industry plots from `plots/<unit>/` where they support an implication. **EVIDENCE-BOUND:** render **only**
  what `BA_insights.md` contains — **add no** new number, trend or recommendation; carry caveats through as
  caveats. **Log** the deliverables produced (paths).

## Binding rules

BA **does not re-bind**: it consumes the role map from `MODEL_context.md` (pass-through). Names in parentheses
are *illustrative examples only*.

> **How the role map reaches the workers.** The **BA Manager** reads it from `MODEL_context.md` to build the
> plan; each **worker** receives it via the plan's `binding` field (orchestrator-passed, [[CLAUDE]] §9). Same
> convention as [[model.methodology]] / [[prep.methodology]].

- **R8-industry** — the **stratification axis** of every insight, report section and dashboard view. (e.g.
  `industry`.)
- **R7 sub-roles** — the **meaning of the target rate**: `R7-engagement` / `R7-conversion` (numerator) ÷
  `R7-awareness` (denominator). BA interprets *what a driver does to that rate*, commercially.
- **R4 content-type** — the **segment label** for the TT-R **Reels / TikTok** sub-sections (inherited).
- **R3 follower count** — follower-tier **context** in the narrative, **if present** (not required).
- Every binding pass-through and every runtime choice (gating, caveats, deliverables) → [[decision-log]].

## Expected outputs

One intermediate artifact (the inter-worker handoff) + two terminal deliverables + the runtime log. BA is
**terminal** — there is **no** block-level context file for a next block.

**Format & paths** ([[data-folder]], [[CLAUDE]] §10):
- `pipeline-data/output/findings/BA_insights.md` — **intermediate**, materialized handoff `ba-insights` →
  `ba-design` (a separate worker process): frontmatter + the machine-readable `insights[]` block + prose.
- `pipeline-data/output/dashboard/report.pdf` — the **single** unified PDF report.
- `pipeline-data/output/dashboard/dashboard.html` — the **single** self-contained HTML dashboard.
- `pipeline-data/output/findings/decision_log_BA.jsonl` — the runtime decision log ([[decision-log]]).

**`BA_insights.md` frontmatter (YAML):**

```yaml
block: BA
stage: insights
generated_for: ba-design
source: pipeline-data/output/findings/MODEL_context.md
```

**`BA_insights.md` machine-readable block** — a fenced `yaml` block so `ba-design` parses it without prose
heuristics; **every** record carries `evidence`:

```yaml
insights:
  - id: <insight id>
    insight_type: driver | vi_global | vi_industry   # default driver (the SHAP-driver insight)
    unit: <unit id>                     # MUST exist in MODEL_context units[]
    track: STO | TT-R
    platform_segment: <R4 segment level | none>   # pass-through from MODEL units[] (e.g. reel / tiktok — illustrative)
    industry: <R8 industry value | Global>   # the stratification axis; "Global" only on vi_global
    target: {numerator_role: <R7-engagement|R7-conversion>, denominator_role: R7-awareness}
    driver: <feature name>              # the response feature / the top-importance feature for vi_*
    shap: {mean: <float>, ci_low: <float>, ci_high: <float>, pct_positive: <float>,
           significant: <bool>, sign_stable: <bool>,
           stat: delta | corr, coverage: <int>}   # mean = RESPONSE (within-sector lever effect); REQUIRED on driver; optional on vi_industry
    vi:                                  # REQUIRED on vi_* (absent on driver)
      selected_features: [<feature>, ...]              # vi_global: the model's full feature list
      global: [{feature, perm_qwk_drop_mean, perm_qwk_drop_std, perm_significant, impurity_fhmax}]  # vi_global
      direction_summary: {<feature>: {up: [<industry>...], down: [<industry>...]}}                  # vi_global
      ranking: [{driver, mean_abs_shap, ci_low, ci_high}]                                           # vi_industry
    direction: up | down | mixed        # sign of the effect; "mixed" only on vi_global (direction varies by industry)
    actionable: <bool>                  # driver: significant & sign_stable & unit methodology_ok & acceptable Test-QWK;
                                        # vi_global: usable unit & top driver perm-significant;
                                        # vi_industry: usable unit & top-ranked driver significant & sign-stable
    implication: <actionable management action, OR a caveat if actionable=false>
    recommended_action: <terse imperative for the dashboard | null>   # null when not actionable
    evidence:                           # exact provenance — NO claim without it
      model_context_section: <"§2"|"§3"|"§3 variable_importance"|"§4">
      unit: <unit id>
      industry: <industry | Global>
      feature: <feature>
      plot: pipeline-data/output/plots/<unit>/<file>    # SHAP-CI for driver; 05_variable_importance_global / 06_vi_<industry> for vi_*
    confidence: validated | caveat      # caveat when gating fails
```

**Single source of truth.** The deliverables live in `pipeline-data/output/`; the wiki **does not duplicate**
them — the separate `results-ingest` step ([[CLAUDE]] §10) folds knowledge back as pages that **link** to
`output/`. `BA_insights.md` is the **transient** inter-worker handoff (not a second source of the
deliverables).

## Validation gate

Deterministic checks ([[validation-gates]]) to pass before the pipeline ends — an **orchestrator step via
`plan.gate_ref`, not a worker**:

- **`BA_insights.md` conformance:** exists with the required frontmatter; the machine-readable `insights[]`
  block **parses** as valid YAML; **every** insight has an `evidence` field whose `unit` **exists** in
  `MODEL_context.md` `units[]` (and, for a SHAP-driver insight, a `plot` path that **exists**). A
  `driver` insight carries `shap`; a `vi_global` insight carries `vi.selected_features` + `vi.global`;
  a `vi_industry` insight carries `vi.ranking` — with the keys of the *Expected outputs* schema.
- **Variable-importance coverage:** when `MODEL_context.md` §3 carries a `variable_importance` block for a
  unit, `BA_insights.md` carries **one `vi_global` insight for that unit and one `vi_industry` insight per
  industry listed in its `by_industry`** — the model-composition reading cannot be silently dropped.
- **No actionable claim on an unvalidated unit:** every insight with `actionable: true` maps to a unit with
  `methodology_ok == true`; **none** is attributed to a `methodology_ok == false` unit.
- **Both deliverables exist:** `pipeline-data/output/dashboard/report.pdf` **and**
  `pipeline-data/output/dashboard/dashboard.html`.
- **Reader-clean deliverables:** the **visible text** of `report.pdf` and `dashboard.html` contains **no
  internal-machinery references** — no worker/agent ids (`fe-build-*`, `prep-*`, `ba-*`, …), no block handoff
  filenames (`{DATA,EDA,FE,PREP,MODEL}_context[.md]`, incl. per-unit `MODEL_context_<unit>.md`), no role codes
  (`R7-*`, bare `R1`–`R10`), no internal flags (`methodology_ok`), no pipeline policy
  terms (`fail-and-diagnose`, `orchestrator`, `worker`). The decision-trail section may reference the decision
  logs (`findings/decision_log_*.jsonl`) as the audit pointer — agent identities stay excluded everywhere.
  A dataset **column name** that merely resembles machinery (e.g. `has_context`) is data vocabulary, **not**
  a violation: the filename ban is anchored to the five block names, never to arbitrary `*_context` words.

These are deterministic pass / fail checks, **distinct** from any qualitative judgement of the insights'
quality. A **weak QWK** or a **caveat-only** unit does **not** fail the gate (it is a documented caveat); a
**missing deliverable**, an **insight without evidence**, or an **actionable claim on an unvalidated unit**
**does**.

> The [[orchestrator]] reaches these checks via the plan's `gate_ref` ([[CLAUDE]] §9) and applies them as a
> **control-plane step** ([[CLAUDE]] §11) — **not** as a worker.

## Block-specific deploy policy

**Fail-and-diagnose** ([[deploy-policy]]). **Stop, isolate the breaking point, and expose why** in the
[[decision-log]] if the input is *structurally* different: `MODEL_context.md` is **missing or
non-conformant** (`units[]` / `role_map` unreadable); **no validated unit** exists (`methodology_ok == true`
for none → nothing actionable to report); or a **plot / artifact declared** in `units[].artifacts` is
**absent**. **Not** a structural break — handled normally, not failed: a **reduced unit set**, a **sparse
industry**, or a **weak QWK** → a **caveat / shorter section**, **never** an invented fact. Never silently
adapt, never blind-retry. [[adaptive-binding]] (inherited from upstream) handles column-*name* differences;
this policy governs the *exceptional* missing-input case.

## What to log

Record in the [[decision-log]] (the **runtime** decision log — `decision_log_BA.jsonl`, distinct from the
vault's `log.md`):

- The **diagnostic gating**: per unit / industry, the drivers **kept** vs **excluded** as actionable, **with
  reason** (significant + sign-stable on a validated unit vs not).
- The **target interpretation** per unit (which R7 sub-roles, what the rate means commercially).
- Every **caveat** raised (weak / unvalidated / leaky unit; sparse industry; `[insufficient evidence]`).
- The **deliverables produced** (the `report.pdf` / `dashboard.html` / `BA_insights.md` paths).
- The **evidence mapping** (each actionable insight → its `MODEL_context.md` source + plot).
- Any **fail-and-diagnose** trigger and any fallback applied (e.g. a worker pruned via `skip`).
