---
type: concept
title: Deploy policy
tags: [pipeline/cross-cutting, deploy]
status: in-progress
updated: 2026-06-04
---

# Deploy policy

Since **nothing is reconfigured** in deploy, a rule is needed for when execution encounters
an anomaly: a real error (a step that breaks), a failed [[validation-gates|gate]], or
a **structurally different** dataset (an expected variable is missing, or a new one appears).

## Decision taken — fail-and-diagnose
*(Project decision, 2026-06-04.)*

**Fixed policy: as soon as an anomaly occurs, stop and diagnose the cause.** No
**blind retries**, no **autonomous adaptation** that silently carries on. The pipeline
steps back, isolates the breaking point and exposes the *why* before any resumption.

Compared with the two options that were on the table, this is **"fail-and-report" reinforced by a
diagnosis**, and the opposite of "adapt autonomously":

1. **Fail-and-report → CHOSEN.** The [[validation-gates|gate]] blocks; you stop,
   understand the cause, record it in the [[decision-log]]. Only then do you decide what to do.
2. **Adapt autonomously → DISCARDED.** An extended [[adaptive-binding]] that carries on by itself
   would hide the anomaly: unacceptable for a system that must be reproducible and
   traceable.

> The [[adaptive-binding]] remains the *normal* tool for mapping different column names onto the
> expected roles. The policy here concerns the **exceptional case**: when the binding (or a step)
> **does not succeed**, it is not forced — you fail and diagnose.

## Notes
- It is still worth distinguishing by *type* of difference (missing vs new variable; key vs
  secondary feature) in the **diagnosis**, but the *response* is the same: stop + explanation.
- This policy must end up written in the `methodology.md` of the blocks concerned (section
  *Block-specific deploy policy*), because it is what the agents will read in deploy.
