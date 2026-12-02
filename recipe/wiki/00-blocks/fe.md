---
type: block
title: FE block — Feature Engineering
tags: [pipeline/fe]
status: in-progress
updated: 2026-06-05
---

# FE block — Feature Engineering

The **FE Manager** ([[block-manager]]) reads [[fe.methodology]] and **returns a plan**
([[CLAUDE]] §9) on the **two tracks** (STO, TT-R); the [[orchestrator]] **spawns** the subagents from the plan.
FE inherits the role-map (R1–R10) from [[eda]] and **does not re-bind**.

## Flow (intentional deviation from the diagram)
**Join → Build → Summary**, for each of the two tracks. **No heavy-feature subagents**: the
heavy features are **offline read-only input** ([[CLAUDE]] §10), joined on role **R1**. What remains are
the **light builders**. Rationale and detail in [[fe.methodology]] (`[!warning]` block).

## The workers
- **`fe-join-{sto,ttr}`** — join the [[eda]] split with the **heavy-feature files**
  (`pipeline-data/input/csv/heavy_features/`, [[data-folder]]) on role **R1**.
- **`fe-build-{sto,ttr}`** — build the **light features** on the joined frame: generic
  (`has_human_face`, `has_transcription`, `is_holiday`, `is_working_hours`), **temporal**
  (10 from R5: hour/day/month/seasonality/rolling), **story-group** (5, **STO only** —
  semantic phase, not purely deterministic), **text** (STO from `transcription`; TT-R from
  `post_caption` / cleaned IT/EN variants supplied as input). The **domain lexicons**
  (disclosure hashtags, CTA) are verbatim in [[fe.lexicons]].
- **`fe-summary`** — terminal fan-in: congruence checks + assembly of the FE context file +
  writing of the two final datasets.

## Output
- `pipeline-data/output/data/stories_fe.parquet`, `…/reels_tiktok_fe.parquet`.
- `pipeline-data/output/findings/FE_context.md` (hand-off to [[prep]], with a machine-readable YAML block).
- Deterministic gate (a step of the [[orchestrator]], not a worker) → [[prep]].

## FE ↔ PREP boundary
FE **builds and describes** (idea / why / how / role / origin), and marks the **candidate targets**
per track. It does **not** do cleaning, dedup, NA-handling, encoding, scaling — all of that is [[prep]],
in a **cross-validation / leak-free** regime, protecting the target.

## Operational detail in [[fe.methodology]]
Worker DAG, plan contract, recipe of each feature (Idea/Why/How), join binding rules,
context-file schema, gate, deploy policy, what to log.
