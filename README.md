# agentic-ml-pipeline

> A Claude Code plugin that turns a raw export of social-media posts into a written report through six blocks (DATA, EDA, FE, PREP, MODEL, BA), each planned by a manager agent, carried out by worker agents and checked by a gate before the next block starts.
>
> The method lives in a Markdown recipe and the control flow in a deterministic orchestrator; workers run fixed Python scripts for every computation and every choice is logged, so runs are reproducible and auditable.
>
> Evaluation never lets a creator appear in both training and test, and the final report cannot state anything the model evidence does not support.

![Architecture of the pipeline: the orchestrator, one manager per block, the worker agents, the validation gates and the decision log](docs/pipeline.png)

Under the hood it is a chain of agents kept on rails by plain code: language models plan and execute
the work, while a deterministic script decides what runs and when.

The subject is the performance of branded social content (Instagram Stories, Reels, TikTok): which
characteristics of a post go with higher engagement or conversion, sector by sector. The interesting
part is not the subject but the way the work is organised: the method lives in a Markdown **recipe**, a
deterministic **orchestrator** decides who runs when, generic **agents** plan and execute, a **gate**
checks every block before the next one starts, and the final report is not allowed to state anything
that the model evidence does not support.

> **Status.** This is the public copy of a university group project, with the method as it was built for
> the course. The data, the company material and the working notes are not included; a generator of
> synthetic data with the same structure is, and the pipeline runs end to end on it. Known open points
> are listed under [Future work](#future-work).

## What it does

Six blocks, always in this order. Each block reads the hand-off file of the previous one and writes its
own.

| Block | What happens | Main output |
|---|---|---|
| **DATA** | Inspects the input and infers which column plays which *role* (identifier, creator, content type, KPIs, …) | `DATA_context.md`, role map |
| **EDA** | Splits the data into two tracks by content type (Stories / Reels + TikTok), explores, plots | `EDA_context.md`, `eda_overview.html` |
| **FE** | Builds features: time, text (sentiment, tags, calls to action), story groups; joins pre-computed video features | `*_fe.parquet`, `FE_context.md` |
| **PREP** | Labels missing values by *kind*: structural ones (the source simply has no value) get a sentinel, genuine ones are left to MODEL; validates ranges; fits nothing | `*_prep.parquet`, `PREP_context.md` |
| **MODEL** | One model per track segment and KPI: ordinal classification, leak-free split by creator, diagnostics, SHAP with bootstrap intervals | `models/`, `MODEL_context.md` |
| **BA** | Turns the model evidence into managerial insights, then into a PDF report and an HTML dashboard | `report.pdf`, `dashboard.html` |

## How it is built

```
orchestrator/pipeline.js   deterministic control plane (a script for Claude Code's Workflow tool)
        │  for each block:
        ├─ manager  (agent)  reads the recipe, returns a PLAN: workers, inputs, outputs, dependencies
        ├─ workers  (agents) run in dependency order, in parallel where possible
        └─ gate     (agent)  applies the block's validation checks → pass / stop with a diagnosis

recipe/                    the method, in Markdown: what each block must do and why
skills/<block>-skill/      the how: Python scripts the workers run verbatim, with their own self-checks
```

- **The plan is a contract.** The manager does not execute and the orchestrator does not improvise. The
  manager returns a JSON plan validated against a schema; the orchestrator runs exactly that.
- **Columns are bound to roles.** DATA infers a column→role map once (R1 identifier, R2 creator, R4
  content type, R7 KPIs, R8 brand and sector, …). Every later block inherits it, so the recipe talks
  about roles and not about the column names of one particular export.
- **Fail and diagnose.** A missing input, a join that does not reconcile, a failed check: the pipeline
  stops at that block and writes why. It never retries blindly and never adapts in silence. A weak
  metric is a finding, not a failure.
- **Scripts over free-form code.** Early runs let each worker write its own Python and two workers on
  the same task drifted apart. The skills fix that: workers launch canonical scripts, each script logs
  its own hash, and the gate checks it.
- **Everything is logged.** Every binding, tuned parameter, skip and fallback goes to a
  `decision_log_<BLOCK>.jsonl`, and the report is built from those logs.

## Parts worth reading

- [`skills/model-skill/scripts/frank_hall.py`](skills/model-skill/scripts/frank_hall.py) — ordinal
  classification after Frank & Hall (2001): a K-class ordered target becomes K−1 binary problems
  P(y > k), one random forest each, recombined with a monotonicity constraint. Classes are quantile
  bins of the KPI rate computed **within each sector**, with the bounds fitted on the training fold only.
- [`skills/model-skill/scripts/model_agent.py`](skills/model-skill/scripts/model_agent.py) and
  [`diagnosis.py`](skills/model-skill/scripts/diagnosis.py) — evaluation that does not flatter itself.
  Train and test never share a creator; because a single split is a lottery on small segments, the
  headline metric is a repeated holdout (re-split, re-select, re-fit). Driver effects come from a
  bootstrap over creators with the models **refitted** on each resample, and are reported with a 95%
  interval and a sign-stability rate.
- [`skills/business-skill/scripts/`](skills/business-skill/scripts/) — the evidence-bound chain.
  `extract_insights.py` only emits insights that pass significance, sign stability and model validity;
  `emit_ba_insights.py` refuses to write the hand-off if a claim has no evidence behind it; the two
  renderers read that file and nothing else.
- [`skills/prep-skill/scripts/prep_track.py`](skills/prep-skill/scripts/prep_track.py) — PREP fits
  nothing: it only resolves and validates, so nothing learned from the full data can leak into the model.

## Quick start

Requirements: [Claude Code](https://claude.com/claude-code) with the Workflow tool; Python (developed
on 3.12; every file parses on 3.9+) with the packages in `requirements.txt`; optionally `pandoc` and
`xelatex` for the typeset PDF report (without them the report falls back to a plainer PDF).

```bash
pip install -r requirements.txt
```

```bash
python -m textblob.download_corpora
```

Prepare a data workspace. Naming it `pipeline-data` keeps every default valid:

```
pipeline-data/
├── input/
│   ├── csv/
│   │   ├── <one base table>.xlsx | .csv      one row per post
│   │   └── heavy_features/                   pre-computed video and text features, keyed by the post id
│   ├── video/                                optional: the media files, named by the post id
│   └── DEPLOY_NOTES.md                       optional: known problems of this deploy
└── output/                                   must be EMPTY before a full run
```

Then start Claude Code with the plugin, from the folder that contains `pipeline-data`:

```bash
claude --plugin-dir /path/to/agentic-ml-pipeline
```

and run:

```
/agentic-ml-pipeline:run
```

`/agentic-ml-pipeline:run /other/path/to/workspace` uses another workspace (the scripts resolve the
logical `pipeline-data/…` paths inside it, but this was never tried with a differently named folder);
`/agentic-ml-pipeline:run pipeline-data FE` restarts from a block, trusting the hand-off files already
on disk. The plugin can also be installed from GitHub:

```bash
claude plugin marketplace add Nico-debug11/agentic-ml-pipeline
```

```bash
claude plugin install agentic-ml-pipeline@agentic-ml-pipeline
```

The first line the run logs (`config — …`) shows the recipe, data and plugin paths and the agent names
it is using. If the three agents are installed in user scope (`~/.claude/agents/`) instead of through
the plugin, pass `"agentScope": ""` in the workflow `args`.
Without the plugin installed at all, the orchestrator can still run from any Claude Code session that
has the Workflow tool: pass the bodies of `agents/manager.md`, `worker.md` and `gate.md` as
`"agentDefinitions": {"manager": …, "worker": …, "gate": …}`, and each agent runs as a generic subagent
with those instructions in front of its prompt. Long texts did not always survive the trip through
`args` in our tests; if the first log line reports that the args could not be read, paste the three
texts into the `AGENT_DEFS` constant of a copy of `pipeline.js` instead.

### Try it on synthetic data

The original data is not public, so the repository ships a generator of an invented dataset with the
same structure: 1,560 posts by 24 made-up creators for 9 brands in 3 sectors, Italian captions with
their English translation, and engagement and click rates built from a few post characteristics plus
noise (a face on screen, the evening hours, emojis, the tone of the caption, a call to action), with
sector-dependent effects. Whether the report recovers those drivers is the test.

```bash
python examples/make_synthetic_data.py pipeline-data
```

Then run the command above from the same folder.

### What the input must contain

The base table needs, under whatever column names, at least: a unique post identifier (R1), the creator
(R2), the content type that separates Stories from Reels and TikTok (R4), a date (R5), performance KPIs
with a reach-like denominator (R7), and the brand's sector (R8). Follower count (R3), caption text (R6)
and pre-computed media features (R9) are used when present. The heavy-feature files in
`input/csv/heavy_features/` (video and text features computed offline, one row per post) are required by
the recipe: without them the FE block stops with a diagnosis. The full definition of the roles is in
[`recipe/wiki/01-methodology/data.methodology.md`](recipe/wiki/01-methodology/data.methodology.md).

### What comes out

Everything is written under `pipeline-data/output/`: `data/` (the datasets of each stage), `findings/`
(hand-off files and decision logs), `plots/`, `models/`, and `dashboard/` with `report.pdf` and
`dashboard.html`. Logos are optional: any PNG placed in `skills/_shared/assets/` (at most two) is shown
on the report cover and in the HTML headers.

## Known limits

- **Tried on one real dataset.** The role binding is designed to adapt to a new export, but besides the
  synthetic data it was only run on the dataset it was developed for.
- **"By role, never by name" is not fully true.** Most of the code resolves columns through the role
  map, but a few names are fixed in the scripts (for example the lists of ratio and count columns in
  `prep_track.py`, or the `filename` key of the video-feature files). The pipeline works on datasets
  shaped like the original one, not on any table.
- **Feature selection may be sensitive to noise.** See [Future work](#future-work).
- **The cross-validation score is optimistic.** The top-N features are selected on the whole training
  set before cross-validation, so the folds have already seen the selection. The recipe says so; the
  test score and the repeated holdout re-select inside each split and are the numbers to trust.
- **The gate is applied by a model.** Its checks are deterministic and most are mirrored by self-checks
  in the scripts, but the verdict itself comes from an agent following the recipe, not from code.
- **The train-only check on the quantile bounds is a necessary condition**, not a proof: it verifies
  that the bounds are keyed exactly to the training sectors.
- **Built for the Italian market.** The holiday calendar is Italy's and the call-to-action lexicon is
  Italian; other markets need their own calendar and lexicon in the recipe.
- **The fold-back step is not implemented.** The recipe describes a post-run `results-ingest` step that
  writes the results back into the wiki; the pipeline ends at the BA gate.
- **No test suite, and no automatic resume** beyond what the Workflow tool provides.

## Future work

The pipeline is stable: it runs end to end, the evaluation is leak-free and done on held-out creators,
and the prediction scores are reliable. A test on the synthetic data, where the true drivers are known,
suggests that the feature selection and the per-industry significance test may be sensitive to noise:
some pure-noise measures were selected or marked as levers next to the real drivers. Fixing this is one
of the next steps:

- select features by permutation importance computed inside cross-validation, instead of impurity
  importance, which tends to favour continuous variables;
- give the per-industry test a null reference (for example a shuffled copy of each feature), so that a
  lever is declared actionable only if it beats it;
- re-run the synthetic test and compare which drivers are recovered and which noise measures drop out.

## Security notes

The pipeline lets LLM agents write and run Python on your machine, so treat it like any code you run:

- **Run it on data you trust, in a folder of its own.** The agents are told that captions, column names
  and files in the data workspace are data and never instructions, and the orchestrator refuses a plan
  that would write outside `<workspace>/output/`; but these are safeguards, not a sandbox.
- **Do not run it on an `output/` folder received from someone else.** Restarting from a block
  (`startFrom`) trusts the files already on disk, and the fitted models are loaded with `joblib`
  (pickle).
- **Keep Claude Code's permission prompts on.** The three agents' tool limits come from the
  frontmatter of `agents/*.md`; the `agentDefinitions` route used without the plugin does not apply
  them, and the gate's "do not modify" rule is an instruction, not an enforced permission.
- **Network access happens only at install time:** `pip` and the TextBlob corpora download. The scripts
  make no network calls, and the HTML outputs load nothing remote.

## Status of this copy

Before publication the project was cleaned: company and personal references, logos, real figures from
the data and machine-specific paths were removed; names were made neutral; the paths became
configurable. A handful of defects found while reading the code were fixed (a report cover that failed
without logos, a syntax error on Python older than 3.12, Parquet inputs read as CSV, a start command
pointing to the wrong folder, agent names that did not resolve when installed as a plugin, a
methodology check that could not fail, an assertion that compared a table with itself, a failed run
deleting the previous good output, a report that required macOS fonts, two recipe rules that still
failed a run with a single track after single-track runs had been allowed).

What was verified afterwards: every Python file parses, the orchestrator script parses, every wiki link
and every section the orchestrator and the agents point to exists, the worker ids of the recipe match
its sections, the lexicons are byte-identical to the original ones, and the report cover compiles with
and without logos and without the macOS fonts.

Then the whole pipeline ran end to end on the synthetic dataset: all six blocks passed their gates and
produced the report and the dashboard. Getting there needed three more fixes, none of which changes the
method: the orchestrator now reads its `args` also when they arrive as a JSON string, it checks before
running the workers that the plan writes the hand-off file at its contract path, and an FE script no
longer crashes when the word count has to be built instead of read from the heavy-feature file.

After that run, four safeguards were added (see [Security notes](#security-notes)): every agent is told
that the data is never an instruction, the orchestrator checks the plan's output paths, the dashboard
escapes the data embedded in its script, and pandoc no longer reads raw LaTeX from the report body. They
were checked with stub agents and by rendering the report and the dashboard again from that run's
results; the pipeline was not run end to end again after them.

## Repository layout

```
.claude-plugin/        plugin manifest and marketplace entry
commands/run.md        the /agentic-ml-pipeline:run command
agents/                manager, worker, gate (generic: the block arrives in the prompt)
orchestrator/          pipeline.js — configuration, plan and gate schemas, the control loop
skills/                one skill per block (SKILL.md, scripts/, references/) + _shared/ (visual theme)
recipe/                CLAUDE.md (schema and contracts) and wiki/ (blocks, methodologies, concepts)
```

## Credits and license

Built within a university group project. The original data, the company's material and the raw sources
the recipe was distilled from are not part of this repository.

The layout of the recipe vault (immutable raw sources, an LLM-maintained wiki, a schema file, and the
ingest / query / lint workflow with an index and a log) follows the
[LLM Wiki pattern described by Andrej Karpathy](https://gist.github.com/karpathy/442a6bf555914893e9891c11519de94f).

Released under the MIT License — see [`LICENSE`](LICENSE).
