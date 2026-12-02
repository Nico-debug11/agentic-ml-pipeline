# Plotting reference — representation by type, plan schema

Supports the `eda-plot` step. `eda.methodology.md` in `wiki/` decides *what* must
be explored (per-track distributions, correlation heatmap, boxplots by content
type / platform, audience-vs-reach scatter); this file is the
deterministic *how* of turning a variable into the right chart. It never restates
the methodology.

## Representation follows the variable type

Choose the chart by what the variable *is*. `plot_eda.py` applies these when
`kind:"auto"`:

| What you have | Default chart | Why |
|---------------|---------------|-----|
| 1 numeric (continuous) | histogram + KDE | distribution, skew, modes |
| 1 numeric, outliers matter | boxplot | spread + outliers |
| 1 categorical / binary | countplot (ordered) | frequencies, honest long tail |
| numeric × categorical | violin / boxplot across categories | compare a metric *between* groups |
| numeric × numeric | scatter | relationship / shape |
| 3+ numeric (model-relevant) | correlation heatmap | redundancy + leakage candidates |

- Always render **per track** (STO vs TT-R) so the two stay comparable — that
  comparison is itself a finding the methodology cares about.
- **KPIs are heavily right-skewed** (reach, likes, clicks): use **median / Spearman**
  for robust statistics.
- **Library:** seaborn/matplotlib PNG (embeds cleanly in the final PDF report).

## eda_plan.json

A list of chart specs. `kind:"auto"` is preferred unless the methodology asks for
a specific chart. Column names are the **standardized** names (post `eda-standard-split`).

```json
[
  {"id": "01_reach_dist",    "columns": ["reach"],                          "kind": "auto",   "track": "both"},
  {"id": "02_reach_by_type", "columns": ["type_of_content", "reach"],       "kind": "violin", "track": "single"},
  {"id": "03_kpi_corr",      "columns": ["reach","likes","comments","followers"], "kind": "corr", "track": "both"}
]
```

- `track: "both"` renders one chart per track (STO, TT-R) — requires the two split
  parquet (`plot_eda.py --data-dir`).
- `track: "single"` renders one chart over all rows (no split).
- `track: "STO"` / `"TT-R"` renders one chart for that track only.

## Where the observations go

There is **no per-chart "insight" object** in the EDA contract. The plots are
durable artifacts; the **prose** observations, candidate FE ideas and anomalies
live in `EDA_context.md` §5 (`## 5. Plots & observations`) — pass them to the
emitter via `--observations <md>`. The tabular/video readings live in §3/§4
(`EDA_tabular_findings.md` / `EDA_video_findings.md`, folded by the emitter). Keep
observed facts distinct from inferences; defer FE ideas to the FE block.
