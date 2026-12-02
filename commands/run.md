---
description: Run the agentic pipeline end to end (DATA->EDA->FE->PREP->MODEL->BA) through the deterministic orchestrator.
argument-hint: "[path to the data workspace] [block to start from]"
---

Run the **agentic pipeline**.

Arguments given by the user: `$ARGUMENTS`

1. Work out the **data workspace**: the first argument if there is one, otherwise `pipeline-data` in the
   current working directory. (A single argument that is just a block name is the block to start from,
   not a path: use the default workspace.) Turn it into an absolute path. If that folder has no `input/csv/`, stop
   and tell the user what is missing: do not create or guess input files.
2. If a second argument names a block (`DATA`, `EDA`, `FE`, `PREP`, `MODEL`, `BA`), the run starts from
   that block and trusts the hand-off files the earlier blocks already wrote under `output/findings/`.
3. Call the **Workflow** tool with exactly this `scriptPath`:

   ```
   ${CLAUDE_PLUGIN_ROOT}/orchestrator/pipeline.js
   ```

   and these `args`, passed as a JSON object (not as a string):

   ```json
   {
     "pluginRoot": "${CLAUDE_PLUGIN_ROOT}",
     "vault": "${CLAUDE_PLUGIN_ROOT}/recipe",
     "data": "<absolute path of the data workspace>",
     "startFrom": "FE"
   }
   ```

   Replace the `data` value with the real path. Include `startFrom` only when the user named a block
   (the `"FE"` above is an example): for a full run leave that key out.

That script **is** the deterministic orchestrator. For each block it spawns the **manager** (which
infers or inherits the column-to-role binding and returns the plan of the contract in `recipe/CLAUDE.md`
§9), then the **workers** following `depends_on` (in parallel where they have no dependencies, with a
barrier at fan-ins), then applies the **gate** following `gate_ref`. On any anomaly it stops in
**fail-and-diagnose**: stop plus a diagnosis in the `decision_log`, never a blind retry.

Do **not** rewrite the logic and do **not** run the pipeline steps by hand: launch the workflow, then
report the outcome — the blocks completed and, if the pipeline stopped, the block where it stopped and
why (from the gate's verdict or the manager's `reason`). The first log line of the run (`config — …`)
shows the paths and the agent names actually used: check that they are the ones you passed.

Prerequisites: the Python packages in `requirements.txt`; for the PDF report, `pandoc` and `xelatex`
(without them the report falls back to a plainer PDF). The session must be able to read the plugin
folder and read/write the data workspace: start Claude Code with `--add-dir <data workspace>` if the
workspace is outside the current project.

About the data: the behaviour depends only on what is in `<data workspace>/input/`. The full path
DATA→EDA→FE→PREP→MODEL→BA needs **one** base tabular file in `input/csv/`, the heavy-feature files in
`input/csv/heavy_features/` (without them FE stops with a diagnosis), and an empty `output/` before the launch. Notes about known
problems of the current deploy, if any, go in `input/DEPLOY_NOTES.md`.
