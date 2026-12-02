---
type: concept
title: Split rule
tags: [pipeline/cross-cutting, pipeline/eda]
status: consolidated
updated: 2026-06-04
---

# Split rule

The rule that separates the data into the pipeline's **two tracks**:
- **STO** — Stories.
- **TT-R** — Reels / TikTok.

## Principle
It is defined **once only in the [[eda]] block** and **propagated** to all downstream blocks
([[fe]], [[prep]], [[model]], [[business]]), which from there on work on a double track with
different targets and features.

## Operational rule
The operational rule **already exists**, defined in [[eda.methodology]] (section *Binding rules →
Split rule*, with the machine-readable YAML block in §1 of `EDA_context.md`, the validation and the
fail-and-diagnose). In short:
- **Discriminant: role R4** (content-type). Story-type categories → **STO**; feed-video
  categories (reel / tiktok) → **TT-R**.
- The split is **deterministic** — it depends only on the role-map inherited from [[data]], **not**
  on the exploration — so in EDA it runs **in parallel** with the explorations, not downstream of them.
- Validation: the sum of the `row_count` of the present tracks `== input_row_count`, every present track
  non-empty, at least one track present, no duplicated row. An absent track (e.g. no Stories)
  is a logged condition, not an error ([[eda.methodology]]). If R4 is missing or has unmappable categories → **fail-and-diagnose** ([[deploy-policy]]).

Full detail, rationale (differential KPIs per track) and how-to: [[eda.methodology]].
