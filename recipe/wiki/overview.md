---
type: overview
title: Overview — living map of the agentic pipeline
tags: [pipeline]
status: in-progress
updated: 2026-06-06
---

# Overview — agentic pipeline

Living map of the project. This page is the summary that evolves with every ingested source.
Founding source: the original project summary; diagram: the original design diagram (not included in this repository).

## Objective

Agentic workflow that **replicates on a new dataset** the performance analysis of sponsored
content in influencer marketing. Deploy happens **without reconfiguration**. For this reason the top-priority
objectives are **robustness, reproducibility and traceability of decisions**.

## The three pillars

1. **Obsidian — knowledge base (markdown only).** *This vault.* It contains the "what, why
   and how": context, domain material, [[glossary]], [[split-rule]], LLM categories/prompts
   and a `methodology.md` for each block. It is the knowledge the agents read — not the code nor the data.
2. **Local data workspace — repository.** → [[data-folder]] (`pipeline-data/`).
   Incoming tabular dataset + `.mp4` video folder, plus all the artifacts produced
   (intermediate datasets, plots, model outputs). It is **interchangeable**: in deploy it is enough to point
   to the new folder, without touching skills or code.
3. **Agent architecture.** The dense pipeline of managers and specialized subagents that runs
   the analysis. See [[block-manager]].

## Operating principles

- **Replicate the methodology, not the values.** The recipe is fixed and documented in the `md` files.
  On the new dataset only the *binding* changes → [[adaptive-binding]].
- **md vs code vs agent.** The `md` files are documentation written by you (instructions + rationale);
  the code runs on the data; the agent is the brain that reads the md, writes and runs the code and
  checks its results. The notebooks serve to write the `md` files well.
- **Block manager per block** → [[block-manager]]: not a node at the end of the flow, but a
  **planner** that reads the block's `methodology.md`, inspects the real data and **returns a
  plan** ([[CLAUDE]] §9). The [[orchestrator]] **spawns** the subagents from the plan — the manager neither
  spawns nor executes.

## The 6 blocks (flow left → right)

| # | Block | In short |
|---|---|---|
| 1 | [[data]] | 3 data agents (1 from Obsidian, 2 from local) → summary agent → context file |
| 2 | [[eda]] | 3 workers in parallel (name standardization + **SPLIT** on R4 ∥ tabular exploration ∥ video) → fan-in `eda-plot` (plots + context file). From here on **2 tracks**: STO and TT-R |
| 3 | [[fe]] | **Join** (EDA split ⨝ heavy-feature files on R1) → **Build** (light features) → **Summary**: 2 enriched datasets |
| 4 | [[prep]] | **Deterministic filter**: column check, dup, per-column NA (structural resolved via sentinel, genuine **labelled and deferred to MODEL**). Encoding/scaling **not here** — they live in MODEL's prep-specialist inside the CV |
| 5 | [[model]] | **Per model-unit** (N = target × R4 segments × model registry, enumerated by the manager): chain **prep-spec** (leak-free encoding/drop) → **model-agent** (fit in CV) → **diagnosis** (robustness + methodology check + SHAP response bootstrap), **in parallel across units** → fan-in. Recipe = Frank & Hall ordinal on RF; Reels/TikTok = 2 units inside TT-R |
| 6 | [[business]] | chain **`ba-insights` → `ba-design`**: **1 single PDF report + 1 single HTML dashboard**, evidence-bound, STO/TT-R sections stratified by unit/industry |

From EDA onwards everything proceeds on **two tracks**: **Stories (STO)** and **Reels/TikTok (TT-R)**,
with different targets and features.

## Cross-cutting components

- [[orchestrator]] — checkpoints, error handling, hand-off for the context window, 5h limit.
- [[validation-gates]] — deterministic checks between blocks: points where the orchestrator
  stops and diagnoses (never a blind retry — [[deploy-policy]]).
- [[decision-log]] — every agent records bindings and choices: material for the critical evaluation
  of the deploy (traceability).

## Decision on deploy (taken)

Since nothing is reconfigured in deploy, a policy was needed for when the new dataset is
*structurally* different (a variable is missing, a new one appears). **Decided: fail-and-diagnose**
— stop and diagnose the cause; never adapt autonomously nor retry blindly. Detail in
[[deploy-policy]]; every block adapts it in the *Block-specific deploy policy* section.
