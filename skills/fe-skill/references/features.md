# FE reference — builders, the join policy, and the FE_context.md shape

Supports the FE block. `fe.methodology.md` in `wiki/` decides *which* features to
build (STO = 23, TT-R = 26; the FE gate
validates the **actual machine-readable `feature_count`**, not these nominals, exact
recipes in §3); this file is the deterministic *how*. When they disagree, the methodology wins.

## The one rule that matters most

`target_candidate` has a single definition, in `inherit_and_target.py`:

```python
target_candidate(role) == role in {"R7-engagement", "R7-conversion"}
```

The role value **carries its R7 sub-role suffix** (DATA inferred it, EDA passed it
through). `R7-awareness` (e.g. `reach`, a denominator) is **false**. Never
`role.startswith("R7")` (flags awareness) and never `role == "R7"` (the bare
bucket never occurs). The emitter recomputes this and refuses to write if a stored
value disagrees — so the historic bug cannot reach `FE_context.md`.

## Heavy-feature join policy (fixed names, OPTIONAL presence)

The R1 key is resolved by role; every other heavy column is matched by its **fixed
literal name** (the schema contract the team preserves offline). Presence is NOT
guaranteed:

| Situation | Action |
|-----------|--------|
| heavy file/folder absent | conditional-skip + log (light-only run) |
| expected contract column absent | skip + log (the built feature it feeds skips) |
| extra / pass-through column present | **carried through** (BERT-5, tone, audio, similarity, hook…) — NOT an error |
| R1 not unique on a heavy file / row count changed by the join | **fail-and-diagnose** (structural) |

`heavy_contract.json` (optional, informational — drives only the absent-column log):

```json
{ "heavy_text": ["transcription","cleaned_caption_it","cleaned_caption_en","has_cta","cta_type"],
  "heavy_visual": ["archetype_hook_code","brand_signal","product_signal"] }
```

## fe_plan.json (lower-level toolkit, not used by the standard build)

A list of build steps; apply only what `fe.methodology.md` §3 asks for. Column
names are the **standardized / contract** names (resolve dataset columns by role
from the plan binding, never hard-code).

```json
[
  {"op": "temporal",      "cols": ["post_creation_datetime"]},
  {"op": "time_slot",     "cols": ["post_creation_datetime"], "params": {"morning_start": 7}},
  {"op": "holiday_it",    "cols": ["post_creation_datetime"]},
  {"op": "flag",          "cols": ["first_face_position_ratio"], "params": {"op": "notna", "name": "has_human_face"}},
  {"op": "rolling_count", "cols": ["creator_name","post_creation_datetime"], "params": {"days": 30, "name": "creator_posts_last_30d"}},
  {"op": "group_agg",     "cols": ["story_group_id","reach"], "params": {"agg": "mean", "name": "group_reach_mean", "family": "story-group"}},
  {"op": "lexicon_regex", "cols": ["cleaned_caption_it"], "params": {"lexicon": "cta_keywords_it", "name": "cta_count"}},
  {"op": "hashtag_not_in","cols": ["post_caption"], "params": {"lexicon": "sponsored_tags", "name": "n_of_not_adv_hashtags"}}
]
```

| op | inputs | produces | family |
|----|--------|----------|--------|
| `temporal` | 1 date col | hour_of_day, day_of_week, month, quarter, week_of_year, is_weekend | temporal |
| `time_slot` | 1 date col | time_slot (night/morning/afternoon/evening; cut is tuned + logged) | temporal |
| `holiday_it` | 1 date col | days_to_holiday (**Italian** calendar, regenerated for the dataset's years) | temporal |
| `flag` | 1 col | 1 binary flag (notna/gt/lt/eq/contains; rule logged) | flag |
| `rolling_count` | group col + date col | backward-looking count in (t−days, t) — **causal, no leakage**; first occurrence = 0 | rolling |
| `group_agg` | group col + value col | 1 transform aggregate (story-group core) | story-group |
| `lexicon_regex` | 1 text col | regex-pattern hit count (e.g. `cta_count` from `cta_keywords_it`) | text |
| `hashtag_not_in` | 1 text col | count of `#\w+` tags NOT in a set (e.g. `n_of_not_adv_hashtags`) | text |
| `adjectives` | 1 EN text col | `adj_count`, `superlative_count`, `adj_density` (TextBlob Penn-Treebank POS on `cleaned_caption_en`; JJ*/JJS; density = adj_count/total_words) | text |

Every primitive asserts the **R1 key and row count are unchanged** → else
fail-and-diagnose. The **`adjectives`** primitive (deterministic TextBlob POS on the
provided EN text `cleaned_caption_en`) builds `adj_count`/`superlative_count`/`adj_density`.
**Heavier NLP is not a primitive of this toolkit** — `mood_score`/`personal_score`
(TextBlob polarity/subjectivity on `cleaned_*_en`), `n_of_emojis` (the `emoji` lib) and
`num_words` (letter-token regex) are computed deterministically by `build_fe_track.py`, the
script the standard FE build runs. The optional semantic refinement of story groups is not
implemented.

## FE_context.md shape (the PREP handoff contract)

- **frontmatter** — `block: FE`, `status`, `generated_for: PREP`, `tracks: [STO, TT-R]`, `artifacts`.
- **§1 Feature inventory per track** — the machine-readable block: `role_map` mapping +
  `tracks_detail.{STO,TT-R}.{path, row_count, join.{key_role,match_rate,unmatched_rows},
  feature_count, columns[].{name, origin: built|heavy_input|inherited_eda, dtype, role,
  target_candidate}}`.
- **§2 Join & build reconciliation** — per-track row counts reconciled vs the EDA split, join match rate, feature counts.
- **§3 Missing-value / flag map** — structural vs genuine NA, built flags, the tuned runtime parameters (→ `decision_log_FE.jsonl`).
- **§4 Forward-pointers to PREP** — deferred ideas (deep transcription check, imputation, encoding/scaling) — descriptions only.
- **§5 Anomalies / notes**.

Leakage exclusions are **not** here — MODEL decides them inside CV. FE records only
provenance (`origin`) and the target candidates (`target_candidate`).
