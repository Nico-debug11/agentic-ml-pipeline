# Binding reference — roles, sub-roles, and reading meaning

Supports step 2 of the DATA block (comprehension). It is a **catalogue and a
method**, not a substitute for `data.methodology.md` — when they disagree, the
methodology in `wiki/` wins. Resolve every column **by meaning**, never by
matching its header string. The authoritative role contract lives in the vault
(`CLAUDE.md` §9 + `data.methodology.md` *Binding rules*); this is the working
summary the DATA block reasons against.

## Role catalogue (R1–R10)

- **R1** — record identifier / video join-key (unique, one row per media; matches
  the media filenames). **Required.**
- **R2** — creator identity (handle / name / channel / profile URL).
- **R3** — creator attributes (gender, follower count at posting time).
- **R4** — content-type / format discriminator → **the SPLIT basis** (story-like →
  STO; reel/tiktok → TT-R). Getting R4 right in DATA is what lets EDA split
  deterministically. **Required.**
- **R5** — temporal stamp (posting date and/or time). **Required.**
- **R6** — textual content (caption); availability may be track-dependent.
- **R7** — performance KPIs, recorded **with their sub-role** (see below).
- **R8** — brand / campaign attributes, with sub-types (see below).
- **R9** — pre-derived media / aesthetic features, **OPTIONAL, inline only** (may
  be absent on a new dataset — bind if present, do not fail). Heavy-feature files
  are NOT DATA's responsibility (FE joins them on R1).
- **R10** — the `.mp4` media corpus, keyed by R1.

### R7 sub-roles — encoded INTO the role value (load-bearing)

The R7 sub-role decides the rate target downstream (FE marks `target_candidate`,
MODEL binds numerator/denominator by sub-role), so it must be read from *meaning*
and written **as part of the role string** — `R7` alone is not enough:

- **`R7-awareness`** — top-of-funnel reach / impressions / views. The rate
  **denominator**. (FE will NOT mark it `target_candidate`.)
- **`R7-engagement`** — likes / comments / saves / shares. A rate **numerator**.
- **`R7-conversion`** — clicks / taps / swipe-ups / purchases. A rate **numerator**.

> A classic historic bug was treating an awareness denominator (e.g. `reach`) as a
> target. Encoding the sub-role in the role value at the source prevents it: write
> `role: "R7-awareness"`, not `role: "R7"`. **Do not** model the sub-role as a
> separate field, and **do not** carry `target_candidate` here — that is FE's job
> (DATA's schema has no `target_candidate` and no `na_kind`; NaN meaning is
> described in prose / `na` notes only).

**At least one `R7-awareness` AND at least one `R7-engagement`/`R7-conversion`**
must be bound (a rate target needs both ends) — else fail-and-diagnose.

### R8 sub-types — encoded INTO the role value

- **`R8-brand`** — the brand identity; the grouping key for FE's story-group (STO)
  and the `brand_*_last_30d` features. **Required.**
- **`R8-industry`** — the sector / industry; the binning key for MODEL's
  within-industry target, its forced feature and per-industry diagnostics.
  **Required.**
- Plain **`R8`** — other brand/campaign attributes (e.g. brand country, brand audience size)
  that are neither the identity nor the industry.

## The four comprehension questions (per column)

For every column in `profile_DATA.json`, answer in order:

1. **Meaning** — its real-world referent, in the words of the `wiki/` domain pages.
2. **Role** — R1–R10, with the **R7/R8 suffix in the role value**, from meaning.
3. **Implications** — inter-column relationships: numerator/denominator pairs,
   sibling KPIs, the R1 join key, the R4 segment column. Record them in `implies`.
4. **NaN semantics** — structural (cannot exist for this row kind, e.g. a story
   metric on a reel) vs genuine (should exist, absent). DATA **reads** this; PREP
   resolves it. A structural NaN pattern often reveals the true role/track.

## `role_map_DATA.json` shape (the binding the agent produces)

One entry per dataset column; the `role` value already carries the suffix:

```json
{
  "reach": {
    "role": "R7-awareness",
    "meaning": "accounts that saw the content (awareness, top-of-funnel)",
    "implies": ["denominator of the engagement/conversion rate", "exclude from rate-target features (leakage)"]
  },
  "total_clicks": { "role": "R7-conversion", "meaning": "link clicks (conversion numerator)" },
  "industry":     { "role": "R8-industry",  "meaning": "brand sector / vertical" },
  "filename":     { "role": "R1",           "meaning": "media join key, one row per media" }
}
```

`role` must be one of: `R1 R2 R3 R4 R5 R6 R7-awareness R7-engagement R7-conversion R8 R8-brand R8-industry R9 R10`.
`meaning` is recommended; `implies` is optional. `emit_data_schema.py` validates
the roles and refuses (fail-and-diagnose) on an invalid/unmapped role.

## Worked example (illustrative — confirm against the real methodology)

Profiler reports numeric `reach`, 0% missing on stories, present on all rows,
large range.

- Meaning: people who saw the content (awareness), per the domain pages.
- Role: **`R7-awareness`** (the rate denominator).
- Implications: denominator of the engagement/conversion rate; exclude from the
  features of any rate target to avoid leakage downstream.
- NaN: a KPI that is 100%-missing on one track is **structural** (that metric does
  not exist for that platform/format) — a signal for the R4 track split, not an
  error.

→ `role_map_DATA.json` entry:

```json
"reach": {
  "role": "R7-awareness",
  "meaning": "accounts that saw the content (awareness, top-of-funnel)",
  "implies": ["denominator of the engagement/conversion rate", "exclude from rate-target features (leakage)"]
}
```
