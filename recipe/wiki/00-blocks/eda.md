---
type: block
title: EDA block
tags: [pipeline/eda]
status: in-progress
updated: 2026-06-04
---

# EDA block

Exploratory analysis. The **EDA Manager** ([[block-manager]]) reads [[eda.methodology]] and
**returns a plan** ([[CLAUDE]] §9); the [[orchestrator]] **spawns** the subagents from the plan. This is
where the pipeline forks onto the **two tracks**.

## Flow
Three workers **in parallel** — `eda-standard-split` (name standardization + **[[split-rule|SPLIT]]**
on R4), `eda-tabular` (tabular exploration), `eda-video` (media exploration) — then **fan-in** on
`eda-plot` (plots + context file assembly + role_map for [[fe]]).

## Key point — the SPLIT
The [[split-rule]] is defined **here, once only**, and propagated downstream. From this point on, work
proceeds on **two** distinct **tracks**, with different targets and features:
- **STO** — Stories.
- **TT-R** — Reels / TikTok.

## Output
Dataset with standardized names, split applied, exploratory plots → gate → [[fe]].

## Operational detail in [[eda.methodology]]
What the tabular and video EDA check, the name-standardization schema, the exact [[split-rule]]
and which plots to produce: all defined in the methodology (filled in).
