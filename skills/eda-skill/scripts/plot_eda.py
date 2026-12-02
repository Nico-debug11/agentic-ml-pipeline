#!/usr/bin/env python3
"""plot_eda.py — type-aware per-track EDA plotter for the `eda-plot` worker.

Renders a plan of charts; representation follows the variable TYPE (kind:"auto"
chooses from dtypes). Output is PNG (embeds cleanly in the final report). Charts
are produced PER TRACK so STO and TT-R stay comparable, and a plot_manifest.json
is written for the EDA_context emitter (§ 5 plot index).

Reads the split parquet directly: pass --data-dir (the folder with
stories.parquet + reels_tiktok.parquet); each is tagged __track__ = STO / TT-R
and concatenated. (Alternatively pass --dataset + --track-col for a single frame.)

eda_plan.json: a list of entries, e.g.
  [{"id":"reach_dist","columns":["reach"],"kind":"auto","track":"both"},
   {"id":"reach_by_type","columns":["type_of_content","reach"],"kind":"auto"},
   {"id":"kpi_corr","columns":["reach","likes","comments"],"kind":"corr"}]

Usage:
  python plot_eda.py --data-dir <.../output/data> --plan eda_plan.json \
      --out-dir <.../output/plots>
  python plot_eda.py --dataset <file> --track-col <col> --plan eda_plan.json --out-dir <dir>
"""
import argparse
import json
import sys
from pathlib import Path

try:
    import pandas as pd
    import numpy as np
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.ticker import FuncFormatter
    import seaborn as sns
except ImportError:
    sys.exit("ERROR: needs pandas numpy matplotlib seaborn.")

# Shared visual identity (skills/_shared/viz_theme.py) — same tokens as the
# BA dashboard, so the EDA charts and the final deliverables are coherent by construction.
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "_shared"))
import viz_theme as T

sns.set_theme(style="whitegrid", rc=T.mpl_rcparams())
plt.rcParams.update(T.mpl_rcparams())
TRACK_COL = "__track__"
COMPACT = FuncFormatter(T.fmt_compact)


def pretty(name):
    """'03_reach_by_type' / 'first_face_position_ratio' -> human label (deterministic)."""
    import re as _re
    s = _re.sub(r"^\d+[_-]", "", str(name))
    s = s.replace("__", " ").replace("_", " ").strip()
    return s[:1].upper() + s[1:] if s else str(name)


def _skewed(s):
    """True when a positive numeric series is so heavy-tailed that a linear axis
    hides the bulk (p99/median > 50) — deterministic given the data."""
    s = pd.to_numeric(s, errors="coerce").dropna()
    s = s[s > 0]
    if len(s) < 30:
        return False
    med = float(s.median())
    return med > 0 and float(s.quantile(0.99)) / med > 50


def load_one(path: Path):
    suf = path.suffix.lower()
    if suf in {".parquet", ".pq"}:
        return pd.read_parquet(path)
    if suf in {".xlsx", ".xlsm", ".xls"}:
        return pd.read_excel(path, sheet_name=0)
    return pd.read_csv(path, low_memory=False)


def load_from_data_dir(data_dir: Path):
    frames, track_col = [], None
    mapping = {"stories.parquet": "STO", "reels_tiktok.parquet": "TT-R"}
    for fn, tk in mapping.items():
        fp = data_dir / fn
        if fp.exists():
            d = load_one(fp); d[TRACK_COL] = tk; frames.append(d)
    if not frames:
        sys.exit(f"ERROR (fail-and-diagnose): no split parquet in {data_dir}")
    return pd.concat(frames, ignore_index=True), TRACK_COL


def is_num(s):
    return pd.api.types.is_numeric_dtype(s)


def choose_kind(df, cols):
    cols = [c for c in cols if c in df.columns]
    if len(cols) == 1:
        return "hist" if is_num(df[cols[0]]) else "count"
    if len(cols) == 2:
        return "scatter" if is_num(df[cols[0]]) and is_num(df[cols[1]]) else "violin"
    return "corr"


def _save(fig, out_dir, cid, track):
    out_dir = Path(out_dir); out_dir.mkdir(parents=True, exist_ok=True)
    suffix = f"__{track}" if track else ""
    path = out_dir / f"{cid}{suffix}.png"
    fig.savefig(path, dpi=130, bbox_inches="tight"); plt.close(fig)
    return str(path)


def render_one(df, entry, out_dir, track):
    cid = entry["id"]
    cols = [c for c in entry["columns"] if c in df.columns]
    if not cols:
        return {"id": cid, "track": track, "status": "skipped",
                "reason": f"columns {entry['columns']} not in data"}
    kind = entry.get("kind", "auto")
    if kind == "auto":
        kind = choose_kind(df, cols)
    fig, ax = plt.subplots(figsize=(7, 4.5))
    color = T.TRACK_COLORS.get(track, T.TOKENS["accent"])
    title = entry.get("title") or pretty(cid)
    sub = f"{track} track" if track else "all tracks"
    log_note = ""
    try:
        if kind == "hist":
            s = df[cols[0]].dropna()
            log_x = _skewed(s)
            if log_x:
                s = s[s > 0]; log_note = " · log scale"
            sns.histplot(s, kde=not log_x, log_scale=log_x, color=color, alpha=0.85, ax=ax)
            ax.set_xlabel(pretty(cols[0])); ax.set_ylabel("Posts")
            if not log_x:
                ax.xaxis.set_major_formatter(COMPACT)
            med = float(pd.to_numeric(s, errors="coerce").median())
            ax.axvline(med, color=T.TOKENS["ink"], lw=1.1, ls="--", alpha=0.7)
            ax.annotate(f"median {T.fmt_compact(med)}", xy=(med, 1), xycoords=("data", "axes fraction"),
                        xytext=(4, -12), textcoords="offset points", fontsize=8.5,
                        color=T.TOKENS["muted"])
        elif kind == "box":
            sns.boxplot(x=df[cols[0]].dropna(), color=color, ax=ax)
            ax.set_xlabel(pretty(cols[0])); ax.xaxis.set_major_formatter(COMPACT)
        elif kind == "count":
            order = df[cols[0]].value_counts().head(20).index
            sns.countplot(y=df[cols[0]], order=order, color=color, ax=ax)
            ax.set_ylabel(pretty(cols[0])); ax.set_xlabel("Posts")
            ax.xaxis.set_major_formatter(COMPACT)
        elif kind == "violin":
            cat, num = (cols[0], cols[1]) if not is_num(df[cols[0]]) else (cols[1], cols[0])
            top = df[cat].value_counts().head(12).index
            sub_df = df[df[cat].isin(top)]
            log_y = _skewed(sub_df[num])
            if log_y:
                sub_df = sub_df[pd.to_numeric(sub_df[num], errors="coerce") > 0]
                log_note = " · log scale"
            sns.violinplot(data=sub_df, x=cat, y=num, color=color, ax=ax, cut=0)
            if log_y:
                ax.set_yscale("log")
            ax.set_xlabel(pretty(cat)); ax.set_ylabel(pretty(num))
            ax.yaxis.set_major_formatter(COMPACT)
            ax.tick_params(axis="x", rotation=30)
        elif kind == "scatter":
            log_x, log_y = _skewed(df[cols[0]]), _skewed(df[cols[1]])
            sns.scatterplot(data=df, x=cols[0], y=cols[1], s=18, alpha=0.45, color=color,
                            edgecolor="none", ax=ax)
            if log_x: ax.set_xscale("log")
            if log_y: ax.set_yscale("log")
            if log_x or log_y: log_note = " · log scale"
            ax.set_xlabel(pretty(cols[0])); ax.set_ylabel(pretty(cols[1]))
            ax.xaxis.set_major_formatter(COMPACT); ax.yaxis.set_major_formatter(COMPACT)
        elif kind == "corr":
            num_cols = [c for c in cols if is_num(df[c])]
            corr = df[num_cols].corr().rename(index=pretty, columns=pretty)
            sns.heatmap(corr, annot=True, fmt=".2f", cmap="vlag", center=0, ax=ax,
                        linewidths=0.6, linecolor=T.TOKENS["surface2"],
                        cbar_kws={"shrink": 0.85})
        else:
            plt.close(fig)
            return {"id": cid, "track": track, "status": "skipped", "reason": f"unknown kind '{kind}'"}
    except Exception as e:
        plt.close(fig)
        return {"id": cid, "track": track, "status": "error", "reason": str(e)}
    ax.set_title(title, loc="left", pad=24)
    ax.text(0, 1.018, sub.upper() + log_note.upper(), transform=ax.transAxes, fontsize=7.6,
            color=T.TOKENS["faint"], va="bottom")
    return {"id": cid, "track": track, "kind": kind, "columns": cols, "title": title,
            "status": "ok", "path": _save(fig, out_dir, cid, track)}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--data-dir", default=None, help="folder with stories.parquet + reels_tiktok.parquet")
    ap.add_argument("--dataset", default=None, help="alternative: a single frame")
    ap.add_argument("--track-col", default=None, help="track column when using --dataset")
    ap.add_argument("--plan", required=True)
    ap.add_argument("--out-dir", required=True)
    args = ap.parse_args()

    if args.data_dir:
        df, track_col = load_from_data_dir(Path(args.data_dir))
    elif args.dataset:
        df, track_col = load_one(Path(args.dataset)), args.track_col
    else:
        sys.exit("ERROR: pass --data-dir or --dataset")

    plan = json.loads(Path(args.plan).read_text())
    if track_col and track_col not in df.columns:
        sys.exit(f"ERROR (fail-and-diagnose): track column '{track_col}' not in data")

    manifest = []
    for entry in plan:
        mode = entry.get("track", "both")
        if track_col and mode == "both":
            for tv in sorted(df[track_col].dropna().unique()):
                manifest.append(render_one(df[df[track_col] == tv], entry, args.out_dir, str(tv)))
        elif track_col and mode in ("STO", "TT-R"):
            manifest.append(render_one(df[df[track_col] == mode], entry, args.out_dir, mode))
        else:
            manifest.append(render_one(df, entry, args.out_dir, ""))

    Path(args.out_dir).mkdir(parents=True, exist_ok=True)
    Path(args.out_dir, "plot_manifest.json").write_text(
        json.dumps(manifest, indent=2, ensure_ascii=False))
    ok = sum(1 for m in manifest if m["status"] == "ok")
    print(f"Rendered {ok}/{len(manifest)} charts -> {args.out_dir} (plot_manifest.json)")
    for m in manifest:
        if m["status"] != "ok":
            print(f"  ! {m['id']} [{m.get('track','')}]: {m['status']} — {m.get('reason')}")


if __name__ == "__main__":
    main()
