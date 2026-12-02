---
type: glossary
title: Glossary
tags: [domain, pipeline]
status: in-progress
updated: 2026-06-04
---

# Glossary

Domain terms (influencer marketing) and pipeline terms. To be enriched at every ingest.

## Pipeline
- **Track** — one of the two parallel paths from [[eda]] onwards: **STO** and **TT-R**.
- **STO** — Stories. Track with its own target and its own features.
- **TT-R** — Reels / TikTok. Track with its own target and its own features.
- **Binding** — semantic mapping of the new dataset's columns onto the expected roles → [[adaptive-binding]].
- **Manager (block)** — block planner that reads the md, inspects the real data and returns a plan ([[CLAUDE]] §9); the [[orchestrator]] spawns the workers from the plan → [[block-manager]].
- **Gate / validation gate** — deterministic check between blocks → [[validation-gates]].
- **methodology.md** — operational md per block that the agents read to know *what/why/how*.
- **Deploy** — execution on a new dataset **without reconfiguration**.

## Domain (influencer marketing)
- **Sponsored content** — post published by a creator in collaboration with a brand.
- **Performance** — a KPI (R7) divided by its visibility denominator (reach), compared
  within the same sector (R8); see [[model.methodology]].

> As you bring in new domain sources (not included in this repository), I expand this section
> with the precise domain terms (metrics, targets, KPIs).
