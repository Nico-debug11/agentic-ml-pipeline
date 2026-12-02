---
type: methodology
title: Template — methodology.md
tags: [pipeline/methodology, template]
status: consolidated
updated: 2026-06-04
---

# Template — `methodology.md`

> Copy this structure for every block. It is the **operational** document that the block's
> [[block-manager]] reads to know *what to do, why and how*, and from which — after the
> [[adaptive-binding]] on the real data — it derives the **plan** ([[CLAUDE]] §9); the [[orchestrator]]
> **spawns** and executes the workers from the plan. Written by you. **Replicate the methodology, not the values.**

## Block objective
*(What the block must produce, in one sentence.)*

## Expected inputs
*(Incoming files/structure. State the **roles** of the columns, not the specific names of the current
dataset — the binding will map the new names onto these roles.)*

## Subagent roles
*(A list: for each subagent, what it does and with what rationale.)*

*(**Worker DAG — mandatory, and it goes BEFORE the worker sub-sections** — first the topology, then
the details (fixed convention, cf. `data.methodology` / `eda.methodology`). Besides the prose,
include an **explicit DAG block** with the **fixed** topology of the dependencies between workers — the
block's slice of the pipeline (cf. the structure diagram). It is the only piece of the plan that does **not**
depend on the dataset: the manager **copies** it into `depends_on` ([[CLAUDE]] §9) instead of inferring it from the
prose, and prunes a node only via `skip`. The edges live **only** here (single source of truth); the
prose remains for the why/how. The *Playbook* refers to it. Form:)*

```text
# Worker DAG — fixed topology. Copy into `depends_on`; prune only via `skip`.
<worker-a>:      []                          # parallel
<worker-b>:      []                          # parallel
<worker-fan-in>: [<worker-a>, <worker-b>]    # fan-in barrier (terminal)
```

*(Then, **after the DAG**, give each worker a **sub-section with a stable ASCII heading** (e.g.
`### worker-name`): that anchor is the plan's `role_ref` — see [[CLAUDE]] §9.)*

## Block playbook
*(The block's **choreography**, at the methodological level — not the implementation level. It describes how the
roles combine: the **sequence** of steps, what goes in **parallel** and what is constrained in
series, the **hand-offs** (what passes from one step to the next) and where the **gate** fires.
It is the adaptation, for this specific block, of the single contract of the [[block-manager]]:
the manager's structure is the same for all blocks, here only how it is applied changes.
From EDA onwards take into account the **two tracks** STO / TT-R — see [[split-rule]].)*

## Procedure (what / why / how)
*(The steps of the methodology. For each: what is done, why, and guidance on how — libraries,
parameters in principle, criteria.)*

## Binding rules
*(How to map the new columns onto the expected roles; synonyms, heuristics, ambiguous cases.)*

## Expected outputs
*(Files/structure produced, which feed the next block.)*

## Validation gate
*(Deterministic checks to pass — see [[validation-gates]].)*

## Block-specific deploy policy
*(What to do if the input is structurally different — see [[deploy-policy]].)*

## What to log
*(Which bindings and choices to record in the [[decision-log]].)*
