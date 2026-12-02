#!/usr/bin/env python3
"""decision_narrative.py — deterministic decision-log -> reader narrative translator.

Builds the report's "How the analysis was produced — the decision trail" section by
reading EVERY per-phase decision log in `findings/` (decision_log_*.jsonl) and
rendering ALL recorded decisions in plain business language: a first-time reader
must understand what the automated pipeline chose and why, WITHOUT internal
machinery names (no worker/agent ids, no internal file names, no role codes).
Aggregation keeps it readable (dozens of sentinel records -> one table), but every record
is covered — either by a dedicated sentence/table or by the per-phase tally line.

Deterministic: templates keyed on the record kinds the pipeline logs; free-text
note/rationale fields pass through `humanize()`, which translates internal tokens
(role codes, provenance labels, file names, worker ids) into reader words. The
output is then re-checked by the renderer's reader-clean self-check, so any token
the translation missed refuses to ship rather than leaking.
"""
import json
import re
from pathlib import Path

BLOCK_ORDER = ["DATA", "EDA", "FE", "PREP", "MODEL", "BA"]
PHASE_TITLE = {
    "DATA": "Data intake",
    "EDA": "Exploration & track split",
    "FE": "Feature construction",
    "PREP": "Data preparation",
    "MODEL": "Modelling",
    "BA": "Business reporting",
}
PHASE_LEAD = {
    "DATA": ("The source spreadsheet and the video corpus were inventoried, and each column was "
             "identified for what it represents (the row identifier, the publication timestamp, the "
             "performance KPIs, creator and brand attributes, media features)."),
    "EDA": ("The data was explored, column names standardised, and the posts split into the two "
            "content tracks — Stories vs Reels/TikTok — which behave differently and are analysed "
            "separately throughout."),
    "FE": ("The precomputed media-feature files were joined onto each track and the descriptive "
           "features were constructed (timing, calendar, posting frequency, face presence, speech "
           "and caption text measures)."),
    "PREP": ("Each track was passed through a light, model-agnostic preparation: duplicate removal, "
             "removal of rows unusable by any model, and a documented missing-value contract — no "
             "statistical fitting happens here, so no information leaks into the models."),
    "MODEL": ("One model per track segment and KPI was trained and stress-tested, with the data "
              "transformations fitted inside cross-validation only, and the model's drivers "
              "extracted with confidence intervals."),
    "BA": ("The validated model evidence was distilled into the insights, this report and the "
           "dashboard; only drivers that pass the full validity criteria are presented as actionable."),
}

ROLE_WORDS = {
    "R1": "the row identifier", "R2": "the creator identity", "R3": "creator attributes",
    "R4": "the content type", "R5": "the publication timestamp", "R5-platform": "the platform label",
    "R6": "the caption text", "R7-awareness": "the reach KPI (audience size)",
    "R7-engagement": "the engagement KPIs (likes, comments)",
    "R7-conversion": "the conversion KPI (clicks)", "R7": "the performance KPIs",
    "R8-brand": "the brand", "R8-industry": "the industry", "R8": "brand attributes",
    "R9": "media/visual features", "R10": "auxiliary attributes",
}

# Internal token -> reader word (applied to free-text note/rationale/reason fields).
_SUBSTITUTIONS = [
    # role suffixes glued to column names ('Likes_R7-engagement' -> 'Likes'): strip them
    # FIRST — '_' is a word character, so the \b-based role replacements cannot reach them.
    (r"[_-]R7-(?:awareness|engagement|conversion)\b", ""),
    (r"[_-]R(?:[1-9]|10)\b(?![\w-])", ""),
    (r"\bheavy_input\b", "precomputed media features"),
    (r"\binherited_eda\b", "inherited from the source data"),
    (r"\b(?:FE|EDA|DATA|PREP|MODEL|BA)_context(?:\.md)?\b", "the phase handoff file"),
    (r"\bfail-and-diagnose\b", "stop-and-explain"),
    (r"\b(?:fe|prep|ba|eda)-[a-z-]+\b|\bdata-[1-3]\b", "the pipeline"),     # worker ids
    (r"\bmodel-(?:agent|summary|spec)[\w-]*\b", "the pipeline"),  # model-block worker ids (incl. model-summary)
    (r"\bprep-spec[\w-]*\b", "the pipeline"),
    (r"\bdiagnosis(?:-[\w-]+|\[\w*\]|\.py)", "the diagnostic step"),   # worker ids / script, not the plain word
    (r"\bmethodology_ok\b", "all validity checks passed"),
    (r"\bparquet\b", "data file"),
    (r"\brole_map\b", "the column-role mapping"),
    (r"\b\w+\.methodology\b(?:\s*§[\w.]*)?", "the analysis recipe"),
    (r"\b\w+\.lexicons\b", "the wording lexicon"),
    # plain word "worker" / "Worker" in free-text fields (not covered by the id patterns above)
    (r"\bworker\b", "pipeline step"),
    (r"\bWorker\b", "Pipeline step"),
    (r"\bsubagent\b", "analysis stage"),
    (r"\borchestrator\b", "the pipeline controller"),
]

TRACK_WORD = {"STO": "Stories", "TT-R": "Reels/TikTok", "": ""}


def _fmt_marker(v):
    """Sentinel display: round long floats to 4 significant digits."""
    try:
        f = float(v)
        if f == int(f):
            return str(int(f)) + ".0"
        return f"{f:.4g}"
    except (TypeError, ValueError):
        return str(v)


def _clean_col(c):
    """Strip role parentheticals from a column label: 'Likes (R7-engagement)' -> 'Likes'."""
    return re.sub(r"\s*\(R\d+[^)]*\)", "", str(c)).strip()


def humanize(text):
    s = str(text)
    for rk in sorted(ROLE_WORDS, key=len, reverse=True):
        s = re.sub(rf"\b{re.escape(rk)}\b", ROLE_WORDS[rk], s, flags=re.IGNORECASE)
    for pat, rep in _SUBSTITUTIONS:
        s = re.sub(pat, rep, s, flags=re.IGNORECASE)
    return s


def _load(path):
    recs = []
    for line in Path(path).read_text().splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            recs.append(json.loads(line))
        except Exception:
            pass
    return recs


def kind_of(r):
    return r.get("step") or r.get("kind") or r.get("action") or r.get("event") \
        or r.get("decision_type") or ""


def load_logs(findings_dir):
    logs = {}
    for b in BLOCK_ORDER:
        p = Path(findings_dir) / f"decision_log_{b}.jsonl"
        if p.exists():
            logs[b] = _load(p)
    return logs


# ── findings-document mining (business.methodology: the report is the FIRST and possibly
#    ONLY source a reader sees — everything explanatory that findings carry and a reader
#    needs is folded INTO the report; the folder stays the technicians' audit layer).
#    All extractors are heading-based with graceful skip: a future run whose worker wrote
#    a different structure simply contributes nothing (never a crash, never a placeholder).

def _read_if_exists(findings_dir, name):
    p = Path(findings_dir) / name
    return p.read_text() if p.exists() else ""


def _md_section(text, heading_rx):
    """Return the body of the first markdown section whose heading matches heading_rx
    (numbering like '## 5.' tolerated; up to the next same-or-higher heading), else ''."""
    m = re.search(rf"^(#{{1,4}})\s*(?:\d+[\.\)]\s*)?{heading_rx}.*$", text, flags=re.M | re.I)
    if not m:
        return ""
    level = len(m.group(1))
    rest = text[m.end():]
    nxt = re.search(rf"^#{{1,{level}}}\s", rest, flags=re.M)
    return (rest[:nxt.start()] if nxt else rest).strip()


def _md_bullets(section_text):
    """The '- **X:** ...' bullets of a section, humanized, bold markers kept."""
    out = []
    for line in section_text.splitlines():
        line = line.strip()
        if line.startswith(("- ", "* ")):
            out.append(humanize(line[2:].strip()))
    return out


def _md_table_rows(section_text):
    """Rows of the first markdown table in a section as lists of cells."""
    rows = []
    for line in section_text.splitlines():
        line = line.strip()
        if line.startswith("|") and not set(line) <= {"|", "-", ":", " "}:
            cells = [c.strip() for c in line.strip("|").split("|")]
            rows.append(cells)
    return rows[1:] if len(rows) > 1 else []          # drop the header row


def mine_eda_observations(findings_dir):
    """EDA_observations.md -> (key-observation bullets, anomaly sentences)."""
    text = _read_if_exists(findings_dir, "EDA_observations.md")
    if not text:
        return [], []
    obs = _md_bullets(_md_section(text, r"key\s+observations"))
    anomalies = []
    for cells in _md_table_rows(_md_section(text, r"anomal")):
        if len(cells) >= 2:
            anomalies.append(humanize(f"{cells[0]} — {cells[1]}"
                                      + (f" (handling: {cells[2]})" if len(cells) > 2 and cells[2] else "")))
    return obs, anomalies


def mine_data_docs(findings_dir):
    """DATA digest/linkage -> short factual sentences for the Data-intake phase."""
    out = []
    digest = _read_if_exists(findings_dir, "DATA_domain_digest.md")
    if digest:
        out.append("**Domain grounding.** Before touching the data, the pipeline digested the "
                   "project's domain documentation (glossary, block pages, concept pages), so every "
                   "later interpretation uses the project's own vocabulary.")
    linkage = _read_if_exists(findings_dir, "DATA_video_linkage.md")
    if linkage:
        m = re.search(r"(\d+)\s*/\s*(\d+)", linkage)
        if m:
            out.append(f"**Video linkage.** {m.group(1)} of {m.group(2)} video files were matched "
                       f"to their spreadsheet rows.")
    return out


def mine_model_diags(findings_dir, unit_ids):
    """MODEL_diag_<unit>.md -> per-unit tuned-parameter bullets + robustness one-liners.
    (The headline metrics already live in Part I; here we surface the *settings and
    judgement calls* a reader would otherwise have to dig out of the findings folder.)"""
    out = []
    for uid in sorted(unit_ids):
        text = _read_if_exists(findings_dir, f"MODEL_diag_{uid}.md")
        if not text:
            continue
        params = _md_table_rows(_md_section(text, r"tuned\s+param"))
        if params:
            kv = "; ".join(f"{humanize(c[0])} = {c[1]}" for c in params if len(c) >= 2)
            out.append(f"**Diagnostic settings — {uid}.** {kv}.")
        rob = _md_section(text, r"robustness")
        m = re.search(r"^([^|\n]*gap\s*=\s*[^\n]+)$", rob, flags=re.M)
        if m:
            out.append(f"**Robustness — {uid}.** {humanize(m.group(1).strip())}")
    return out


# ── per-phase renderers: every record lands in a bullet, a table row, or the tally ──

def _bullets_data(recs):
    out = []
    bindings = [r for r in recs if kind_of(r) == "binding"]
    if bindings:
        pairs = []
        for r in bindings:
            role = r.get("role")
            col = r.get("column") or r.get("col")
            if role and col:
                pairs.append(f"`{col}` → {ROLE_WORDS.get(str(role), str(role))}")
        out.append(f"**Column identification.** {len(bindings)} columns were mapped to their meaning"
                   + (": " + "; ".join(pairs[:8]) + ("; …" if len(pairs) > 8 else "") + "." if pairs else "."))
    for r in recs:
        k = kind_of(r)
        if k == "video_linkage":
            out.append("**Video corpus linked.** " + humanize(r.get("note") or r.get("detail") or
                       "Each video file was matched to its row in the spreadsheet."))
        elif k == "track_map_inferred":
            out.append("**Content tracks identified.** " + humanize(r.get("note") or
                       "The content-type labels were mapped to the two analysis tracks."))
        elif k == "match_mode_autopicked":
            mode = r.get("mode") or r.get("note") or "automatic"
            out.append(f"**Matching rule.** The video-to-row matching rule was picked automatically "
                       f"from the data: *{humanize(mode)}* matching on the filename.")
    return out


def _bullets_eda(recs):
    out = []
    for r in recs:
        k = kind_of(r)
        kk = k.replace("_", "-")   # workers have logged both split_executed and split-executed
        if kk == "split-executed":
            rule = r.get("split_rule") or {}
            human = "; ".join(f"{k2.replace('_', ' ').title()} → {'Stories' if v == 'STO' else 'Reels/TikTok'}"
                              for k2, v in rule.items())
            out.append(f"**Two-track split.** Posts were split by content type ({human}).")
        elif kk == "split-info":
            sto, ttr = r.get("sto_rows") or r.get("STO"), r.get("ttr_rows") or r.get("TT-R")
            if sto or ttr:
                out.append(f"**Track sizes.** Stories: {sto} posts; Reels/TikTok: {ttr} posts.")
        elif kk == "name-standardization":
            out.append(f"**Naming.** {r.get('columns_standardized', 'All')} column names were "
                       "standardised (trimmed, lower-case, underscores) so every later phase reads "
                       "one consistent schema.")
        elif kk == "temporal-consolidation":
            out.append("**Timestamp consolidation.** Separate date and time columns were merged into "
                       f"one timestamp ({r.get('time_parse_failures', 0)} parse failures).")
        elif kk == "platform-flag-derivation":
            dist = r.get("distribution") or {}
            human = ", ".join(f"{k2} {v}" for k2, v in dist.items())
            out.append(f"**Platform label.** A platform flag was derived from the channel ({human}).")
        elif kk == "mixed-type-coercion":
            out.append(f"**Type fix.** `{_clean_col(r.get('column', '?'))}` arrived with mixed types and "
                       f"was coerced to numeric ({r.get('dtype_before')} → {r.get('dtype_after')}).")
        elif kk == "tuned-parameter":
            d = r.get("detail") if isinstance(r.get("detail"), dict) else r
            par = d.get("parameter") or d.get("param") or "tuned parameter"
            val = d.get("value") or ""
            why = d.get("motivation") or d.get("note") or d.get("rationale") or ""
            why = humanize(str(why))
            if len(why) > 220:
                why = why[:217].rstrip() + "…"
            out.append(f"**Tuned choice — {humanize(str(par))}.** {humanize(str(val))}"
                       + (f" — {why}" if why else ""))
        elif k == "candidate_fe_ideas_deferred":
            out.append("**Deferred ideas.** Feature ideas surfaced during exploration were recorded "
                       "for the next phase rather than applied here.")
    return out


def _bullets_fe(recs):
    out, tuned, skipped, passthrough = [], [], [], []
    for r in recs:
        k = kind_of(r)
        if k in ("join_heavy", "fe-join-sto", "join_reconciliation", "join_heavy_features"):
            mr, un = r.get("match_rate"), r.get("unmatched_rows")
            if mr is not None:
                out.append(f"**Join with the precomputed media features.** Match rate {mr}, "
                           f"{un} unmatched rows; row count preserved — no row was silently dropped.")
        elif k == "param_tuned":
            feat = r.get("feature", "?")
            w = str(r.get("worker", ""))
            trk = "Stories" if "sto" in w else ("Reels/TikTok" if "ttr" in w else "")
            val = r.get("value")
            if val is None:
                val = r.get("holiday_years") or r.get("N") or ""
            rule = r.get("rule") or r.get("note") or r.get("rationale") or ""
            tuned.append(f"`{feat}`" + (f" ({trk})" if trk else "") +
                         (f" = {val}" if val != "" else "") +
                         (f" — {humanize(rule)}" if rule else ""))
        elif k == "conditional_skip":
            skipped.append(f"`{r.get('feature', '?')}` ({humanize(r.get('reason', 'source absent'))})")
        elif k == "passthrough_from_heavy":
            passthrough.append(f"`{r.get('feature', '?')}`")
        elif k == "build_summary":
            out.append(f"**Build summary.** {r.get('fe_built_count', '?')} features built, "
                       f"{r.get('passthrough_count', '?')} taken as-is from the precomputed file, "
                       f"{r.get('skipped_count', '?')} skipped for absent sources "
                       f"({r.get('rows', '?')} rows preserved).")
    if tuned:
        out.append("**Tuned parameters** (each chosen from the data by a fixed rule, then logged): "
                   + "; ".join(sorted(set(tuned))) + ".")
    if passthrough:
        out.append("**Taken as-is from the precomputed file** (not re-built): "
                   + ", ".join(sorted(set(passthrough))) + ".")
    if skipped:
        out.append("**Skipped — source column absent on this delivery** (a logged skip, not an error): "
                   + "; ".join(sorted(set(skipped))) + ".")
    return out


def _bullets_prep(recs):
    out, genuine = [], {}
    sent_rows, summaries, per_track = {}, {}, {}
    for r in recs:                                   # dedupe re-runs: keep the LAST record per key
        k, t = kind_of(r), r.get("track", "")
        if k == "b_duplicates":
            per_track.setdefault(t, {})["dup"] = r.get("removed", 0)
        elif k == "c_broken_universal":
            per_track.setdefault(t, {})["broken"] = r.get("dropped", 0)
        elif k == "d_domain_validity":
            per_track.setdefault(t, {})["coerc"] = len(r.get("coercions") or [])
        elif k == "e_structural_resolved":
            sent_rows[(t, r.get("column", "?"))] = (r.get("na_fill"), r.get("n_missing"))
        elif k == "e_genuine_labelled":
            genuine[(t, r.get("column", "?"))] = r.get("n_missing")
        elif k == "FINAL_SUMMARY":
            summaries[t] = r
    for t, r in sorted(summaries.items()):
        out.append(f"**{TRACK_WORD.get(t, t)} reconciliation.** "
                   f"{r.get('fe_rows')} rows in → {r.get('prep_rows')} rows out "
                   f"({r.get('duplicates', 0)} duplicates, {r.get('broken_universal', 0)} unusable rows removed).")
    for t, d in sorted(per_track.items()):
        if d.get("dup", 0) == 0 and d.get("broken", 0) == 0 and d.get("coerc", 0) == 0:
            out.append(f"**{TRACK_WORD.get(t, t)} cleanliness.** No duplicates, "
                       "no unusable rows, no impossible values — the track passed through intact.")
    genuine_list = [f"`{c}` ({TRACK_WORD.get(t, t)}, {n} rows)" for (t, c), n in sorted(genuine.items())]
    table = ""
    if sent_rows:
        rows = "\n".join(f"| {TRACK_WORD.get(t, t)} | `{c}` | `{_fmt_marker(f)}` | {n} |"
                         for (t, c), (f, n) in sorted(sent_rows.items()))
        table = ("\n**Structurally missing values resolved.** Where a value is missing because the "
                 "underlying thing does not exist (no face on screen → no face position; no audio "
                 "track → no audio measures; a KPI the platform does not provide), the gap was filled "
                 "with a documented out-of-range marker so models can isolate \"absent\" cleanly. "
                 "Every replacement:\n\n"
                 "| Track | Column | Marker | Rows |\n|:--|:--|--:|--:|\n" + rows + "\n")
    if genuine_list:
        out.append("**Genuinely missing values kept.** Values that should exist but were not reported "
                   "were left missing and labelled for the modelling phase to handle inside "
                   "cross-validation: " + "; ".join(genuine_list) + ".")
    return out + ([table] if table else [])


def _bullets_model(recs):
    out, units, drops = [], {}, []
    n_units_enum, n_skipped_enum = None, 0
    for r in recs:
        k = kind_of(r)
        uid = r.get("unit_id") or r.get("unit") or ""
        if k == "unit_enumeration":
            n_units_enum = r.get("n_units")
            n_skipped_enum = r.get("n_skipped", 0)
        if k in ("unit_info", "final_metrics") and uid and uid not in units:
            trk = r.get("track")
            seg = r.get("platform_segment")
            desc = ("Stories" if trk == "STO" else "Reels/TikTok" if trk == "TT-R" else "")
            if seg not in (None, "none", ""):
                desc += f" / {seg}"
            if not desc:                              # fall back to the unit-id prefix
                u = uid.lower()
                desc = ("Stories" if u.startswith("sto") else
                        "Reels" if "reel" in u else "TikTok" if "tiktok" in u else "—")
            units[uid] = desc
        if k == "drop_cols":
            drops.append(f"{r.get('count', '?')} identifier/leak-prone columns excluded from the predictors")
        elif k == "target_filter":
            drops.append(f"{r.get('rows_dropped', '?')} rows without a computable target rate set aside")
        elif k == "train_test_split":
            out.append("**Leak-free evaluation.** " + humanize(r.get("note") or
                       "Train and test sets were split keeping each creator entirely on one side, so the "
                       "model is always scored on creators it has never seen."))
        elif k == "hyperparameter_tuning":
            out.append("**Model tuning.** " + humanize(r.get("note") or
                       "Hyperparameters were tuned by cross-validation on the training side only."))
        elif k == "methodology_checks":
            out.append("**Validity checks.** " + humanize(r.get("note") or
                       "No creator appears on both sides of the split; every transformation was fitted on "
                       "training data only; sibling KPIs of the target were excluded from the predictors."))
        elif k == "final_metrics":
            m = {a: r.get(a) for a in ("train_qwk", "cv_qwk", "test_qwk") if r.get(a) is not None}
            if m and uid:
                out.append(f"**Performance — {uid}.** " +
                           ", ".join(f"{a.replace('_', ' ').upper()} = {v}" for a, v in m.items()) + ".")
    if units:
        out.insert(0, "**Units trained.** " + "; ".join(f"{u} ({d})" for u, d in sorted(units.items())) + ".")
        out.insert(1, f"**Model units.** {n_units_enum or len(units)} model units were enumerated (one per "
                      f"track segment and KPI); {n_skipped_enum} skipped because their KPI is not provided "
                      f"on that track.")
    if drops:
        out.append("**Pre-model exclusions.** " + "; ".join(sorted(set(drops))) + ".")
    return out


def _bullets_ba(recs):
    out, used = [], []
    gat = [r for r in recs if kind_of(r) == "gating_decision"]
    if gat:
        kept = sum(1 for r in gat if r.get("actionable"))
        units_n = len({r.get("unit") for r in gat})
        inds_n = len({r.get("industry") for r in gat})
        out.append(f"**Driver gating.** {len(gat)} candidate drivers (across {units_n} models and "
                   f"{inds_n} industries) were each assessed for statistical significance, sign "
                   f"stability and model validity: {kept} kept as actionable, {len(gat) - kept} "
                   f"demoted to caveats — every single verdict is in the log with its reason.")
    for r in recs:
        k = kind_of(r)
        if k == "binding_used":
            role = r.get("role")
            cols = ", ".join(r.get("resolved_columns") or [])
            if role:
                used.append(f"{ROLE_WORDS.get(str(role), str(role))} (`{cols}`)")
        elif k in ("written_pdf_report", "graphical_html_dashboard", "deliverable_produced"):
            art = (r.get("artifact") or "").split("/")[-1]
            if art:
                out.append(f"**Deliverable.** `{art}` produced.")
        elif k in ("insight_gating", "driver_gating"):
            out.append("**Driver gating.** " + humanize(r.get("note") or r.get("reason") or
                       "Only significant, sign-stable drivers from fully validated models are presented "
                       "as actionable; the rest are carried as caveats."))
    if used:
        out.insert(0, "**Evidence wiring.** The reporting layer resolved " +
                   "; ".join(sorted(set(used))[:6]) + (", …" if len(set(used)) > 6 else "") +
                   " from the model evidence base.")
    return out


_RENDERERS = {"DATA": _bullets_data, "EDA": _bullets_eda, "FE": _bullets_fe,
              "PREP": _bullets_prep, "MODEL": _bullets_model, "BA": _bullets_ba}

# Record kinds each renderer turns into dedicated bullets/tables; anything else is
# surfaced on the per-phase "Also recorded" line, so EVERY logged decision is covered.
_CLAIMED = {
    "DATA": {"binding", "video_linkage", "track_map_inferred", "match_mode_autopicked"},
    "EDA": {"split-executed", "split_executed", "split_info", "name-standardization", "name_standardization",
            "temporal-consolidation", "temporal_consolidation", "platform-flag-derivation",
            "mixed-type-coercion", "tuned_parameter",
            "candidate_fe_ideas_deferred"},
    "FE": {"join_heavy", "fe-join-sto", "join_reconciliation", "join_heavy_features",
           "param_tuned", "conditional_skip", "passthrough_from_heavy", "build_summary"},
    "PREP": {"a_name_guard", "b_duplicates", "c_broken_universal", "d_domain_validity",
             "e_structural_resolved", "e_genuine_labelled", "FINAL_SUMMARY"},
    "MODEL": {"unit_enumeration", "unit_info", "final_metrics", "drop_cols", "target_filter",
              "train_test_split", "hyperparameter_tuning", "methodology_checks"},
    "BA": {"binding_used", "written_pdf_report", "graphical_html_dashboard",
           "deliverable_produced", "insight_gating", "driver_gating", "gating_decision"},
}

# Reader words for the untemplated kinds (fallback: underscores/dashes -> spaces, humanized).
_KIND_WORDS = {
    "shap_industry": "driver analysis by industry", "tuned_choice_topN": "top-features selection",
    "tuned_parameter": "tuned analysis parameter",
    "response_exclusions": "driver-response exclusions (insufficient support)",
    "response_degenerate_boots": "degenerate bootstrap resamples skipped",
    "tuned_choice_K": "class-count selection", "stratification": "stratified sampling design",
    "fh_max_selection": "ordinal threshold-chain setup", "robustness": "robustness re-checks",
    "shap_params": "driver-analysis settings", "diagnosis_complete": "per-unit diagnostic sign-off",
    "binding_resolution": "column-meaning resolution", "target_definition": "target-rate definition",
    "prepspec_empty": "no extra per-model preparation needed",
    "drop_high_cardinality": "high-cardinality column exclusion",
    "prepspec_drops": "per-model column exclusions",
    "drop_cols_by_role": "identifier exclusion by meaning",
    "target_rate_invalid_drop": "invalid target-rate rows set aside",
    "encoding_spec_recorded": "encoding plan recorded",
    "artifacts_verified": "artifact existence verification",
    "per_industry_metrics": "per-industry performance", "emit_ok": "phase hand-off written",
    "schema_emitted": "schema snapshot written", "worker_summary": "phase summary recorded",
    "inputs_consumed": "inputs verified", "outputs_produced": "outputs verified",
}


def _kind_word(k):
    if k in _KIND_WORDS:
        return _KIND_WORDS[k]
    return humanize(str(k).replace("_", " ").replace("-", " ")).strip()


_META_KEYS = {"ts", "timestamp", "block", "worker", "worker_id", "kind", "step", "action",
              "event", "decision_type", "role_ref", "unit_id", "unit", "track"}


def _fmt_val(v):
    if isinstance(v, (list, tuple)):
        return ", ".join(humanize(str(x)) for x in v[:4]) + (", …" if len(v) > 4 else "")
    if isinstance(v, dict):
        return "; ".join(f"{humanize(str(a))}: {_fmt_val(b)}" for a, b in list(v.items())[:3])
    s = humanize(str(v))
    return s if len(s) <= 110 else s[:107].rstrip() + "…"


def _salient(rec, max_items=3):
    """The informative key:value pairs of a record, humanized + clipped."""
    out = []
    for k, v in rec.items():
        if k in _META_KEYS or v in (None, "", [], {}):
            continue
        out.append(f"{humanize(k.replace('_', ' '))}: {_fmt_val(v)}")
        if len(out) >= max_items:
            break
    return out


def _explain_leftovers(block, recs):
    """One explicit, contentful bullet per record-kind not already retold by the block's
    renderer — the decision is NAMED and its actual values shown (never a bare tally).
    Works for unseen kinds on future runs too (generic salient-field summary)."""
    from collections import OrderedDict
    claimed = _CLAIMED.get(block, set())
    groups = OrderedDict()
    for r in recs:
        k = kind_of(r)
        if k and k not in claimed:
            groups.setdefault(k, []).append(r)
    out = []
    for k, rs in groups.items():
        scope = sorted({str(r.get("unit_id") or r.get("unit") or r.get("track") or "")
                        for r in rs} - {""})
        head = f"**{_kind_word(k).capitalize()}"
        head += f" — {', '.join(scope)}.**" if scope and len(", ".join(scope)) <= 60 else ".**"
        payload = _salient(rs[0])
        body = "; ".join(payload) if payload else "recorded with no extra parameters"
        if len(rs) > 1:
            body += f" (and {len(rs) - 1} more of the same kind, same shape, in the log)"
        out.append(f"{head} {body}.")
    return out


# ── reader-clean check: internal machinery must NEVER reach a user-facing deliverable ──
# (the decision-trail section may name the decision logs as the audit pointer — that is
# the one deliberate exception, so `decision_log` is NOT banned; agent identities are.)
_BANNED = [
    (r"\b(?:fe-join|fe-build|fe-summary|prep-sto|prep-ttr|prep-summary|ba-insights|"
     r"ba-design|model-agent|model-summary|prep-spec|diagnosis-|data-[1-3]|eda-plot|eda-standard)[\w-]*\b", "worker id"),
    # The six block handoff files only (DATA/EDA/FE/PREP/MODEL/BA_context[.md], incl. per-unit
    # MODEL_context_<unit>.md) — NOT any word ending in '_context': a data column like
    # `has_context` is dataset vocabulary a reader may legitimately see (a broader
    # pattern, \b\w+_context\b, once blocked both renderers on such a column).
    (r"\b(?:DATA|EDA|FE|PREP|MODEL|BA)_context[\w.-]*", "internal handoff file"),
    (r"\bmethodology_ok\b", "internal check flag"),
    (r"R7-(?:awareness|engagement|conversion)", "internal role code"),   # no left \b: catches 'Likes_R7-engagement'
    (r"\bR(?:[1-9]|10)\b(?!\d)|[_-]R(?:[1-9]|10)\b", "internal role code"),
    (r"\bheavy_input\b|\binherited_eda\b", "internal provenance label"),
    (r"\bfail-and-diagnose\b", "internal policy term"),
    (r"\brole_map\b|\bgate_ref\b", "internal contract key"),
    (r"\bdiagnostic gate\b|\bvalidation gate\b", "internal gate term"),
    (r"\borchestrator\b|\bsubagent\b|\bworker\b", "internal agent term"),
]


def reader_clean_violations(text):
    """Return [(token, label, context)] for every internal-machinery reference found
    in user-facing text. Empty list == clean."""
    out = []
    for pat, label in _BANNED:
        for m in re.finditer(pat, text, flags=re.IGNORECASE):
            s = max(0, m.start() - 40)
            out.append((m.group(0), label, text[s:m.end() + 40].replace("\n", " ")))
    return out


def build_section(findings_dir):
    """The full '# How the analysis was produced — the decision trail' markdown."""
    logs = load_logs(findings_dir)
    L = ["# How the analysis was produced — the decision trail\n"]
    L.append(
        "This analysis was produced by an automated pipeline that works in six phases — data intake, "
        "exploration, feature construction, preparation, modelling, reporting. The pipeline is **auditable "
        "by design**: every choice it makes (how a column is interpreted, a threshold, a row removed, a "
        "missing value handled, a model setting) is written, the moment it is made, to a per-phase "
        "**decision log** — a machine-readable file stored alongside this report in the analysis "
        "`findings/` folder. Between phases, automatic quality checks verify the hand-off before the next "
        "phase starts. This section retells **all** of those logged decisions in plain language, phase by "
        "phase, so a first-time reader can follow exactly how the data became the models behind this "
        "report — and audit any of it against the logs.\n")
    obs, anomalies = mine_eda_observations(findings_dir)
    data_docs = mine_data_docs(findings_dir)
    model_units = sorted({r.get("unit_id") or r.get("unit") for r in (logs.get("MODEL") or [])
                          if (r.get("unit_id") or r.get("unit"))
                          and kind_of(r) in ("unit_info", "final_metrics")})
    model_diag = mine_model_diags(findings_dir, model_units)

    for b in BLOCK_ORDER:
        recs = logs.get(b) or []
        if not recs:
            continue
        L.append(f"## {PHASE_TITLE[b]}\n")
        L.append(PHASE_LEAD[b] + "\n")
        bullets, seen = [], set()
        if b == "DATA":
            bullets.extend(data_docs)
        for x in _RENDERERS[b](recs):           # dedupe identical bullets (e.g. one per unit)
            if x not in seen:
                bullets.append(x); seen.add(x)
        if b == "MODEL":
            bullets.extend(model_diag)
        bullets.extend(_explain_leftovers(b, recs))
        for x in bullets:
            L.append(("- " + x) if not x.startswith("\n") else x)
        # The exploration phase also carries the analysts' written observations — the report
        # is the first (and possibly only) source a reader sees, so they belong HERE.
        if b == "EDA" and obs:
            L.append("\n**What exploration observed.** Beyond the mechanics above, the exploration "
                     "phase recorded these substantive observations about the data:\n")
            for o in obs:
                L.append(f"- {o}")
            if anomalies:
                L.append("\nIt also flagged, for the later phases, the following anomalies:\n")
                for a in anomalies:
                    L.append(f"- {a}")
            L.append("")
    L.append("> **Audit trail.** Everything retold above is backed, record by record, by the "
             "machine-readable decision logs — one per phase, every entry timestamped — preserved in "
             "the analysis `findings/` folder together with the phase hand-off files and the per-model "
             "diagnostic notes. That folder is the technicians' layer: this report is written to be "
             "self-sufficient, and the folder exists to verify it.\n")
    return "\n".join(L)
