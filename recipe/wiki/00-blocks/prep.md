---
type: block
title: PREP block — Data Preparation
tags: [pipeline/prep]
status: in-progress
updated: 2026-06-06
---

# PREP block — Data Preparation

The **DP Manager** ([[block-manager]]) reads [[prep.methodology]] and **returns a plan**
([[CLAUDE]] §9) on the **two tracks** (STO, TT-R); the [[orchestrator]] **spawns** the subagents from the plan.

## Scope decided (2026-06-05) — "light" PREP
PREP is a **deterministic filter**, not a transformer. It handles:
- **Column check** (sanity against `FE_context.md` → tracks_detail).
- **Duplicates** — check + removal.
- **Per-column NA-typing** — **types** every NaN, distinguishing **structural NAs** (= "not applicable by
  design": e.g. `face_*` when there is no face, audio features when there is no audio, `transcription` missing)
  from **genuine NAs** (data error). The structural ones are **resolved with a documented sentinel**
  (`na_fill` — out-of-range constant for numerics, `'missing'` for categoricals; logged, and a sentinel
  is a **recipe constant, not a fit** → leak-free) and marked `na_kind: structural`; the genuine ones are
  **labelled `na_kind: genuine` and left in place** — drop-per-target / imputation (data-fit) are
  **deferred to the prep-specialist of [[model]]** (in CV), so every notebook arrives with **as many rows as possible
  and the complete information**. PREP drops **only** duplicates + universally broken rows (R1/R5).

**Encoding and scaling are NOT PREP's job.** They live in the **per-model prep-specialist** of the
[[model]] block, inside the **cross-validation**, so as to stay leak-free by construction (fit on train only,
transform on train+test of the fold). Consequence: the input to the "no non-structural NAs" gate is
**materialized** (deterministic row filters); encoding/scaling are **deferred**.

## Output
**Two filtered datasets** (one per track) + a `PREP_context.md` with, for each column, `na_kind` +
`na_fill` (`structural` resolved via sentinel | `genuine` labelled → MODEL) and the `target_candidate`
propagated from FE (passed **raw**) — so [[model]] knows what to resolve in CV and what to protect from the CV.
Gate → [[model]].

## Gate
**Complete NA contract** (every NaN typed `structural | genuine`) + only dup/universally-broken rows
(R1/R5) removed + `target_candidate` still **raw** (not scaled/encoded/imputed) + reconciliation of the
row counts against [[fe]] ([[validation-gates]]).

## Operational detail in [[prep.methodology]]
Per-column NA-handling strategy, format of `PREP_context.md`, contract towards the MODEL
prep-specialist (what remains to be done in the CV).
