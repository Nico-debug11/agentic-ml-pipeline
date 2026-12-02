---
type: concept
title: Decision log (of the pipeline)
tags: [pipeline/cross-cutting]
status: consolidated
updated: 2026-06-06
---

# Decision log (of the pipeline)

A register present **throughout the whole pipeline**: every agent records in it the **adaptive bindings**
(see [[adaptive-binding]]) and the **choices** made — including the **ambiguous / data-tuned
parameters** (e.g. thresholds, fills, semantic merges) with their **motivation, doubts and reasoning
about the consequences (downstream too)** *before* proceeding. Consistency with the [[validation-gates]]:
the gate stays **deterministic *given* the chosen and logged parameter** (pass/fail with respect to that
value) — flexibility is tracked here, determinism stays where it matters.

## Where it lives (path)
A **runtime** artifact in `pipeline-data/output/findings/`, **one file per block**:
`decision_log_<BLOCK>.jsonl` (e.g. `decision_log_FE.jsonl`), where `<BLOCK>` is the `block` id of the
plan contract ([[CLAUDE]] §9; values `DATA | EDA | FE | PREP | MODEL | BA`, see [[block-manager]]).
**Append-only JSONL** format (one JSON line per decision): at once **human-readable** and **parsable**
by the evaluation step at the end of the run. Path convention: [[data-folder]], [[CLAUDE]] §10. It is written
by the pipeline agents (it is not writing into the wiki — consistent with [[CLAUDE]] §10).

## Why it matters
It is the material for the **critical evaluation of the deploy**. Traceability of decisions = a top-priority objective.

## Not to be confused
This is the **pipeline's runtime** log (the agents' choices). It is **different** from the
**vault** log (`log.md`, not included in the public copy), which records wiki operations (ingest/query/lint).
