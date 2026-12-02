---
type: concept
title: Adaptive binding
tags: [pipeline/cross-cutting, deploy]
status: consolidated
updated: 2026-06-04
---

# Adaptive binding

The mechanism that makes it possible to **replicate the methodology, not the values**.

## Idea
The recipe (definitions of features, targets, models, validation scheme) is **fixed** and
documented in the `md` files. On the **new dataset**, the only thing that changes is the *binding*: the agent
**semantically maps the new columns onto the expected roles**. The methodology is replicated identically;
the values and the fitted parameters are not.

## Consequences
- It is what makes deploy possible **without reconfiguration**.
- Every binding decided must be recorded in the [[decision-log]] (traceability).
- When binding is not possible because the dataset is *structurally* different, the
  [[deploy-policy]] steps in.
