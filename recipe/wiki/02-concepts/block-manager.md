---
type: concept
title: Block manager
tags: [pipeline/cross-cutting]
status: consolidated
updated: 2026-06-06
---

# Block manager

Every block has a **manager** that operates on the **entire block** (the block rectangle of the
diagram). **It is not a node at the end of the flow** nor an executor, but a **planner**: it produces the
block's plan, which the [[orchestrator]] then spawns and executes.

## What it does
It is a **planner**, not an executor. Concretely:
1. It reads its own block's `methodology.md` from Obsidian (this vault).
2. **It inspects the real data.** In **DATA** it performs the [[adaptive-binding]] (infers the columns →
   roles map); in the **downstream** blocks (EDA→BA) it **does not re-bind** — it inherits the upstream role_map and copies it
   into the plan by **pass-through** ([[CLAUDE]] §9).
3. **It returns a structured plan** ([[CLAUDE]] §9) — workers, `role_ref`, `depends_on`, binding and
   **`gate_ref`** (the pointer to the methodology's *Validation gate* section, which the orchestrator follows to
   apply the gate — §11) — and **neither spawns nor executes anything**.
4. The [[orchestrator]] reads the plan, **spawns** the workers and governs their execution (checkpoints,
   [[validation-gates|gates]], errors).

## The managers per block
- **DATA Manager** → [[data]] / [[data.methodology]]
- **EDA Manager** → [[eda]] / [[eda.methodology]]
- **FE Manager** → [[fe]] / [[fe.methodology]]
- **DP Manager** → [[prep]] / [[prep.methodology]]
- **Model Manager** → [[model]] / [[model.methodology]]
- **BA Manager** → [[business]] / [[business.methodology]]

From EDA onwards the managers operate on **two tracks** (STO, TT-R) — see [[split-rule]].

## Three labels, same block: `block` id ↔ folder ↔ manager
*(Disambiguation, 2026-06-04.)* Two blocks have **different names** depending on the context. The
**canonical** form is the **`block` id**: it is the one the [[orchestrator]] routes on (`block` field of the
plan contract, [[CLAUDE]] §9) and the one to emit in the plan and use in the artifacts.

| `block` id (§9) | folder / file (`wiki/`, `*.methodology`) | manager (diagram + stub) |
|---|---|---|
| `DATA` | `data` | DATA Manager |
| `EDA` | `eda` | EDA Manager |
| `FE` | `fe` | FE Manager |
| **`PREP`** | **`prep`** | **DP Manager** (Data Preparation) |
| `MODEL` | `model` | Model Manager |
| **`BA`** | **`business`** | **BA Manager** (Business Analytics) |

The rows in bold are the only ones where the three names diverge (`PREP`/`prep`/DP and `BA`/`business`/BA):
"DP Manager" and "BA Manager" are only **display labels** of the diagram, not routing ids.

## A single structure, adapted per block
*(Project decision, 2026-06-04.)* The manager's **structure** is **the same for all blocks**:
same behaviour contract (reads its own `methodology.md`, inspects the real input —
[[adaptive-binding]] in DATA, inherited role_map downstream — plans the block's workers; the orchestrator then
applies the gate). What changes from one
block to another is only the **adaptation**, driven by the `methodology.md` — in particular by the
*Block playbook* section (see [[_template-methodology]]). There is no need for six different conceptual
managers: one is enough, parametrized by the block in which it operates.

## The diagram's «input» node is absorbed (EDA → BA)
*(Project decision, 2026-06-04.)* The original design diagram (not included in this repository) draws a
dedicated **«Agent X input»** node at the start of every block from [[eda]] onwards (EDA, FE, PREP,
MODEL, BA). In the methodologies **this node is not modelled**: loading and dispatching
the input are **absorbed by the manager-planner** (which inspects the real schema) and by each
worker, which reads its own inputs by itself **via the role-map** inherited from upstream ([[adaptive-binding]]).
It is an intentional choice and **repeatable for all blocks** — written here once only so that it does not
look like an oversight in every `methodology.md`. (DATA does not have this node even in the diagram.)
