---
type: block
title: DATA block
tags: [pipeline/data]
status: in-progress
updated: 2026-06-04
---

# DATA block

First block. The [[block-manager|DATA Manager]] reads [[data.methodology]], inspects the real
data and **returns a plan** ([[CLAUDE]] §9); the [[orchestrator]] **spawns** the subagents from the plan.
The manager plans; it neither spawns nor executes.

## Agents
- **Data agent 1 (Obsidian):** reads the context from the knowledge base — *excluding the methodology
  `md` files*.
- **Data agent 2 (local):** reads the **tabular dataset** from [[data-folder|`pipeline-data/input/csv/`]].
- **Data agent 3 (local):** reads the **`.mp4` videos** from [[data-folder|`pipeline-data/input/video/`]].
- **Summary agent:** receives from the three and produces the **context file** for the next block.

## Flow
3 data agents (fan-in) → summary agent → context file → gate → [[eda]].

## Output
Context file that feeds the [[eda]].

## Operational detail in [[data.methodology]]
What to extract from the Obsidian context, the expected structure of the tabular dataset and of the videos, and the format of the
context file produced: all defined in the methodology (filled in).
