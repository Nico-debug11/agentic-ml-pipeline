#!/usr/bin/env python3
"""ba_common.py — single source of contract parsing + shared helpers for the BA block.

Mirrors the role of model_common.py for MODEL: everything that touches the
MODEL_context.md contract (frontmatter, role_map, units[], shap_by_industry, the
per-industry §2 tables, the §4 methodology checks) and the BA_insights.md contract
(frontmatter, insights[], model_validation[]) is parsed here, once. Also holds:
role resolution (by role, never by literal name), diagnostic-plot resolution by
category (naming differs per unit), the R7-sub-role rate names, the feature
action-kind classifier (so a structural/temporal driver is never given a
nonsensical "increase/optimize" verb), and the decision-log helper.

No I/O side effects on import. EVIDENCE-BOUND: this module only reads/maps what
MODEL produced; it never fabricates a value.
"""
import json
import os
import re
import datetime

import yaml

# ── repo-relative <-> absolute path helpers (CLAUDE §10: artifacts use repo-rel) ──
# data_root is the absolute path to the `pipeline-data` directory; repo-relative
# paths are written as "pipeline-data/output/...". This keeps artifacts portable.

def repo_rel(abs_path, data_root):
    data_root = os.path.abspath(data_root).rstrip("/")
    abs_path = os.path.abspath(abs_path)
    prefix = data_root + "/"
    leaf = os.path.basename(data_root)  # normally "pipeline-data"
    if abs_path.startswith(prefix):
        return f"{leaf}/" + abs_path[len(prefix):]
    return abs_path


def to_abs(rel_path, data_root):
    """Resolve a repo-relative artifact path against data_root's parent."""
    if rel_path is None:
        return None
    if os.path.isabs(rel_path):
        return rel_path
    data_root = os.path.abspath(data_root).rstrip("/")
    leaf = os.path.basename(data_root)
    parent = os.path.dirname(data_root)
    if rel_path.startswith(leaf + "/"):
        return os.path.join(parent, rel_path)
    # Upstream blocks write logical paths with the canonical "pipeline-data/" prefix whatever
    # the workspace folder is called: resolve those against data_root too.
    if rel_path.startswith("pipeline-data/"):
        return os.path.join(data_root, rel_path[len("pipeline-data/"):])
    # already relative to data_root
    return os.path.join(data_root, rel_path)


# ── decision log (JSONL, append) ──────────────────────────────────────────────
class DecisionLog:
    def __init__(self, path, worker):
        self.path = path
        self.worker = worker
        self.records = []

    def add(self, event, **fields):
        rec = {"ts": datetime.datetime.now().isoformat(), "block": "BA",
               "worker": self.worker, "event": event}
        rec.update(fields)
        self.records.append(rec)
        return rec

    def flush(self, mode="a"):
        if not self.path:
            return
        os.makedirs(os.path.dirname(self.path), exist_ok=True)
        with open(self.path, mode) as f:
            for r in self.records:
                f.write(json.dumps(r, ensure_ascii=False) + "\n")
        self.records = []


# ── generic markdown helpers ──────────────────────────────────────────────────
def split_frontmatter(text):
    """Return (frontmatter_dict, body). Empty dict if no frontmatter."""
    m = re.match(r"^---\n(.*?)\n---\n?(.*)$", text, re.S)
    if not m:
        return {}, text
    try:
        fm = yaml.safe_load(m.group(1)) or {}
    except yaml.YAMLError:
        fm = {}
    return fm, m.group(2)


def yaml_block_with_key(text, key):
    """Return the parsed object of the first ```yaml fenced block that contains
    `key:` at column 0, or None."""
    for m in re.finditer(r"```ya?ml\n(.*?)```", text, re.S):
        body = m.group(1)
        if re.search(rf"(?m)^{re.escape(key)}:", body):
            return yaml.safe_load(body)
    return None


# ── MODEL_context.md parsing (the authoritative upstream contract) ─────────────
class ModelContext:
    """Parsed MODEL_context.md. The MACHINE blocks (units[], shap_by_industry)
    are authoritative; prose §2/§4 tables are supplementary (per-industry detail
    + methodology-check wording), parsed defensively (negative QWK + NaN safe)."""

    def __init__(self, raw):
        self.raw = raw
        self.frontmatter, self.body = split_frontmatter(raw)

        b1 = yaml_block_with_key(raw, "role_map")
        if not b1 or "role_map" not in b1 or "units" not in b1:
            raise ContractError("role_map / units[] machine block not found or unreadable in MODEL_context.md")
        self.role_map = b1["role_map"]
        self.units = b1["units"]
        if not self.role_map or not self.units:
            raise ContractError("role_map or units[] empty")

        b3 = yaml_block_with_key(raw, "shap_by_industry")
        if not b3 or "shap_by_industry" not in b3:
            raise ContractError("shap_by_industry machine block not found in MODEL_context.md")
        self.shap_by_industry = b3["shap_by_industry"]

        # §3 second machine block: variable_importance (model composition). Parsed
        # leniently here ({} when absent) — extract_insights fail-and-diagnoses with a
        # precise reason, mirroring the MODEL gate that requires it for fitted units.
        bvi = yaml_block_with_key(raw, "variable_importance")
        self.variable_importance = (bvi or {}).get("variable_importance", {}) or {}

        self.per_industry = self._parse_per_industry_tables(raw)   # §2
        self.method_checks = self._parse_methodology_checks(raw)   # §4

    # --- role resolution (by role, NEVER by literal name) ---
    def roles_for(self, role):
        return [c for c, r in self.role_map.items() if r == role]

    def unit_by_id(self, uid):
        for u in self.units:
            if u["id"] == uid:
                return u
        return None

    @staticmethod
    def _parse_per_industry_tables(raw):
        """§2 per-industry rows: '| <Industry> | <N int> | <QWK|NaN> | <Acc> | <Notes> |'
        grouped under '### <unit> — ...'. Requires an INTEGER n_test in col2, which
        cleanly excludes the Train/CV/Test metric table rows."""
        out = {}
        cur = None
        for line in raw.splitlines():
            h = re.match(r"###\s+([A-Za-z0-9_]+)\s+—", line)
            if h:
                cur = h.group(1)
                out.setdefault(cur, [])
                continue
            if cur is None:
                continue
            r = re.match(r"\|\s*([A-Za-z][A-Za-z0-9 /_-]*?)\s*\|\s*(\d+)\s*\|\s*(-?[\d.]+|NaN|nan)\s*\|",
                         line)
            if r and r.group(1).strip().lower() not in ("industry", "metric"):
                qwk = None if r.group(3).lower() == "nan" else float(r.group(3))
                out[cur].append({"industry": r.group(1).strip(),
                                 "n_test": int(r.group(2)), "test_qwk": qwk})
        return out

    @staticmethod
    def _parse_methodology_checks(raw):
        """§4 table: '| <unit> | <overlap> | <enc> | <sibling excl> | <methodology_ok> |'."""
        out = {}
        for line in raw.splitlines():
            r = re.match(r"\|\s*([A-Za-z0-9_]+_[A-Za-z0-9]+)\s*\|\s*([^|]+?)\s*\|\s*([^|]+?)\s*\|"
                         r"\s*([^|]+?)\s*\|\s*(true|false)\s*\|", line, re.I)
            if r and r.group(1).lower() not in ("unit",):
                out[r.group(1)] = {
                    "creator_overlap": r.group(2).strip(),
                    "encoder_bounds_train_only": r.group(3).strip(),
                    "sibling_exclusion": r.group(4).strip(),
                    "methodology_ok": r.group(5).lower() == "true",
                }
        return out


class ContractError(Exception):
    """Raised when an upstream/own contract is structurally broken (fail-and-diagnose)."""


# ── R7 sub-role -> human rate name (the meaning of the target rate) ────────────
RATE_NAME = {
    "R7-conversion": "click-through rate (clicks÷reach)",
    "R7-engagement": "engagement rate (likes÷reach)",
    "R7-awareness": "awareness/reach",
}

RATE_SHORT = {
    "R7-conversion": "CTR",
    "R7-engagement": "ER",
    "R7-awareness": "reach",
}


def rate_name(numerator_role):
    return RATE_NAME.get(numerator_role, numerator_role)


def rate_short(numerator_role):
    return RATE_SHORT.get(numerator_role, numerator_role)


# ── content label for "when planning <X> content" (by track / segment) ─────────
def content_label(track, platform_segment):
    if track == "STO":
        return "Stories"
    seg = (platform_segment or "").upper()
    if "REEL" in seg or seg.startswith("IG"):
        return "Instagram Reels"
    if "TIKTOK" in seg or seg.startswith("TT"):
        return "TikTok posts"
    # unknown segment level: reader-clean generic label (never the internal track id)
    return "feed-video content"


# ── feature action-kind (resolve BY ROLE, so structural/temporal drivers are not
#    given a nonsensical "increase/optimize" verb) ──────────────────────────────
TEMPORAL_ROLES = {"temporal"}
SELECTION_ROLES = {"R3"}                 # follower count / creator-tier -> creator selection
TARGETING_ROLES = {"R8-industry", "R8", "R2", "R4"}  # context / targeting, not a content lever
LEVER_ROLES = {"R9", "R8-brand", "text", "flag", "story-group", "rolling"}  # content/creative levers


def feature_action_kind(feature, role_map):
    """Map a driver to one of: 'lever' (creative knob you can set),
    'timing' (a temporal signal you schedule around),
    'targeting' (a structural/context axis to aim at, not set),
    'selection' (a creator-selection signal). Defaults to 'lever' for unknown
    content-ish roles. Role is resolved from the inherited role_map (no hard names)."""
    role = role_map.get(feature)
    if role in TEMPORAL_ROLES:
        return "timing"
    if role in SELECTION_ROLES:
        return "selection"
    if role in TARGETING_ROLES:
        return "targeting"
    if role in LEVER_ROLES:
        return "lever"
    # rolling-activity counts (e.g. *_last_30d) read as cadence levers
    if role == "rolling":
        return "lever"
    return "lever"


def action_verb(kind, direction):
    """Imperative recommended-action stem (HTML)."""
    up = direction == "up"
    return {
        "lever": ("Increase / optimize" if up else "Reduce / limit"),
        "timing": ("Favor higher" if up else "Favor lower"),
        "targeting": ("Prioritize (higher class in)" if up else "Expect lower class in"),
        "selection": ("Prefer creators with higher" if up else "Prefer creators with lower"),
    }[kind]


# ── diagnostic-plot resolution by category (naming differs per unit) ───────────
def resolve_unit_plots(unit_plots_dir, industries, data_root):
    """Classify the PNGs in a unit's plots dir into diagnostic categories,
    tolerating the per-unit naming variants (numeric prefixes, case, combined vs
    per-industry SHAP). Returns repo-relative paths (or None / {} when absent)."""
    res = {"confusion": None, "per_industry": None, "qwk_gap": None,
           "shap_combined": None, "shap_by_industry": {},
           "vi_global": None, "vi_by_industry": {}}
    if not unit_plots_dir or not os.path.isdir(unit_plots_dir):
        return res
    files = sorted(os.listdir(unit_plots_dir))

    def relp(fn):
        return repo_rel(os.path.join(unit_plots_dir, fn), data_root)

    for fn in files:
        low = fn.lower()
        if not low.endswith(".png"):
            continue
        # variable importance — global: 05_variable_importance_global.png
        if "variable_importance" in low and "global" in low:
            res["vi_global"] = relp(fn)
            continue
        # variable importance — per industry: 06_vi_<industry>.png
        m = re.match(r"(?:\d+_)?vi_(.+)\.png$", low)
        if m:
            ind_key = m.group(1)
            matched = None
            for ind in industries:
                safe = "".join(ch if ch.isalnum() else "_" for ch in str(ind)).lower()
                if ind.lower() == ind_key or safe == ind_key:
                    matched = ind
                    break
            res["vi_by_industry"][matched or ind_key] = relp(fn)
            continue
        # per-industry SHAP-CI: 04_shap_ci_<industry>.png  (case-insensitive)
        m = re.match(r".*shap_ci_(.+)\.png$", low)
        if m:
            ind_key = m.group(1)
            matched = None
            for ind in industries:
                if ind.lower() == ind_key:
                    matched = ind
                    break
            res["shap_by_industry"][matched or ind_key] = relp(fn)
            continue
        if "shap" in low and "industry" in low:        # sto: shap_by_industry.png (combined)
            res["shap_combined"] = relp(fn)
            continue
        if "confusion" in low:
            res["confusion"] = relp(fn)
            continue
        if "per_industry" in low:                       # per_industry_qwk / per_industry_metrics
            res["per_industry"] = relp(fn)
            continue
        if "qwk" in low and ("gap" in low or "train" in low or "cv" in low):
            res["qwk_gap"] = relp(fn)
            continue
    return res


def shap_plot_for(unit_plot_res, industry, unit_id):
    """Best SHAP evidence plot for (unit, industry): per-industry file if present,
    else the combined SHAP-by-industry plot, else the unit's plots dir."""
    by_ind = unit_plot_res.get("shap_by_industry", {})
    if industry in by_ind:
        return by_ind[industry]
    for k, v in by_ind.items():
        if k.lower() == industry.lower():
            return v
    if unit_plot_res.get("shap_combined"):
        return unit_plot_res["shap_combined"]
    return f"pipeline-data/output/plots/{unit_id}/"


def vi_plot_for(unit_plot_res, industry, unit_id):
    """Best variable-importance evidence plot for (unit, industry): the per-industry
    VI chart if present, else the global VI chart, else the unit's plots dir."""
    by_ind = unit_plot_res.get("vi_by_industry", {})
    if industry in by_ind:
        return by_ind[industry]
    for k, v in by_ind.items():
        if k.lower() == str(industry).lower():
            return v
    if unit_plot_res.get("vi_global"):
        return unit_plot_res["vi_global"]
    return f"pipeline-data/output/plots/{unit_id}/"


# ── BA_insights.md parsing (what the renderers read — and ONLY this) ───────────
class BAInsights:
    def __init__(self, raw):
        self.raw = raw
        self.frontmatter, self.body = split_frontmatter(raw)
        block = yaml_block_with_key(raw, "insights")
        if not block or "insights" not in block:
            raise ContractError("insights[] machine block not found in BA_insights.md")
        self.insights = block["insights"]
        mv = yaml_block_with_key(raw, "model_validation")
        self.model_validation = (mv or {}).get("model_validation", [])
        meta = yaml_block_with_key(raw, "meta")
        self.meta = (meta or {}).get("meta", {})
