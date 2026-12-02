---
type: concept
title: Validation gates
tags: [pipeline/cross-cutting]
status: in-progress
updated: 2026-06-06
---

# Validation gates

**Deterministic** checks placed **between blocks**. They are the points where the [[orchestrator]] **stops
and diagnoses; it resumes only after the diagnosis** (consistent with [[deploy-policy]] = fail-and-diagnose:
never a blind retry, never autonomous adaptation).

## Examples of checks
- Row/key count after the **Join** ([[fe]]).
- Expected columns after **FE** ([[fe]]).
- **NA contract after PREP** ([[prep]]) — **every** NaN is **typed** in the PREP context file with
  `na_kind` (`structural | genuine`). *Structural* NAs (e.g. `face_*` when there is no face, audio features
  when there is no audio, `transcription` missing) are **resolved with a documented sentinel**
  (`na_fill` — out-of-range constant for numerics, `'missing'` for categoricals; logged) and marked
  `structural`; *genuine* NAs are **labelled and left in place** — drop-per-target / imputation are
  **deferred** to the per-model prep-specialist of [[model]] (in cross-validation). PREP removes **only** exact duplicates and
  **universally broken** rows (join-key R1 / temporal R5 missing); the `target_candidate` columns stay **raw**
  (not scaled/encoded/imputed). Row-count reconciliation against [[fe]].

## Nature
Deterministic (not probabilistic): they either pass or they don't. Distinct from the statistical diagnosis of the
models ([[model]]).
