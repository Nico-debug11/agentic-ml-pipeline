---
type: concept
title: Orchestrator
tags: [pipeline/cross-cutting]
status: consolidated
updated: 2026-06-06
---

# Orchestrator

Cross-cutting component that **governs the entire flow** of the pipeline, from [[data]] to [[business]].

> **Authoritative operational spec:** [[CLAUDE]] §11 — *Plan execution* (inter-block Pipeline DAG, per-block
> loop, gate application via `plan.gate_ref`, fail-and-diagnose). This page is its **descriptive
> summary**; the executable rules are in §11. The orchestrator is the **deterministic control-plane**:
> it reads the **plan** (§9), **not** the domain `methodology.md` files.

## Responsibilities
- **Spawning the agents.** It spawns the [[block-manager|manager]] of each block and, from the **plan**
  that the manager returns ([[CLAUDE]] §9), **spawns the workers** and governs their execution. It is
  the **only** component that instantiates agents — the manager plans and does **not** spawn.
- **Checkpoints** along the flow.
- **Error handling.**
- **Hand-off for the context window** (handing over when the context fills up).
- **5h limit** on execution.

## Relations
It relies on the [[validation-gates]]: they are the points where the orchestrator **stops and diagnoses;
it resumes only after the diagnosis** (consistent with the [[deploy-policy]] = fail-and-diagnose; no blind
retry nor autonomous adaptation).
