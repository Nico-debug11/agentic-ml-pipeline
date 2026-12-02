#!/usr/bin/env python3
"""render_report.py — ba-design (deliverable 1): the WRITTEN PDF report.

Reads ONLY BA_insights.md (+ the plots it references). EVIDENCE-BOUND: renders
nothing not already in BA_insights.md — the design layer (shared design system:
typography/colour/layout) touches FORM ONLY,
never the content. Every number/driver/implication still comes from BA_insights.md.

Organisation:
  PART I — Model validation & diagnostics: per unit, a prose narrative that STARTS
    FROM THE DIAGNOSTICS (confusion matrix, per-industry QWK, Train/CV/Test overfit
    gap, leak-free checks — plots embedded) and ends with a validation verdict.
  PART II — Managerial implications: descriptive paragraphs per track/unit/industry,
    carrying caveats. The terse recommended actions live in the HTML, not here.

Conversion: Markdown body + a designed LaTeX preamble + a cover, via
pandoc + xelatex (a typeset written report). If pandoc/xelatex are unavailable it
falls back to a self-contained matplotlib PdfPages render so a PDF is ALWAYS
produced. Design tokens mirror the HTML dashboard (tinted neutrals, a
modular type scale, restrained accent, generous whitespace).
"""
import argparse
import datetime
import os
import re
import shutil
import subprocess
import sys
import textwrap

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import ba_common as C
import decision_narrative as DN

# Reader-facing words for the internal R7 sub-roles (the codes themselves are banned
# from user-facing text by the reader-clean self-check).
KPI_WORDS = {"R7-conversion": "clicks generated", "R7-engagement": "engagement events",
             "R7-awareness": "accounts reached"}

# Optional logos for the cover: the PNG files in skills/_shared/assets/ (see
# viz_theme.logo_paths). None ship with the repository.
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(
    os.path.abspath(__file__)))), "_shared"))

# ── shared-design LaTeX preamble (design lives here; the body stays clean md) ──
# Tinted neutrals (no pure black/grey), one restrained accent, a clear
# type hierarchy, accent section rules, callout boxes for the evidence note /
# verdicts / caveats, and a running header/footer. Packages are all in TeX Live / MacTeX.
PREAMBLE_TEX = r"""
\usepackage{fontspec}
\usepackage{microtype}
\usepackage{xcolor}
\usepackage{graphicx}
\usepackage{booktabs}
\usepackage{array}
\usepackage{caption}
\usepackage[most]{tcolorbox}
\usepackage{titlesec}
\usepackage{fancyhdr}
\usepackage{lastpage}
\usepackage{enumitem}

% ---- tinted-neutral palette (avoid pure black/grey) ----
\definecolor{inkdark}{HTML}{17181C}      % body ink (tinted near-black)
\definecolor{muted}{HTML}{5B616E}        % secondary text
\definecolor{accent}{HTML}{3D6E8F}       % the one accent (same as the HTML dashboard)
\definecolor{accentdk}{HTML}{2C5470}     % heading accent
\definecolor{accentsoft}{HTML}{E6EEF4}   % accent tint fill
\definecolor{rulesoft}{HTML}{E6E8EC}

% ---- type: clean sans body + mono for metrics (macOS fonts when present, else TeX defaults) ----
\IfFontExistsTF{Helvetica Neue}{\setmainfont{Helvetica Neue}}{\IfFontExistsTF{TeX Gyre Heros}{\setmainfont{TeX Gyre Heros}}{}}
\IfFontExistsTF{Menlo}{\setmonofont{Menlo}[Scale=0.92]}{}
\AtBeginDocument{\color{inkdark}}
\setlength{\parskip}{0.55em}
\setlength{\parindent}{0pt}
\linespread{1.06}

% ---- headings with accent hierarchy ----
\titleformat{\section}{\LARGE\bfseries\color{inkdark}}{}{0pt}{}[{\color{accent}\titlerule[1.4pt]}]
\titlespacing*{\section}{0pt}{1.6em}{0.7em}
\titleformat{\subsection}{\large\bfseries\color{inkdark}}{}{0pt}{}
\titlespacing*{\subsection}{0pt}{1.1em}{0.4em}
\titleformat{\subsubsection}{\normalsize\bfseries\color{accentdk}}{}{0pt}{}
\titlespacing*{\subsubsection}{0pt}{0.8em}{0.3em}

% ---- captions ----
\captionsetup{font={small,color=muted},labelfont={bf,color=inkdark},skip=4pt}

% ---- running header / footer with an accent rule ----
\pagestyle{fancy}\fancyhf{}
\fancyhead[L]{\footnotesize\scshape\color{muted}Business Analysis}
\fancyhead[R]{\footnotesize\color{muted}Evidence-bound report}
\fancyfoot[C]{\footnotesize\color{muted}\thepage~/~\pageref{LastPage}}
\renewcommand{\headrulewidth}{0.6pt}
\renewcommand{\headrule}{{\color{accent}\hrule width\headwidth height\headrulewidth}}
\renewcommand{\footrulewidth}{0.4pt}
\renewcommand{\footrule}{{\color{rulesoft}\hrule width\headwidth height\footrulewidth}}

% ---- callout box: all markdown blockquotes become an accent-barred panel ----
\newtcolorbox{accentquote}{enhanced,breakable,boxrule=0pt,frame hidden,
  colback=accentsoft,borderline west={3pt}{0pt}{accent},
  arc=1pt,left=10pt,right=10pt,top=7pt,bottom=7pt,
  fontupper=\small\color{inkdark}}
\renewenvironment{quote}{\begin{accentquote}}{\end{accentquote}}

% ---- tables a touch airier ----
\renewcommand{\arraystretch}{1.18}
\setlength{\heavyrulewidth}{1pt}
\setlength{\lightrulewidth}{0.5pt}
"""


def _rqwk(metrics):
    """Split-robust Test QWK as 'mean ± sd' (fallback to single-split value)."""
    rm = metrics.get("test_qwk_robust_mean")
    if rm is None:
        return str(metrics.get("test_qwk"))
    return f"{rm:.3f} ± {metrics.get('test_qwk_robust_sd', 0.0):.3f}"


def md_img(abs_path, caption, width="0.78\\textwidth"):
    """Embed an image, or SILENTLY OMIT it when the file is absent (business.methodology:
    a missing plot is never announced with a placeholder — either it is shown or nothing
    is said about it)."""
    if abs_path and os.path.isfile(abs_path):
        cap = caption.replace("_", r"\_")
        return f"\n![{cap}]({abs_path}){{width={width}}}\n"
    return ""


def render_qwk_chart(m, data_root):
    """Generate the Train/CV/Test QWK bar chart for a unit FROM THE NUMBERS already in
    BA_insights (form-only derived rendering — no new fact), themed like every other
    artifact. Returns the file path, or None if the metrics are unusable."""
    mt = m.get("metrics") or {}
    # robust means (A) for the form-only bar chart; fall back to single-split values
    vals = [mt.get("train_qwk_robust_mean", mt.get("train_qwk")),
            mt.get("cv_qwk_robust_mean", mt.get("cv_qwk")),
            mt.get("test_qwk_robust_mean", mt.get("test_qwk"))]
    if any(v is None for v in vals):
        return None
    try:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
        sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(
            os.path.abspath(__file__)))), "_shared"))
        import viz_theme as T
        plt.rcParams.update(T.mpl_rcparams())
        fig, ax = plt.subplots(figsize=(5.4, 3.2))
        labels = ["Train", "Cross-val", "Test"]
        colors = [T.TOKENS["faint"], T.TOKENS["muted"], T.TOKENS["accent"]]
        bars = ax.bar(labels, vals, color=colors, width=0.62)
        for b, v in zip(bars, vals):
            ax.annotate(f"{v:.3f}", (b.get_x() + b.get_width() / 2, v), ha="center",
                        va="bottom", fontsize=9, color=T.TOKENS["ink"])
        ax.set_ylim(0, max(vals) * 1.22)
        ax.set_ylabel("QWK")
        ax.set_title(f"{m['id']} — generalization (QWK)", loc="left", pad=14)
        out_dir = os.path.join(data_root, "output", "dashboard", "_derived")
        os.makedirs(out_dir, exist_ok=True)
        path = os.path.join(out_dir, f"qwk_{m['id']}.png")
        fig.savefig(path, dpi=150, bbox_inches="tight")
        plt.close(fig)
        return path
    except Exception:
        return None


def _esc_tex(s):
    return (str(s).replace("\\", r"\textbackslash{}").replace("&", r"\&")
            .replace("%", r"\%").replace("_", r"\_").replace("#", r"\#"))


def build_cover_tex(ba):
    meta = ba.meta
    n_units = len(ba.model_validation)
    n_ins = meta.get("n_insights", len(ba.insights))
    n_act = meta.get("n_actionable", 0)
    n_cav = meta.get("n_caveat", 0)
    min_qwk = meta.get("min_test_qwk", "")
    today = datetime.date.today().isoformat()

    import viz_theme as T
    logos = [r"\raisebox{-0.5\height}{\includegraphics[height=2.3cm]{" + p + "}}" for p in T.logo_paths()]
    # Without logos there is no line to end: "\\[1.5cm]" alone stops LaTeX ("There's no line here to end").
    logo_row = (r"\hspace{1.6cm}".join(logos) + r"\\[1.5cm]" "\n") if logos else ""

    return (
        r"\begin{titlepage}\thispagestyle{empty}\centering" "\n"
        r"\vspace*{1.4cm}" "\n"
        + logo_row +
        r"{\color{accent}\rule{\linewidth}{2.2pt}}\\[0.7cm]" "\n"
        r"{\fontsize{30}{34}\selectfont\bfseries\color{inkdark} Business Analysis Report}\\[0.5cm]" "\n"
        r"{\Large\color{muted} Evidence-bound model diagnostics \& managerial implications}\\[0.35cm]" "\n"
        r"{\large\color{muted} Social content performance — Stories, Reels, TikTok}\\[0.5cm]" "\n"
        r"{\color{accent}\rule{\linewidth}{2.2pt}}\\[1.4cm]" "\n"
        r"{\large\color{inkdark}"
        + f"{n_units} validated model units \\quad$\\cdot$\\quad {n_ins} insights "
          f"({n_act} actionable, {n_cav} caveat)" +
        r"}\\[0.4cm]" "\n"
        r"{\color{muted} Actionable only if significant, sign-stable, from a fully validated model, Test-QWK $\geq$ "
        + str(min_qwk) + r"}\\[0.3cm]" "\n"
        r"{\color{muted} Generated " + today + r"}" "\n"
        r"\vfill" "\n"
        r"{\footnotesize\color{muted} EVIDENCE-BOUND / NO-INVENTION — every number, driver and implication "
        r"traces to the model evidence base or a diagnostic plot; the full machine-readable trail is "
        r"preserved in the analysis findings folder. Ordinal classes are industry-relative.}" "\n"
        r"\end{titlepage}" "\n"
        r"{\hypersetup{linkcolor=accentdk}\tableofcontents}" "\n"
        r"\newpage" "\n"
    )


def _track_rows(findings_dir):
    """Per-track row counts from the preparation phase's log (None when unavailable)."""
    rows = {}
    for r in (DN.load_logs(findings_dir).get("PREP") or []):
        if DN.kind_of(r) == "FINAL_SUMMARY":
            rows[r.get("track", "?")] = r.get("prep_rows")
    return rows


def build_context_md(ba, findings_dir):
    """'# Background & context' — frames the analysis for a first-time reader.
    Track-aware: a single-track deploy (e.g. TikTok+Reels only) gets honest prose."""
    rows = _track_rows(findings_dir)
    present = [t for t in ("STO", "TT-R") if rows.get(t)] or \
              sorted({m["track"] for m in ba.model_validation})
    counts = []
    if rows.get("STO"):
        counts.append(f"**{rows['STO']:,} Instagram Stories**")
    if rows.get("TT-R"):
        counts.append(f"**{rows['TT-R']:,} Reels/TikTok posts**")
    kpis = sorted({f"**{m['rate_short']}** ({m['target']['formula'].replace('_', ' ')}) on "
                   f"{_TRACK_WORD.get(m['track'], m['track'])}"
                   for m in ba.model_validation})
    inds = sorted({d["industry"] for m in ba.model_validation for d in (m.get("per_industry") or [])})
    L = ["# Background & context\n"]
    L.append(
        "This report studies **what makes branded influencer content perform** on social media. The "
        "evidence base is a campaign dataset of influencer posts published for brand collaborations"
        + (" — " + " and ".join(counts) if counts else "")
        + (f" across **{len(inds)} industries**" if inds else "") +
        " — enriched with media features extracted from the videos themselves (faces on screen, audio "
        "and visual properties, speech transcriptions, caption text).\n")
    if len(present) > 1:
        L.append(
            "The analysis runs on **two separate tracks**, because the two formats behave differently "
            "and report different KPIs: **Stories** (ephemeral, click-oriented — the platform reports "
            "link clicks but no public likes) and **Reels/TikTok** (feed video, engagement-oriented — "
            "likes and comments, no link clicks). Comparing them on one scale would be misleading, so "
            "each track gets its own models and its own reading.\n")
    elif present == ["TT-R"]:
        L.append(
            "This delivery contains **feed-video content only — Reels and TikTok** (no Stories), so the "
            "analysis runs on that single track, with the engagement KPIs the formats report (likes, "
            "comments). Reels and TikTok are still read as separate segments, each with its own model.\n")
    elif present == ["STO"]:
        L.append(
            "This delivery contains **Stories only** (no feed video), so the analysis runs on that "
            "single track, with the click-oriented KPIs the format reports.\n")
    L.append(
        "Performance is measured as a **rate** — " + "; ".join(kpis) + " — and, because typical "
        "performance differs wildly by sector, every rate is read **relative to the post's industry**: "
        "the models predict ordered performance classes (low → high) *within* each industry, never "
        "across industries.\n")
    L.append(
        "The goal is decision support for campaign planning: **which content choices — timing, format, "
        "faces, speech, captions, posting frequency — move a post up the performance classes**, with "
        "every claim backed by measurable evidence and an explicit confidence level.\n")
    return "\n".join(L)


def build_model_intro_md(ba):
    """'# The modelling approach' — idea, why this model, what it buys the reader."""
    ks = sorted({m["target"]["n_classes"] for m in ba.model_validation})
    k_txt = "/".join(str(k) for k in ks) if ks else "K"
    units = "; ".join(
        f"**{m['id']}** ({'Stories' if m['track'] == 'STO' else 'Reels/TikTok'}"
        + (f" / {m['platform_segment']}" if m["platform_segment"] not in ("none", None) else "")
        + f", {m['rate_short']})" for m in ba.model_validation)
    L = ["# The modelling approach\n"]
    L.append(
        f"**The idea.** Rather than predicting an exact rate (noisy, heavy-tailed, and incomparable "
        f"across sectors), each post's rate is binned into **{k_txt} ordered performance classes within "
        f"its industry** — from underperforming to outperforming — and the model learns to place a post "
        f"on that ladder from its content features alone.\n")
    L.append(
        "**The model.** Each unit is an **ordinal random forest** (Frank–Hall scheme): the ordered "
        "ladder is decomposed into a chain of simpler *\"is the post above this step?\"* questions, each "
        "answered by a random-forest classifier, and the answers are recombined into the predicted "
        "class. One model unit is trained per track segment and KPI: " + units + ".\n")
    L.append(
        "**Why this model.** It respects the *ordering* of the classes (a two-step error costs more "
        "than a one-step error); it captures non-linear effects and interactions without assuming any "
        "distribution; it handles the mixed numeric/categorical features natively; and it remains "
        "interpretable — driver effects are extracted as **SHAP values with bootstrap confidence "
        "intervals**, so every claimed effect carries its direction, strength and uncertainty.\n")
    L.append(
        "**Built leak-free.** Creators never straddle the train/test split (the model is always scored "
        "on creators it has never seen); every data transformation is fitted on training data only, "
        "inside cross-validation; and the target's sibling KPIs are excluded from the predictors. "
        "Quality is reported as **QWK** (quadratic-weighted kappa: 0 ≈ random, 1 = perfect, "
        "off-by-one errors penalised mildly, large errors heavily) on the held-out test set.\n")
    L.append(
        "**What this buys the reader.** Not a black-box score, but a vetted list of content drivers — "
        "each significant, stable in direction, and from a model that passed all validity checks — "
        "turned into the managerial implications of Part II.\n")
    return "\n".join(L)


_TRACK_WORD = {"STO": "Stories", "TT-R": "Reels/TikTok"}
_SEG_WORD = {"reel": "Reels", "tiktok": "TikTok", "story": "Stories"}   # unknown levels fall back to .title()


def _insight_groups(ba, unit_map):
    """The report's track/segment sections, DERIVED from the insights themselves —
    (track, segment, title, label, predicate) per group, canonical order. Titles carry
    the actual KPI formula of the group's unit (no hard-coded KPI names)."""
    keys = sorted({(i["track"], i.get("platform_segment") or "none") for i in ba.insights})
    groups = []
    for track, seg in keys:
        i0 = next(i for i in ba.insights
                  if i["track"] == track and (i.get("platform_segment") or "none") == seg)
        mu = unit_map.get(i0["unit"]) or {}
        rate = mu.get("rate_short", "rate")
        formula = re.sub(r"\s*/\s*", " ÷ ", (mu.get("target") or {}).get("formula") or "")
        segword = _SEG_WORD.get(seg, seg.title()) if seg != "none" else ""
        label = segword or _TRACK_WORD.get(track, track)
        title = (f"{track} / {segword} ({rate} = {formula})" if segword
                 else f"{track} — {_TRACK_WORD.get(track, track)} ({rate} = {formula})")
        pred = (lambda i, _t=track, _s=seg:
                i["track"] == _t and (i.get("platform_segment") or "none") == _s)
        groups.append((track, seg, title, label, pred))
    return groups


def build_body_md(ba, data_root, findings_dir):
    meta = ba.meta
    L = []
    L.append("> **Evidence-bound / no-invention.** Every number, driver and implication in this report "
             "traces to the model evidence base (performance metrics, driver analyses, validity checks) "
             "or to a diagnostic plot; the full machine-readable trail — phase hand-offs and decision "
             "logs — is preserved in the analysis `findings/` folder. Insufficient evidence is reported "
             "as a caveat, never a fabricated fact. Ordinal classes are **industry-relative**.\n")

    L.append(build_context_md(ba, findings_dir))
    L.append(DN.build_section(findings_dir))
    L.append(build_model_intro_md(ba))

    L.append("# Executive summary\n")
    L.append(f"{len(ba.model_validation)} model unit(s) were validated and interpreted against the "
             f"diagnostic acceptance criteria (acceptable Test-QWK ≥ {meta.get('min_test_qwk')}). Of "
             f"{meta.get('n_insights')} evidence-gated readings surfaced (significant & sign-stable "
             f"drivers plus variable-importance readings, global and per industry), "
             f"{meta.get('n_actionable')} met the full actionability criteria and {meta.get('n_caveat')} "
             f"are carried as caveats. The report first validates each model's diagnostics — including "
             f"which features enter each model and how much they matter — then derives the managerial "
             f"implications strictly from the validated signal.\n")
    L.append("Test QWK is the split-robust mean ± standard deviation over repeated held-out evaluations — "
             "the honest, reproducible measure of how the model generalizes to creators it has never seen "
             "(a single split is a lottery on small segments).\n")
    L.append("| Unit | Track / segment | Target rate | Test QWK (robust) | Overfit | Usable |")
    L.append("|:--|:--|:--|--:|:--|:--|")
    for m in ba.model_validation:
        seg = f" / {m['platform_segment']}" if m["platform_segment"] not in ("none", None) else ""
        L.append(f"| {m['id']} | {m['track']}{seg} | {m['rate_short']} ({m['target']['formula']}) | "
                 f"{_rqwk(m['metrics'])} | {m['overfit']['severity']} (gap {m['overfit']['gap']}) | "
                 f"{'yes' if m['usable_for_actionable'] else 'no'} |")
    L.append("")

    L.append("# Part I — Model validation & diagnostics\n")
    L.append("Each model unit is a Frank–Hall ordinal random forest predicting a within-industry ordinal "
             "class of the target rate. Below, each unit's diagnostics are described and validated before any "
             "business reading is attempted.\n")
    L.append("## How to read the diagnostics\n")
    L.append("Four instruments recur for every model; this is what each of them means.\n")
    L.append("**QWK (quadratic-weighted kappa)** is the quality score for ordered classes: 0 means the "
             "model does no better than chance, 1 means perfect placement, and mistakes are penalised by "
             "how far off they land — predicting one class away costs little, predicting the opposite end "
             "of the ladder costs a lot. We report it three times: on the **training** data (what the "
             "model can memorise), in **cross-validation** (how it generalises inside the training side) "
             "and on the **held-out test** creators (the honest score — content from creators the model "
             "has never seen). The **gap between train and cross-validation** is the overfit thermometer: "
             "a small gap means the model learned patterns, a large one means it partly memorised "
             "examples, so its outputs should be read as directional class signals rather than precise "
             "predictions.\n")
    L.append("The **generalization chart** shows those three scores side by side — the third bar is the "
             "one that matters for trust. The **confusion matrix** maps where test posts actually landed: "
             "rows are the true classes, columns the predicted ones, so a healthy ordinal model "
             "concentrates on the diagonal with small spill-over to adjacent cells. The **per-industry "
             "chart** repeats the test score sector by sector; industries with very few held-out posts are "
             "flagged *sparse* and their bar is read with caution. Finally, the **driver charts (SHAP with "
             "95% confidence intervals)** in Part II show, for each content feature, how strongly and in "
             "which direction it pushes a post along the performance ladder: the dot is the average "
             "effect, the whisker its uncertainty — a whisker that does not cross zero is a stable, "
             "trustworthy direction.\n")
    for m in ba.model_validation:
        seg = f" / {m['platform_segment']}" if m["platform_segment"] not in ("none", None) else ""
        L.append(f"## {m['id']} — {m['track']}{seg}\n")
        mt = m["metrics"]
        num_w = KPI_WORDS.get(m['target'].get('numerator_role'), "the KPI")
        den_w = KPI_WORDS.get(m['target'].get('denominator_role'), "the audience baseline")
        L.append(f"**Target.** {m['rate_name']} = `{m['target']['formula']}` "
                 f"({num_w} ÷ {den_w}), binned into K={m['target']['n_classes']} "
                 f"within-industry ordinal classes.\n")
        nsp = mt.get("robust_n_splits", 1)
        L.append(f"**Generalization.** The honest measure is the **held-out Test QWK = {_rqwk(mt)}** — the "
                 f"mean ± standard deviation over {nsp} repeated leak-free evaluations on creators the model "
                 f"never saw (a single split, on a segment this size, swings by that standard deviation purely "
                 f"on which creators land in the held-out set). The robust Train−CV gap is {m['overfit']['gap']} "
                 f"(**{m['overfit']['severity']}**). "
                 + (("The large gap indicates the model memorises training patterns: its predictions must be "
                     "read as ordinal class signals, not precise probabilities. ")
                    if m['overfit']['severity'] == 'SEVERE' else
                    "The gap is within tolerance for an ordinal model of this size. ")
                 + (f"For reference, the shipped model's own single split scored {mt['test_qwk']}. "
                    if mt.get('test_qwk') is not None else ""))
        qwk_png = C.to_abs(m["plots"].get("qwk_gap"), data_root)
        if not (qwk_png and os.path.isfile(qwk_png)):
            qwk_png = render_qwk_chart(m, data_root)     # derived form-only chart from the §2 numbers
        L.append(md_img(qwk_png, f"{m['id']} — Train/CV/Test QWK", "0.6\\textwidth"))
        L.append("**Confusion matrix.** The ordinal confusion matrix on the held-out test set shows where the "
                 "model concentrates its predictions across the ordinal classes; off-by-one confusions are "
                 "expected for an ordinal target and are penalised quadratically by QWK.")
        L.append(md_img(C.to_abs(m["plots"].get("confusion"), data_root),
                        f"{m['id']} — test confusion matrix", "0.52\\textwidth"))
        if m["per_industry"]:
            parts = []
            for d in m["per_industry"]:
                tag = " (sparse)" if d["sparse"] else ""
                parts.append(f"{d['industry']}: QWK={d['test_qwk']} on n={d['n_test']}{tag}")
            L.append("**Per-industry generalization.** " + "; ".join(parts) + ". "
                     "Industries flagged *sparse* (small held-out n) have unreliable per-industry QWK and are "
                     "read with caution; the SHAP evidence remains model-level.")
            L.append(md_img(C.to_abs(m["plots"].get("per_industry"), data_root),
                            f"{m['id']} — per-industry QWK", "0.7\\textwidth"))
        sel = m.get("selected_features") or []
        vi_rows = (m.get("variable_importance") or {}).get("global") or []
        if sel:
            L.append(f"**What enters the model.** The model uses **{len(sel)} features**: "
                     + ", ".join(f"`{f}`" for f in sel) + ". The table ranks them by global "
                     "importance — how much the held-out score drops when each feature is shuffled "
                     "(permutation importance, mean ± sd; *significant* when the drop minus twice its "
                     "spread stays above zero) — next to the impurity ranking used during feature "
                     "selection.\n")
            if vi_rows:
                L.append("| Feature | Score drop when shuffled | Significant | Impurity importance |")
                L.append("|:--|--:|:--|--:|")
                for r in vi_rows:
                    L.append(f"| `{r['feature']}` | {r['perm_qwk_drop_mean']:+.3f} ± "
                             f"{r['perm_qwk_drop_std']:.3f} | {'yes' if r['perm_significant'] else 'no'} | "
                             f"{r['impurity_fhmax']:.3f} |")
                L.append("")
            vi_png = C.to_abs(m["plots"].get("vi_global"), data_root)
            if vi_png and os.path.isfile(vi_png):
                L.append(md_img(vi_png, f"{m['id']} — global variable importance "
                                        f"(permutation + impurity)", "0.9\\textwidth"))
        mch = m.get("methodology_checks") or {}
        if mch:
            L.append(f"**Leak-free validation.** Creator overlap between train and test: "
                     f"{mch.get('creator_overlap','?')}; all transformations and class bounds fitted on "
                     f"training data only: {mch.get('encoder_bounds_train_only','?')}; the target's "
                     f"sibling KPIs excluded from the predictors: {mch.get('sibling_exclusion','?')}. "
                     f"All validity checks passed: **{'yes' if m['methodology_ok'] else 'no'}**.")
        verdict = ("usable for actionable managerial reading"
                   if m["usable_for_actionable"] else
                   "NOT usable for actionable claims (kept as caveats only)")
        L.append(f"\n> **Validation verdict.** This unit is **{verdict}**." +
                 ((" Caveats: " + " ".join(m["caveats"])) if m["caveats"] else "") + "\n")

    L.append("# Part II — Managerial implications\n")
    L.append("The readings below combine, for each industry, what the model measured, what it means for "
             "content decisions, and how much weight to put on it. Everything is derived strictly from the "
             "validated, significant and sign-stable drivers of Part I — the numbers in parentheses are the "
             "driver's average effect on the within-industry performance class and its 95% confidence "
             "interval. The terse one-line *recommended actions* live in the companion HTML dashboard for "
             "quick scanning; here they are woven into the narrative.\n")

    unit_map = {m["id"]: m for m in ba.model_validation}

    def _sparse_inds(unit_id):
        m = unit_map.get(unit_id) or {}
        return {d["industry"] for d in (m.get("per_industry") or []) if d.get("sparse")}

    def _eff(i):
        s = i["shap"]
        lo, hi = s.get("ci_low"), s.get("ci_high")
        lbl = {"delta": "response Δφ", "corr": "response corr"}.get(s.get("stat") or "", "effect")
        return f"{lbl} {s['mean']:+.3f}, 95% CI {lo:.3f} to {hi:.3f}"

    _OPENERS = ["The strongest signal is", "Close behind,", "More moderately,",
                "Further down the list,"]

    def _useful_action(i):
        """The canned recommended_action, only when it ADDS something the sentence has
        not already said (drop 'increase/optimize <driver> in <track> for <industry>'
        style redundancy — deterministic rule: redundant if it names the driver)."""
        action = (i.get("recommended_action") or "").strip().rstrip(".")
        if not action or i["driver"].lower() in action.lower():
            return ""
        action = re.sub(r"\s+(?:in|for)\s+(?:Stories|Reels|TikTok)\b.*$", "", action, flags=re.I)
        link = {"lever": "in practice", "guardrail": "treat it as a guardrail",
                "context": "as a planning context"}.get(i.get("action_kind", ""), "in practice")
        return f" — {link}: {action[0].lower() + action[1:]}"

    def _driver_sentence(i, rank):
        d = f"`{i['driver']}`"
        verb = "lifts the rate" if i["direction"] == "up" else "weighs on the rate"
        opener = _OPENERS[min(rank, len(_OPENERS) - 1)]
        head = (f"{opener} {d}, which {verb} ({_eff(i)})" if rank
                else f"{opener} {d}: posts with more of it sit measurably higher on the "
                     f"performance ladder ({_eff(i)})" if i["direction"] == "up"
                else f"{opener} {d}: more of it drags posts down the performance ladder ({_eff(i)})")
        return head + _useful_action(i) + "."

    def _tail_sentence(rest):
        """Drivers beyond the first four, folded into ONE compact closing sentence."""
        bits = [f"`{i['driver']}` ({'+' if i['direction'] == 'up' else '−'}, {_eff(i)})"
                for i in rest]
        return ("The remaining validated drivers are smaller but equally stable: "
                + "; ".join(bits) + ".")

    def part_for(title, label, predicate):
        sub = [i for i in ba.insights if predicate(i)]
        if not sub:
            return
        L.append(f"## {title}\n")
        uid = sub[0]["unit"]
        mu = unit_map.get(uid) or {}
        mt = mu.get("metrics") or {}
        sev = (mu.get("overfit") or {}).get("severity", "")
        conf = ("with solid generalization" if sev == "OK"
                else "with acceptable generalization" if sev in ("MILD", "MODERATE")
                else "whose strong memorisation tendency means directions are trustworthy but "
                     "magnitudes are indicative")
        L.append(f"These readings come from the {label} model — robust held-out Test QWK "
                 f"{_rqwk(mt)}, {conf}. Within each industry, drivers are ordered by the "
                 f"strength of their measured effect.\n")
        # global managerial implication (the unit's model-composition reading), first
        for g in [i for i in sub if i.get("insight_type") == "vi_global"]:
            L.append("### Global managerial implications (variable importance)\n")
            L.append(g["implication"] + "\n")
        sub = [i for i in sub if i.get("insight_type") != "vi_global"]
        sparse = _sparse_inds(uid)
        for ind in sorted({i["industry"] for i in sub}):
            ins = [i for i in sub if i["industry"] == ind]
            drv = [i for i in ins if i.get("insight_type", "driver") == "driver"]
            vi_ins = [i for i in ins if i.get("insight_type") == "vi_industry"]
            act = sorted([i for i in drv if i["actionable"]],
                         key=lambda i: -abs(i["shap"]["mean"]))
            cav = sorted([i for i in drv if not i["actionable"]],
                         key=lambda i: -abs(i["shap"]["mean"]))
            L.append(f"### {ind}\n")
            para = []
            if ind in sparse:
                para.append(f"{ind} has a small held-out sample here, so the per-industry score is "
                            "indicative; the driver directions below remain model-level evidence.")
            if act:
                para.append(f"{len(act)} driver{'s' if len(act) > 1 else ''} clear{'s' if len(act) == 1 else ''} "
                            f"the full validity bar in {ind}.")
                for rank, i in enumerate(act[:4]):
                    para.append(_driver_sentence(i, rank))
                if len(act) > 4:
                    para.append(_tail_sentence(act[4:]))
            if cav:
                names = ", ".join(f"`{i['driver']}` ({'up' if i['direction'] == 'up' else 'down'})"
                                  for i in cav)
                para.append(f"Beyond the validated set, {names} point{'s' if len(cav) == 1 else ''} in a "
                            f"consistent direction but miss{'es' if len(cav) == 1 else ''} the full "
                            f"evidence bar — read {'it' if len(cav) == 1 else 'them'} as hypotheses to "
                            f"test in the next campaign cycle, not as commitments.")
            L.append(" ".join(para) + "\n")
            plot = next((i["evidence"]["plot"] for i in drv if i["evidence"].get("plot")), None)
            ap = C.to_abs(plot, data_root)
            if ap and os.path.isfile(ap):
                L.append(md_img(ap, f"{ins[0]['unit']} — SHAP (95% CI) drivers, {ind}", "0.72\\textwidth"))
            # per-industry variable importance: where the model looks in THIS industry,
            # with the managerial implication tied to the importance ranking
            for v in vi_ins:
                L.append(f"**Variable importance — {ind}.** " + v["implication"] + "\n")
                vp = C.to_abs((v.get("evidence") or {}).get("plot"), data_root)
                if vp and os.path.isfile(vp):
                    L.append(md_img(vp, f"{v['unit']} — variable importance (mean |SHAP|, "
                                        f"95% CI), {ind}", "0.62\\textwidth"))

    # Section groups are DERIVED from the insights (deploy-robust: single-track datasets,
    # new segments and different KPI names produce the right sections automatically).
    for track, seg, title, label, pred in _insight_groups(ba, unit_map):
        part_for(title, label, pred)

    L.append("# Cross-cutting caveats\n")
    L.append("> " + "  \n> ".join(
        [f"**{m['id']}:** {c}" for m in ba.model_validation for c in m["caveats"]]
        + ["Ordinal classes are industry-relative — never compare class labels across industries."]) + "\n")

    # ── Conclusions: the wrap-up a first-time reader takes away (computed from BA_insights) ──
    L.append("# Conclusions\n")
    n_units = len(ba.model_validation)
    n_act, n_cav = meta.get("n_actionable", 0), meta.get("n_caveat", 0)
    L.append(f"This report walked a single path end to end: a campaign dataset of influencer content was "
             f"taken in, explored, enriched with media features, prepared without statistical leakage, and "
             f"modelled as {n_units} ordinal models — one per content format and KPI — whose validated "
             f"drivers were then translated into the managerial readings of Part II. Every step was "
             f"recorded in a decision log, every claim traces to measured evidence, and weak evidence was "
             f"carried as an explicit caveat rather than silently dropped: of the significant drivers "
             f"surfaced, {n_act} met the full actionability bar and {n_cav} remain directional hypotheses.\n")

    def _top_drivers(predicate, k=3):
        from collections import defaultdict
        acc = defaultdict(lambda: [0, 0.0, 0, 0])    # driver -> [n_industries, sum|shap|, n_up, n_down]
        for i in ba.insights:
            if i.get("insight_type", "driver") != "driver":
                continue                              # conclusions rank SHAP-driver insights only
            if i["actionable"] and predicate(i):
                a = acc[i["driver"]]
                a[0] += 1
                a[1] += abs(i["shap"]["mean"])
                a[2 if i["direction"] == "up" else 3] += 1
        # deterministic ranking: breadth across industries, then mean strength, then name
        rank = sorted(acc.items(), key=lambda kv: (-kv[1][0], -kv[1][1] / max(kv[1][0], 1), kv[0]))
        out = []
        for d, (n, tot, n_up, n_down) in rank[:k]:
            direc = ("up" if n_down == 0 else "down" if n_up == 0
                     else f"mixed:{n_up}:{n_down}")
            out.append((d, n, tot / max(n, 1), direc))
        return out

    for track, seg, _title, label, pred in _insight_groups(ba, unit_map):
        i0 = next(i for i in ba.insights
                  if i["track"] == track and (i.get("platform_segment") or "none") == seg)
        rate = (unit_map.get(i0["unit"]) or {}).get("rate_short", "rate")
        title = f"{label} ({rate})"
        top = _top_drivers(pred)
        if not top:
            continue
        bits = []
        for d, n, mean_abs, direc in top:
            if direc.startswith("mixed"):
                _, n_up, n_down = direc.split(":")
                arrow = (f"industry-dependent: lifts the rate in {n_up}, weighs on it in "
                         f"{n_down} — see Part II")
            else:
                arrow = "lifting the rate" if direc == "up" else "depressing the rate"
            span = f"validated in {n} industr{'ies' if n > 1 else 'y'}"
            bits.append(f"`{d}` ({arrow}; {span}, avg effect {mean_abs:.3f})")
        L.append(f"**{title}.** The recurring, validated content levers are: " + "; ".join(bits) + ".\n")

    quality = "; ".join(
        f"{m['id']}: robust test QWK {_rqwk(m['metrics'])}, overfit {m['overfit']['severity'].lower()}"
        + (", usable for action" if m["usable_for_actionable"] else ", caveat-only")
        for m in ba.model_validation)
    L.append(f"**How far to trust it.** {quality}. All models respect the ordering of the performance "
             f"classes and were scored on creators never seen in training; magnitudes are within-industry "
             f"and must never be compared across industries.\n")
    L.append("**How to use this report.** Plan content choices industry by industry from Part II — adopt "
             "the validated levers, treat the caveated directions as test hypotheses for the next cycle, "
             "and re-estimate once new campaign data accumulates. The companion HTML dashboard offers the "
             "same evidence as filterable action cards; the analysis `findings/` folder preserves the full "
             "machine-readable audit trail (phase hand-offs, decision logs, per-model diagnostic notes) "
             "for technical review. This document is self-sufficient for the business reader: everything "
             "needed to understand the data, the method, the decisions taken along the way and the "
             "resulting recommendations is in the pages above.\n")
    return "\n".join(L)


def build_markdown(ba, data_root, findings_dir):
    """Full markdown with a pandoc YAML metadata header (geometry/fontsize)."""
    head = ("---\n"
            "geometry: \"margin=2.3cm\"\n"
            "fontsize: 11pt\n"
            "title: \"\"\n"
            "---\n\n")
    return head + build_body_md(ba, data_root, findings_dir)


def convert_pdf(body_md_path, preamble_path, cover_path, pdf_path):
    """pandoc + a LaTeX engine, with the designed preamble + cover.
    Returns the engine used, or None on failure."""
    if not shutil.which("pandoc"):
        return None
    for engine in ("xelatex", "lualatex"):
        if not shutil.which(engine):
            continue
        try:
            subprocess.run(
                ["pandoc", body_md_path, "-f", "markdown-raw_tex", "-o", pdf_path, f"--pdf-engine={engine}",
                 "--include-in-header", preamble_path, "--include-before-body", cover_path,
                 "--toc-depth=2"],
                check=True, capture_output=True, text=True, timeout=300)
            if os.path.isfile(pdf_path) and os.path.getsize(pdf_path) > 0:
                return f"pandoc+{engine}"
        except (subprocess.CalledProcessError, subprocess.TimeoutExpired):
            continue
    return None


def fallback_pdf(md_text, pdf_path, data_root):
    """Self-contained matplotlib PdfPages fallback: flows the same content so a PDF
    is always produced (no external toolchain, no logos/typography)."""
    import re
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.backends.backend_pdf import PdfPages

    body = re.sub(r"^---\n.*?\n---\n", "", md_text, count=1, flags=re.S)
    lines = body.splitlines()
    with PdfPages(pdf_path) as pdf:
        fig = plt.figure(figsize=(8.27, 11.69)); ax = fig.add_axes([0, 0, 1, 1]); ax.axis("off")
        y = [0.96]

        def newpage():
            nonlocal fig, ax
            pdf.savefig(fig); plt.close(fig)
            fig = plt.figure(figsize=(8.27, 11.69)); ax = fig.add_axes([0, 0, 1, 1]); ax.axis("off")
            y[0] = 0.96

        def emit(text, size, weight="normal", dy=0.022, color="black"):
            for seg in textwrap.wrap(text, int(110 * 10 / size)) or [""]:
                if y[0] < 0.06:
                    newpage()
                ax.text(0.06, y[0], seg, fontsize=size, fontweight=weight, color=color,
                        va="top", transform=ax.transAxes)
                y[0] -= dy

        for ln in lines:
            s = ln.rstrip()
            mimg = re.match(r"!\[(.*?)\]\((.*?)\)", s.strip())
            if mimg:
                path = mimg.group(2).split(")")[0].split("{")[0].strip()
                if os.path.isfile(path):
                    try:
                        img = plt.imread(path)
                        if y[0] < 0.42:
                            newpage()
                        ih = 0.30
                        iax = fig.add_axes([0.18, y[0] - ih, 0.64, ih]); iax.imshow(img); iax.axis("off")
                        y[0] -= ih + 0.03
                    except Exception:
                        pass
                continue
            if s.startswith("# "):
                if y[0] < 0.88:
                    newpage()
                emit(s[2:], 16, "bold", 0.035)
            elif s.startswith("## "):
                emit(s[3:], 13, "bold", 0.030)
            elif s.startswith("### "):
                emit(s[4:], 11, "bold", 0.026)
            elif s.startswith(("| ", "> ", "*[")):
                emit(re.sub(r"[|*>]", " ", s), 7.5, "normal", 0.016, "#444444")
            elif s.strip():
                emit(re.sub(r"[*`]", "", s), 9.5, "normal", 0.02)
            else:
                y[0] -= 0.012
        pdf.savefig(fig); plt.close(fig)
    return "matplotlib-fallback"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--insights", required=True, help="BA_insights.md")
    ap.add_argument("--data-root", required=True)
    ap.add_argument("--out-pdf", required=True)
    ap.add_argument("--out-md", default=None, help="optional: keep the intermediate report markdown")
    ap.add_argument("--findings-dir", default=None,
                    help="folder with the per-block decision_log_*.jsonl (default: the insights folder)")
    ap.add_argument("--decision-log", required=True)
    args = ap.parse_args()

    log = C.DecisionLog(args.decision_log, "ba-design")
    raw = open(args.insights, encoding="utf-8").read()
    try:
        ba = C.BAInsights(raw)
    except C.ContractError as e:
        log.add("fail_and_diagnose", reason=f"BA_insights.md non-conformant: {e}"); log.flush()
        raise SystemExit(str(e))

    findings_dir = args.findings_dir or os.path.dirname(os.path.abspath(args.insights))
    md_text = build_markdown(ba, args.data_root, findings_dir)

    # READER-CLEAN self-check: a user-facing deliverable must contain no internal-machinery
    # references (worker ids, handoff filenames, role codes, check flags). Refuse to ship
    # a leaking report (fail-and-diagnose) rather than let the BA gate catch it downstream.
    violations = DN.reader_clean_violations(md_text)
    if violations:
        log.add("fail_and_diagnose", reason="reader-clean check failed",
                violations=[f"{t} ({lab}): …{ctx}…" for t, lab, ctx in violations[:20]])
        log.flush()
        print("READER-CLEAN CHECK FAILED — report NOT written:", file=sys.stderr)
        for t, lab, ctx in violations[:20]:
            print(f"  - {t!r} [{lab}]  …{ctx}…", file=sys.stderr)
        raise SystemExit(2)
    outdir = os.path.dirname(args.out_pdf) or "."
    os.makedirs(outdir, exist_ok=True)
    md_path = args.out_md or os.path.join(outdir, "report.md")
    with open(md_path, "w", encoding="utf-8") as f:
        f.write(md_text)
    preamble_path = os.path.join(outdir, ".report_preamble.tex")
    cover_path = os.path.join(outdir, ".report_cover.tex")
    with open(preamble_path, "w", encoding="utf-8") as f:
        f.write(PREAMBLE_TEX)
    with open(cover_path, "w", encoding="utf-8") as f:
        f.write(build_cover_tex(ba))

    engine = convert_pdf(md_path, preamble_path, cover_path, args.out_pdf)
    if engine is None:
        engine = fallback_pdf(md_text, args.out_pdf, args.data_root)
        log.add("design_fallback", reason="pandoc/xelatex unavailable or failed; used matplotlib fallback "
                                          "(no logos/typography). Content identical.")
    for p in (preamble_path, cover_path):
        try:
            os.remove(p)
        except OSError:
            pass
    if not args.out_md and os.path.exists(md_path):
        try:
            os.remove(md_path)
        except OSError:
            pass

    size = os.path.getsize(args.out_pdf) if os.path.isfile(args.out_pdf) else 0
    log.add("deliverable_produced", artifact=args.out_pdf, kind="written_pdf_report",
            engine=engine, size_bytes=size)
    log.flush()
    print(f"report.pdf written via {engine} ({size} bytes) -> {args.out_pdf}")


if __name__ == "__main__":
    main()
