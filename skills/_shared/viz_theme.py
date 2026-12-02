#!/usr/bin/env python3
"""viz_theme.py — the ONE visual identity shared by every pipeline artifact.

Single source of style: the BA dashboard's design tokens (tinted
neutrals, one restrained blue accent, modular type/spacing scale) extracted here so the
EDA plots/overview and the BA dashboard/report stay visually coherent BY
CONSTRUCTION. Import from any skill script via:

    sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "_shared"))
    import viz_theme as T

Exports:
  TOKENS        — the design-token dict (colors, radii, shadow)
  CSS_ROOT      — the :root CSS block (used verbatim by dashboard + overview)
  BASE_CSS      — minimal card/chip/stat layout CSS for secondary HTML artifacts
  mpl_rcparams()— matplotlib rcParams implementing the same identity
  TRACK_COLORS  — per-track series colors (STO / TT-R)
  CAT_PALETTE   — categorical palette harmonised with the tokens
  fmt_compact   — 12,400 -> "12.4K" axis formatter (no 1e7 offset notation)
  logo_paths()  — optional logos for the HTML/PDF deliverables (none ship with the repository)
"""
import os

TOKENS = {
    "bg": "#FBFBF8", "surface": "#FFFFFF", "surface2": "#F6F7F1",
    "ink": "#17181C", "muted": "#5B616E", "faint": "#8A909C",
    "border": "#E7E8E3", "border_strong": "#D7D9D0",
    "accent": "#3D6E8F", "accent_ink": "#2C5470", "accent_soft": "#E6EEF4", "accent_bar": "#7FA8C4",
    "up": "#2F7D5B", "up_soft": "#E7F2EC", "down": "#B5462F", "down_soft": "#F8EAE5",
    "cav": "#9A6B00", "cav_soft": "#FBF1DC",
    "radius": "12px", "radius_sm": "8px",
    "shadow": "0 1px 2px rgba(20,22,28,.04),0 4px 16px rgba(20,22,28,.04)",
}

CSS_ROOT = """:root{
  --bg:#FBFBF8; --surface:#FFFFFF; --surface-2:#F6F7F1;
  --ink:#17181C; --muted:#5B616E; --faint:#8A909C;
  --border:#E7E8E3; --border-strong:#D7D9D0;
  --accent:#3D6E8F; --accent-ink:#2C5470; --accent-soft:#E6EEF4; --accent-bar:#7FA8C4;
  --up:#2F7D5B; --up-soft:#E7F2EC; --down:#B5462F; --down-soft:#F8EAE5; --cav:#9A6B00; --cav-soft:#FBF1DC;
  --t-xs:.75rem; --t-sm:.85rem; --t-md:.96rem; --t-lg:1.15rem; --t-xl:1.5rem; --t-2xl:2rem;
  --s1:4px; --s2:8px; --s3:12px; --s4:16px; --s5:24px; --s6:32px; --s7:48px; --s8:64px;
  --radius:12px; --radius-sm:8px; --shadow:0 1px 2px rgba(20,22,28,.04),0 4px 16px rgba(20,22,28,.04);
}"""

BASE_CSS = CSS_ROOT + """
*{box-sizing:border-box;margin:0;padding:0}
html{scroll-behavior:smooth}
body{background:var(--bg);color:var(--ink);
  font-family:ui-sans-serif,system-ui,-apple-system,"Helvetica Neue",Arial,sans-serif;
  font-size:15px;line-height:1.55;-webkit-font-smoothing:antialiased}
.num,.mono{font-family:ui-monospace,"SF Mono",Menlo,Consolas,monospace;font-variant-numeric:tabular-nums}
.wrap{max-width:1180px;margin:0 auto;padding:var(--s6) var(--s5)}
.topbar{display:flex;align-items:center;gap:var(--s4);padding:var(--s4) 0;border-bottom:1px solid var(--border)}
.topbar .title b{font-size:var(--t-lg);font-weight:700;letter-spacing:-.01em;display:block}
.topbar .title span{font-size:var(--t-xs);color:var(--muted);text-transform:uppercase;letter-spacing:.08em}
.topbar .meta{margin-left:auto;font-size:var(--t-xs);color:var(--faint);text-align:right;max-width:46ch}
h2{font-size:var(--t-xl);font-weight:700;letter-spacing:-.015em;margin:var(--s7) 0 var(--s2);
  padding-bottom:var(--s2);border-bottom:2px solid var(--accent)}
.lead{color:var(--muted);font-size:var(--t-sm);margin-bottom:var(--s5);max-width:78ch}
.stats{display:grid;grid-template-columns:repeat(4,1fr);gap:var(--s4);margin:var(--s5) 0}
.stat{background:var(--surface);border:1px solid var(--border);border-radius:var(--radius);
  padding:var(--s4) var(--s5);box-shadow:var(--shadow)}
.stat .n{font-size:var(--t-2xl);font-weight:700;letter-spacing:-.02em;line-height:1.1}
.stat .l{font-size:var(--t-xs);color:var(--muted);text-transform:uppercase;letter-spacing:.07em;margin-top:var(--s1)}
.grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(420px,1fr));gap:var(--s5)}
.card{background:var(--surface);border:1px solid var(--border);border-radius:var(--radius);
  box-shadow:var(--shadow);overflow:hidden}
.card .hd{padding:var(--s3) var(--s4);border-bottom:1px solid var(--border)}
.card .hd b{font-size:var(--t-md);font-weight:650}
.card .hd span{font-size:var(--t-xs);color:var(--faint);display:block;margin-top:2px}
.card img{display:block;width:100%;height:auto;background:#fff}
.chip{display:inline-block;font-size:var(--t-xs);color:var(--muted);background:var(--surface-2);
  border:1px solid var(--border);border-radius:999px;padding:2px 10px;margin:0 6px 6px 0}
.chip.acc{color:var(--accent-ink);background:var(--accent-soft);border-color:var(--accent-bar)}
footer{margin-top:var(--s8);padding:var(--s5) 0;border-top:1px solid var(--border);
  color:var(--faint);font-size:var(--t-xs)}
@media(max-width:900px){.stats{grid-template-columns:repeat(2,1fr)}.grid{grid-template-columns:1fr}}
"""

# Per-track series colors (harmonised with the tokens; distinguishable, print-safe)
TRACK_COLORS = {"STO": "#3D6E8F", "TT-R": "#C0792B"}

# Categorical palette: accent first, then tinted complements (no harsh saturation)
CAT_PALETTE = ["#3D6E8F", "#C0792B", "#B5462F", "#2F7D5B", "#6B5B95",
               "#9A6B00", "#5B616E", "#7FA8C4"]


def logo_paths():
    """Optional logos for the deliverables: the PNG files in skills/_shared/assets/, in
    alphabetical order, at most two. The repository ships none, so by default the report,
    the dashboard and the EDA overview carry no logo."""
    d = os.path.join(os.path.dirname(os.path.abspath(__file__)), "assets")
    if not os.path.isdir(d):
        return []
    return [os.path.join(d, f) for f in sorted(os.listdir(d)) if f.lower().endswith(".png")][:2]


def mpl_rcparams():
    """Matplotlib rcParams implementing the identity (apply with plt.rcParams.update)."""
    return {
        "figure.facecolor": "#FFFFFF",
        "axes.facecolor": "#FFFFFF",
        "savefig.facecolor": "#FFFFFF",
        "font.family": "sans-serif",
        "font.sans-serif": ["Helvetica Neue", "Helvetica", "Arial", "DejaVu Sans"],
        "text.color": TOKENS["ink"],
        "axes.labelcolor": TOKENS["muted"],
        "axes.edgecolor": TOKENS["border_strong"],
        "axes.linewidth": 0.9,
        "axes.titlesize": 12.5, "axes.titleweight": "bold", "axes.titlecolor": TOKENS["ink"],
        "axes.titlepad": 10.0,
        "axes.labelsize": 10,
        "axes.grid": True, "grid.color": TOKENS["border"], "grid.linewidth": 0.7,
        "axes.axisbelow": True,
        "axes.spines.top": False, "axes.spines.right": False,
        "xtick.color": TOKENS["muted"], "ytick.color": TOKENS["muted"],
        "xtick.labelsize": 8.8, "ytick.labelsize": 8.8,
        "legend.frameon": False, "legend.fontsize": 9,
        "axes.prop_cycle": __import__("cycler").cycler(color=CAT_PALETTE),
    }


def fmt_compact(x, _pos=None):
    """Axis tick formatter: 12_400_000 -> '12.4M' (kills 1e7 offset notation)."""
    ax = abs(x)
    if ax >= 1e9:
        s = f"{x/1e9:.1f}B"
    elif ax >= 1e6:
        s = f"{x/1e6:.1f}M"
    elif ax >= 1e3:
        s = f"{x/1e3:.1f}K"
    elif ax >= 1 or x == 0:
        s = f"{x:.0f}"
    else:
        s = f"{x:.2f}"
    return s.replace(".0K", "K").replace(".0M", "M").replace(".0B", "B")
