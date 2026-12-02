---
name: business-skill
description: Deterministic helper toolkit for the BA (business analysis) terminal block of the agentic pipeline. Use ONLY when a pipeline-* agent is executing the BA block. Provides evidence-bound insight extraction gated on validated diagnostics (only significant, sign-stable drivers on units with methodology_ok and acceptable test metric; otherwise caveat, never an invented claim), the BA_insights.md emitter (machine-readable insights[] each with an evidence field), and the final deliverable renderers (PDF report + HTML dashboard, stratified by unit and industry). EVIDENCE-BOUND / NO-INVENTION. Do not use outside the pipeline.
allowed-tools: Read, Write, Edit, Bash, Glob
---

# business-skill — BA block

Deterministic "how" for BA. Single source of truth: `recipe/wiki/01-methodology/business.methodology.md`. This skill points to it and provides reusable, evidence-bound code — it never restates the domain rules, and when this file and the methodology disagree, **the methodology wins**.

BA is the **terminal** block: it turns the validated MODEL results into business insights and the final deliverables. The danger here is the opposite of every earlier block — not a malformed file, but an **invented claim**. A business reader will act on what BA says, so the one rule that dominates is: **every number, driver and implication must trace to `MODEL_context.md` or a plot.** When the evidence isn't there, BA writes a caveat or `[insufficient evidence]` — never a confident fabrication. The code below makes that the path of least resistance: insights carry their evidence with them, the emitter refuses anything unsourced or over-claimed, and the deliverables can only render what `BA_insights.md` already contains.

## Hard rules (non-negotiable)

- **EVIDENCE-BOUND / NO-INVENTION**: every number/driver/implication comes from `MODEL_context.md` or a plot; insufficient evidence -> `[insufficient evidence]`/caveat, never a fabricated fact.
- Read knowledge from `wiki/` only; the deliverables read **only** `BA_insights.md` (+ plots) — add nothing not in it.
- Gate the actionable claims on the validated diagnostics (significant + sign-stable, methodology_ok). Log to `decision_log_BA.jsonl`.
- BA is terminal; `results-ingest` (write-back to wiki) is a separate post-pipeline step, not part of this block.

## When to use

Only when a pipeline-* agent executes the BA block of the pipeline. Do not use outside that context.

## The BA block is a fixed 2-worker serial chain — which tool each worker runs

The methodology fixes the topology — **not** replicated-per-unit: `ba-insights → ba-design` (terminal, no fan-in). The **BA Manager** copies that DAG + the `role_map` **pass-through** from MODEL into the plan ([[CLAUDE]] §9); it does not re-bind and does not spawn. `ba-insights` runs **two** scripts (extract → emit); `ba-design` runs **two** renderers (PDF + HTML).

| Worker | role_ref | Tool here | Contract artifact (its `outputs`) |
|--------|----------|-----------|-----------------------------------|
| **BA Manager** | — | (reads `units[]` + `role_map`; emits the PLAN) | the PLAN |
| **ba-insights** | `[[business.methodology#ba-insights]]` | `scripts/extract_insights.py` → `scripts/emit_ba_insights.py` | `findings/BA_insights.md` (+ transient `ba_insights.json`) |
| **ba-design** | `[[business.methodology#ba-design]]` | `scripts/render_report.py` ∥ `scripts/render_dashboard.py` | `dashboard/report.pdf`, `dashboard/dashboard.html` |

> `ba_insights.json` is a transient inter-stage handoff; the authoritative artifact is `BA_insights.md` (its machine `insights[]` + `model_validation[]` blocks). `scripts/ba_common.py` is the single source of contract parsing + role resolution + plot resolution + the decision-log helper — shared by every script.

## Design decisions baked in

- **Two stages so the deliverables can't invent.** `ba-insights` reads MODEL and writes `BA_insights.md` (every insight with an `evidence` field). `ba-design` renders the PDF + HTML from **`BA_insights.md` only** — structurally it cannot add an unsourced claim. To let the PDF **start from the model diagnostics** while honouring that boundary, `ba-insights` also emits a `model_validation[]` block (per-unit metrics, overfit gap, per-industry QWK, methodology checks **and every diagnostic plot path**) into `BA_insights.md`; the renderers read the diagnostics from there.
- **Authoritative sources are the MACHINE blocks.** `test_qwk` and `methodology_ok` are read from the `units[]` block (§1), the signed drivers from `shap_by_industry` (§3) — **never** from the prose "Units at a glance" regex (which can silently miss a negative aggregate QWK). The per-driver `mean` is the **response** (within-sector lever effect: `stat: delta` → Δφ flag, `stat: corr` → corr continuous); `significant` / `sign_stable` / `direction` are **inherited** from MODEL §3, not recomputed.
- **The actionable gate is explicit and logged.** An insight is `actionable: true` only when the driver is **significant** AND **sign-stable** on a unit with **`methodology_ok == true`** AND **Test-QWK ≥ `--min-test-qwk`** (runtime floor, logged) AND the per-industry bootstrap is **not degenerate** (`ci_low == ci_high`). Everything else is a **caveat** (sparse industry / weak / unvalidated / degenerate), never dropped silently and never inflated.
- **Verbs are resolved BY ROLE.** A driver is classified from the inherited `role_map` into a *lever* (R9 / brand / flags — "increase/optimize"), a *timing* signal (temporal), a *targeting* axis (R8-industry / R2 / R4 — not a content knob), or a *selection* signal (R3 followers). A structural/temporal driver is therefore never given a nonsensical "increase/optimize" instruction.
- **PDF = written report; HTML = graphical.** The **PDF** (pandoc + LaTeX, with a self-contained matplotlib fallback) starts from each model's diagnostics — describes and validates the confusion matrix, per-industry QWK and overfit gap (plots embedded) — then derives the **descriptive managerial implications** as prose. The **HTML** is the graphical companion: it embeds **all** model-validity plots and carries the concise **recommended actions** as filterable cards.

## The job, in order

### 1. ba-insights (stage A) — extract evidence-bound, gated insights

```bash
python scripts/extract_insights.py --model-context <findings/MODEL_context.md> \
  --data-root <pipeline-data> --out <ba_insights.json> \
  --decision-log <findings/decision_log_BA.jsonl> \
  [--min-test-qwk 0.20] [--sparse-n 20] [--overfit-threshold 0.50]
```

Resolves roles **by role** from the inherited `role_map`, derives one insight per significant + sign-stable driver in `shap_by_industry`, applies the actionable gate, and builds the per-unit `model_validation[]` (diagnostics + plot paths). fail-and-diagnose if `MODEL_context.md` is missing/non-conformant, no unit is validated, or a declared plots dir is absent.

### 2. ba-insights (stage B) — emit BA_insights.md (+ self-check)

```bash
python scripts/emit_ba_insights.py --insights <ba_insights.json> \
  --out <findings/BA_insights.md> --data-root <pipeline-data> \
  --decision-log <findings/decision_log_BA.jsonl>
```

Folds into the exact contract: frontmatter + `insights[]` (methodology schema + `recommended_action`/`action_kind`) + `model_validation[]` + `meta` + prose. Before writing it runs a **self-check mirroring the BA gate**: required frontmatter; each insight's schema + `evidence`; every `evidence.unit` exists in `units[]`; each SHAP plot path exists; **no `actionable: true` on a `methodology_ok == false` unit**. On failure it **refuses to write** (fail-and-diagnose) — the bug-killer.

### 3. ba-design — render the deliverables (from BA_insights.md ONLY)

```bash
python scripts/render_report.py --insights <findings/BA_insights.md> --data-root <pipeline-data> \
  --out-pdf <dashboard/report.pdf> --decision-log <findings/decision_log_BA.jsonl>

python scripts/render_dashboard.py --insights <findings/BA_insights.md> --data-root <pipeline-data> \
  --out <dashboard/dashboard.html> --decision-log <findings/decision_log_BA.jsonl>
```

Both read **only `BA_insights.md`** for the model claims (+ the plot files it references, resolved against `--data-root`). `render_report.py` is the **written** PDF; `render_dashboard.py` is the **graphical** HTML (all validity plots + recommended-action cards). Neither can introduce a model claim not already in `BA_insights.md`.

**Report structure (the report is the FIRST and possibly ONLY source — self-sufficient).** `render_report.py` opens with three framing sections built deterministically, then the evidence-bound core:
1. **Background & context** — the business question, the data, the two tracks, the KPIs (numbers from `BA_insights.md` + the preparation log).
2. **How the analysis was produced — the decision trail** — ALL the per-phase decision logs (`findings/decision_log_*.jsonl`, read via `--findings-dir`, default = the insights folder) retold in plain language by `decision_narrative.py`, **plus the written findings mined from the folder**: `EDA_observations.md` (observations + anomalies, embedded in full), the DATA domain-digest/video-linkage notes, and the per-unit `MODEL_diag_<unit>.md` tuned settings + robustness lines. **Every** logged decision appears explicitly (named, with its values) — leftover kinds get a contentful sentence each, **never a bare tally** ("N decisions recorded" is banned).
3. **The modelling approach** — idea, why this model family, the leak-free design, what the reader gains; Part I opens with a **"How to read the diagnostics"** explainer (QWK, train/CV/test gap, confusion matrix, sparse industries, SHAP-CI bars).
Then: Executive summary → Part I diagnostics → Part II managerial implications → cross-cutting caveats → **Conclusions** (recurring validated levers per track with direction counts, trust summary per model, how to use the report).

**Prose, plots, placeholders.** Part II is **flowing prose composed from the structured insight fields** (driver, direction, SHAP ± CI, action kind, unit confidence; top-4 drivers as sentences, the tail folded into one compact sentence; redundant canned actions dropped) — never the canned "implication:" concatenation (those stay as terse dashboard cards). Every available plot is embedded; a **missing plot is silently omitted (no placeholder)**; the per-unit **Train/CV/Test QWK chart is rendered at design time from the §2 numbers** (derived form-only, themed via `_shared/viz_theme.py`, written to `dashboard/_derived/`).

> **Reader-clean rule (hard).** The deliverables are written for a first-time human reader: their visible text must contain **no internal-machinery references** — no worker/agent ids, no `*_context.md` filenames, no role codes (`R7-*`, `R1`…), no internal flags (`methodology_ok`), no pipeline policy terms. Both renderers run the deterministic **reader-clean self-check** (`decision_narrative.reader_clean_violations`) and **refuse to emit** on any violation; the BA gate re-checks it. The decision-trail section is the ONE deliberate place that may name the decision logs (as the audit pointer); internal traceability stays in `findings/`.

## fail-and-diagnose vs caveat

- **fail-and-diagnose:** `MODEL_context.md` missing/non-conformant (`units[]`/`role_map`/`shap_by_industry` unreadable), no validated unit, a declared plot/artifact absent, or the emitter self-check failing (unsourced / over-claimed / wrong-schema insight).
- **caveat (never invent):** a weak/unvalidated unit, a sparse industry, a degenerate bootstrap, an unverifiable direction — reported with a caveat, not dropped and not inflated. A weak QWK is a finding, not a gate failure.

## What this skill provides

- `scripts/ba_common.py` — single source of contract parsing (MODEL_context `role_map`/`units[]`/`shap_by_industry`/§2/§4 + BA_insights blocks), role resolution, diagnostic-plot resolution by category, the R7-sub-role rate names, the by-role feature action-kind classifier, the decision-log helper.
- `scripts/extract_insights.py` — `ba-insights` stage A: evidence-bound, gated insight extraction + the `model_validation[]` diagnostics block.
- `scripts/emit_ba_insights.py` — `ba-insights` stage B: deterministic `BA_insights.md` emitter with the gate-mirroring no-unsourced / no-over-claim self-check (refuses to write).
- `scripts/render_report.py` — `ba-design`: the written PDF report (pandoc+xelatex, matplotlib fallback); context → decision trail → modelling approach → diagnostics → managerial implications; model claims only from `BA_insights.md`; reader-clean self-check.
- `scripts/render_dashboard.py` — `ba-design`: the graphical, self-contained HTML dashboard (all validity plots + recommended-action cards); reads only `BA_insights.md`; reader-clean self-check on the visible text.
- `scripts/decision_narrative.py` — the deterministic decision-log → plain-language translator (the report's decision-trail section) + the shared `reader_clean_violations()` banned-token check.
- `../_shared/viz_theme.py` — the single source of the visual identity (design tokens, CSS, matplotlib theme) shared with the EDA charts/overview.
- Logos are optional: any PNG placed in `../_shared/assets/` (at most two, alphabetical order) is shown on the report cover and in the dashboard header. The repository ships none.

> **Design layer.** Both renderers carry a shared design system — a light academic theme, tinted neutrals (no pure black/grey), one restrained accent and a modular type/spacing scale. It touches presentation ONLY: the evidence-bound content is unchanged and still comes solely from `BA_insights.md`.

See `references/ba.md` for the insight + model_validation schemas, the actionable gate, the by-role action-kind map, and the PDF/HTML deliverable split.
