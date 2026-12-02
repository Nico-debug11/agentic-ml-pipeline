---
type: block
title: BUSINESS / DASH block
tags: [pipeline/business]
status: in-progress
updated: 2026-06-13
---

# BUSINESS / DASH block

Last block. The **BA Manager** ([[block-manager]]) reads [[business.methodology]] and
**returns a plan** ([[CLAUDE]] §9); the [[orchestrator]] **spawns** the subagents from the plan.

## Flow — chain of 2 workers in series
The **BA Manager** plans → **`ba-insights`** → **`ba-design`** (terminal). The «BA input agent» node of the
diagram is **absorbed** by the manager-planner and by the workers that read via the role-map ([[block-manager]]).

- **`ba-insights`:** reads `MODEL_context.md` (ALL the units) + the diagnostics (§2 performance, §3 response
  per-industry sign-stable/significant — the lever effect, not the sector mean SHAP — §4 methodology
  checks) + the plots. Extracts the **actionable, data-validated
  business insights** (gating: only significant + sign-stable drivers on units with
  `methodology_ok==true` and acceptable generalization; otherwise a **caveat**, never a claim). Writes
  the intermediate artifact `pipeline-data/output/findings/BA_insights.md` (every insight with an `evidence` field).
- **`ba-design`:** reads **only** `BA_insights.md` (+ the referenced plots) and produces **1 single PDF report** + **1 single
  HTML dashboard** in `pipeline-data/output/dashboard/`, divided into **STO / TT-R sections** (Reels/TikTok
  sub-sections), **stratified by unit (model) and by industry**. **It adds nothing** that is not in
  `BA_insights.md`.

**Evidence-bound / no-invention:** every number, driver and implication derives from `MODEL_context.md` or from a
plot in `plots/<unit>/`; insufficient evidence → caveat, never an invented fact.

## Output
- `pipeline-data/output/findings/BA_insights.md` — intermediate artifact (hand-off `ba-insights`→`ba-design`).
- `pipeline-data/output/dashboard/report.pdf` — **1 single PDF report**, evidence-bound.
- `pipeline-data/output/dashboard/dashboard.html` — **1 single self-contained HTML dashboard**.
- `pipeline-data/output/findings/decision_log_BA.jsonl` — runtime log.

BA is **terminal**: the gate closes the pipeline; folding the results back into the wiki is the separate `results-ingest` step
([[CLAUDE]] §10). Operational detail: [[business.methodology]].
