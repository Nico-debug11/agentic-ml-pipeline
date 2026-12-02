#!/usr/bin/env python3
"""build_fe_track.py — deterministic, full FE feature build for ONE track.

The reproducibility fix for FE. Before this, `fe-build-sto`/`fe-build-ttr` were LLM
workers that AUTHORED `fe_plan.json` and hand-coded the NLP (sentiment, num_words,
emojis, has_transcription, caption text features) — so across runs the feature set,
the `transcription` N threshold, and the pass-through bookkeeping all
drifted. This script removes that freedom: the methodology (fe.methodology §3a-3e)
FIXES the recipe, and this ONE script — run by BOTH builders (parameterized by
`--track`) — implements it end-to-end, deterministically:

  - **Source resolution** by role + heavy contract-name (datetime picked as the R5
    column with the most time-of-day information; creator/brand/caption by canonical
    name with role fallback; heavy text/face columns by literal name).
  - **Data-tuned params are deterministic functions of the data** (so same data ->
    same value, and they reproduce the gate-passing run): `transcription` N =
    round(q25 of positive letter-token counts); `time_slot` cut = conventional 0/7;
    holiday calendar = holidays.Italy(years observed in the data).
  - **Conditional-skip** any feature whose source column is absent (logged, not failed).
  - **Pass-through detection**: a feature column already present from the heavy join
    (story-group ids, `num_words`, `days_since_*`) is NOT rebuilt — it is recorded as
    `heavy_input` and flows downstream untouched.
  - **All NLP is deterministic code here** (TextBlob POS/sentiment, emoji count,
    letter-token word count, regex tag/CTA counts) — nothing is worker-improvised.

Row/R1 preservation is asserted after every step (a builder that drops/dups rows is
a structural break -> fail-and-diagnose). Writes `{stories,reels_tiktok}_built.parquet`
+ `feature_manifest_FE_{sto,ttr}.json` + logs every param/skip/passthrough to the
decision log. The downstream `emit_fe_context.py` derives provenance from the join
report independently; this manifest is a secondary, human-readable record.

Usage:
  python build_fe_track.py --track STO|TT-R --joined <..._joined.parquet> \
      --join-report <findings/join_report_FE_{sto,ttr}.json> \
      --lexicons <fe_lexicons.json> --out <..._built.parquet> \
      --manifest <findings/feature_manifest_FE_{sto,ttr}.json> \
      --decision-log <findings/decision_log_FE.jsonl> [--eda-context <EDA_context.md>]
"""
import argparse
import json
import re
import sys
from datetime import datetime, timezone
from pathlib import Path

try:
    import numpy as np
    import pandas as pd
    import yaml
except ImportError:
    sys.exit("ERROR: pandas/numpy/pyyaml required.")

sys.path.insert(0, str(Path(__file__).resolve().parent))
# Reuse the gate-proven deterministic primitives.
from build_features import (op_temporal, op_time_slot, op_holiday_it, op_rolling_count,
                            op_hashtag_not_in, op_lexicon_regex, op_adjectives, _assert_preserved)

WORD_RE = re.compile(r"[a-zA-ZÀ-ɏ]+")            # letter-only tokens (accents incl.), no digits/punct
MENTION_RE = re.compile(r"@[\w._]+")
HASHTAG_RE = re.compile(r"#\w+")

# Heavy / inline columns matched by FIXED literal name (CLAUDE §10 schema contract).
FACE_COLS = ["first_face_position_ratio", "face_frame_ratio"]
STORY_GROUP_COLS = ["story_group_id", "position_in_group", "n_stories_in_group",
                    "is_first_in_group", "is_last_in_group"]


def log(log_path, track, rec):
    rec = {"ts": datetime.now(timezone.utc).isoformat(), "block": "FE",
           "worker": f"fe-build-{track.lower().replace('-', '')}", **rec}
    with open(log_path, "a") as f:
        f.write(json.dumps(rec, ensure_ascii=False) + "\n")


def word_count(text):
    return len(WORD_RE.findall(str(text))) if isinstance(text, str) else 0


def resolve_datetime_col(df, role_map):
    """Pick the R5 datetime column with the most time-of-day information (so a full
    timestamp like post_creation_datetime wins over a date-only column) — deterministic."""
    cands = [c for c in df.columns
             if (str(role_map.get(c, "")).startswith("R5") and role_map.get(c) != "R5-platform")
             or "datetime" in c.lower() or c.lower() in ("post_creation_date", "date")]
    best, best_score = None, -1
    for c in dict.fromkeys(cands):                  # dedup, preserve order
        dt = pd.to_datetime(df[c], errors="coerce")
        if dt.notna().sum() == 0:
            continue
        score = dt.dt.strftime("%H:%M:%S").nunique()  # distinct times-of-day
        if score > best_score:
            best, best_score = c, score
    return best


def first_present(df, names):
    return next((n for n in names if n in df.columns), None)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--track", required=True, choices=["STO", "TT-R"])
    ap.add_argument("--joined", required=True)
    ap.add_argument("--join-report", required=True)
    ap.add_argument("--lexicons", default=None)
    ap.add_argument("--eda-context", default=None, help="optional, for the inherited role_map")
    ap.add_argument("--out", required=True)
    ap.add_argument("--manifest", required=True)
    ap.add_argument("--decision-log", required=True)
    args = ap.parse_args()

    track = args.track
    log_path = Path(args.decision_log)
    log_path.parent.mkdir(parents=True, exist_ok=True)
    Path(args.out).parent.mkdir(parents=True, exist_ok=True)
    Path(args.manifest).parent.mkdir(parents=True, exist_ok=True)

    df = pd.read_parquet(args.joined)
    report = json.loads(Path(args.join_report).read_text())
    r1 = report.get("r1_col", "filename")
    if r1 not in df.columns:
        sys.exit(f"ERROR (fail-and-diagnose): R1 column '{r1}' not in joined data")
    n0, keys0 = len(df), set(df[r1].dropna().astype(str))
    lex = json.loads(Path(args.lexicons).read_text()) if args.lexicons and Path(args.lexicons).exists() else None

    role_map = {}
    if args.eda_context and Path(args.eda_context).exists():
        try:
            blk = yaml.safe_load(Path(args.eda_context).read_text().split("```yaml", 1)[1].split("```", 1)[0])
            role_map = blk.get("role_map", {}) or {}
        except Exception:
            role_map = {}

    # ── deterministic source resolution ────────────────────────────────────────
    dt_col = resolve_datetime_col(df, role_map)
    creator_col = first_present(df, ["creator_name"]) or next((c for c, r in role_map.items() if r == "R2"), None)
    brand_col = first_present(df, ["brand_name"]) or next((c for c, r in role_map.items() if str(r).startswith("R8")), None)
    caption_col = first_present(df, ["post_caption"]) or next((c for c, r in role_map.items() if r == "R6"), None)
    transcription_col = first_present(df, ["transcription"])
    cleaned_it = first_present(df, ["cleaned_caption_it", "cleaned_transcription_it"])
    cleaned_en_cap = first_present(df, ["cleaned_caption_en"])
    cleaned_en_tr = first_present(df, ["cleaned_transcription_en"])
    face_col = first_present(df, FACE_COLS)
    log(log_path, track, {"step": "binding_resolved", "r1": r1, "datetime": dt_col, "creator": creator_col,
                          "brand": brand_col, "caption": caption_col, "transcription": transcription_col,
                          "cleaned_it": cleaned_it, "cleaned_en_caption": cleaned_en_cap,
                          "cleaned_en_transcription": cleaned_en_tr, "face": face_col})
    if dt_col is None:
        sys.exit("ERROR (fail-and-diagnose): no parseable R5 datetime column resolved")

    manifest = []

    def built(names, op, family, inputs):
        _assert_preserved(df, r1, n0, keys0, f"op {op}")
        for b in names:
            manifest.append({"feature": b, "op": op, "family": family, "inputs": inputs,
                             "status": "ok", "source": "built"})

    def skip(name, reason):
        manifest.append({"feature": name, "status": "skipped", "reason": reason, "source": "built"})
        log(log_path, track, {"step": "conditional_skip", "feature": name, "reason": reason})

    def passthrough(name, note):
        manifest.append({"feature": name, "status": "ok_passthrough", "source": "heavy_input", "note": note})
        log(log_path, track, {"step": "passthrough_from_heavy", "feature": name, "note": note})

    # ── 3b. Temporal (8) + holiday + time_slot ─────────────────────────────────
    names, fam = op_temporal(df, [dt_col], {}, lex); built(names, "temporal", fam, [dt_col])
    names, fam = op_holiday_it(df, [dt_col], {"name": "days_to_holiday"}, lex); built(names, "holiday_it", fam, [dt_col])
    names, fam = op_time_slot(df, [dt_col], {"night_start": 0, "morning_start": 7}, lex)
    built(names, "time_slot", fam, [dt_col])
    log(log_path, track, {"step": "param_tuned", "feature": "time_slot", "night_start": 0, "morning_start": 7,
                          "note": "conventional cut (fe.methodology §3b); deterministic"})

    # ── 3a. Generic flags ──────────────────────────────────────────────────────
    dt = pd.to_datetime(df[dt_col], errors="coerce")
    # is_holiday / is_working_hours (Italian calendar regenerated for the data's years)
    import holidays as _hol
    years = sorted({int(y) for y in dt.dt.year.dropna().unique()})
    hol = set(pd.to_datetime(sorted(_hol.Italy(years=years).keys())).date)
    df["is_holiday"] = ((dt.dt.dayofweek >= 5) | (dt.dt.normalize().dt.date.isin(hol))).astype("Int64")
    built(["is_holiday"], "flag", "flag", [dt_col]);
    log(log_path, track, {"step": "param_tuned", "feature": "is_holiday", "holiday_years": years, "n_holidays": len(hol)})
    df["is_working_hours"] = (((dt.dt.hour >= 9) & (dt.dt.hour < 18)) & (df["is_holiday"] == 0)).astype("Int64")
    built(["is_working_hours"], "flag", "flag", [dt_col, "is_holiday"])

    # has_human_face — inline R9 face ratios (literal name); conditional on R9 presence
    if face_col is not None:
        df["has_human_face"] = df[face_col].notna().astype("Int64")
        built(["has_human_face"], "flag", "flag", [face_col])
    else:
        skip("has_human_face", "inline R9 face ratios absent on this deploy")

    # has_transcription — word-count >= N (N = deterministic q25 of positive letter-token counts)
    if transcription_col is not None:
        wc = df[transcription_col].map(word_count)
        positive = wc[wc > 0]
        N = max(1, int(round(float(positive.quantile(0.25))))) if len(positive) else 1
        df["has_transcription"] = (wc >= N).astype("Int64")
        built(["has_transcription"], "word_count_flag", "flag", [transcription_col])
        log(log_path, track, {"step": "param_tuned", "feature": "has_transcription", "param": "N", "value": N,
                              "rule": "round(q25 of positive letter-token counts)",
                              "rows_with_transcription": int((df['has_transcription'] == 1).sum())})
    else:
        wc, N = None, None
        skip("has_transcription", "transcription column absent on this deploy")

    # ── 3b rolling counts (creator + brand) ─────────────────────────────────────
    if creator_col is not None:
        names, fam = op_rolling_count(df, [creator_col, dt_col], {"days": 30, "name": "creator_posts_last_30d"}, lex)
        built(names, "rolling_count", fam, [creator_col, dt_col])
    else:
        skip("creator_posts_last_30d", "R2 creator column absent")
    brand_feat = "brand_stories_last_30d" if track == "STO" else "brand_posts_last_30d"
    if brand_col is not None:
        names, fam = op_rolling_count(df, [brand_col, dt_col], {"days": 30, "name": brand_feat}, lex)
        built(names, "rolling_count", fam, [brand_col, dt_col])
    else:
        skip(brand_feat, "R8 brand column absent")

    if track == "STO":
        # ── 3c. Story-group (5): pass-through if the heavy file precomputed them, else build core
        if all(c in df.columns for c in STORY_GROUP_COLS):
            for c in STORY_GROUP_COLS:
                passthrough(c, "precomputed offline in heavy-feature file (deterministic core not re-run)")
        else:
            _build_story_group_core(df, r1, creator_col, brand_col, dt_col, manifest, log_path, track)

        # ── 3d. Text — STO (from transcription) ─────────────────────────────────
        # num_words: pass-through if heavy provided it, else build (letter-token count, 0 if no transcription)
        if "num_words" in df.columns:
            passthrough("num_words", "precomputed in heavy-feature file (letter-token count of transcription)")
        elif transcription_col is not None:
            # pd.Series, not the bare ndarray: numpy has no "Int64" dtype (pandas nullable integer)
            df["num_words"] = pd.Series(np.where(df["has_transcription"] == 1, wc, 0), index=df.index).astype("Int64")
            built(["num_words"], "word_count", "text", [transcription_col])
        else:
            skip("num_words", "transcription column absent")
        if transcription_col is not None:
            df["has_question"] = df[transcription_col].map(lambda s: int(str(s).count("?") > 0) if isinstance(s, str) else 0).astype("Int64")
            built(["has_question"], "question", "text", [transcription_col])
        else:
            skip("has_question", "transcription column absent")
        # mood/personal from cleaned_transcription_en (sentiment) — conditional on its presence
        _sentiment(df, cleaned_en_tr, manifest, log_path, track, built, skip)
    else:
        # ── 3e. Text — TT-R (from R6 caption / cleaned variants) ─────────────────
        if caption_col is not None:
            df["length"] = df[caption_col].map(lambda s: len(s) if isinstance(s, str) else 0).astype("Int64")
            built(["length"], "text_length", "text", [caption_col])
            df["n_of_unique_tags"] = df[caption_col].map(
                lambda s: len(set(MENTION_RE.findall(s.lower()))) if isinstance(s, str) else 0).astype("Int64")
            built(["n_of_unique_tags"], "unique_tags", "text", [caption_col])
            df["n_of_emojis"] = df[caption_col].map(_emoji_count).astype("Int64")
            built(["n_of_emojis"], "emoji_count", "text", [caption_col])
            names, fam = op_hashtag_not_in(df, [caption_col], {"lexicon": "sponsored_tags", "name": "n_of_not_adv_hashtags"}, lex)
            built(names, "hashtag_not_in", fam, [caption_col])
        else:
            for n in ["length", "n_of_unique_tags", "n_of_emojis", "n_of_not_adv_hashtags"]:
                skip(n, "R6 caption column absent")
        # CTA + question_count from cleaned_caption_it (lexicon = recipe verbatim)
        if cleaned_it is not None:
            names, fam = op_lexicon_regex(df, [cleaned_it], {"lexicon": "cta_keywords_it", "name": "cta_count"}, lex)
            built(names, "lexicon_regex", fam, [cleaned_it])
            df["has_cta_in_caption"] = (df["cta_count"] > 0).astype("Int64")
            built(["has_cta_in_caption"], "flag", "text", ["cta_count"])
            df["question_count"] = df[cleaned_it].map(lambda s: str(s).count("?") if isinstance(s, str) else 0).astype("Int64")
            built(["question_count"], "question", "text", [cleaned_it])
        else:
            for n in ["cta_count", "has_cta_in_caption", "question_count"]:
                skip(n, "cleaned_caption_it absent on this deploy")
        # adjectives + sentiment from cleaned_caption_en
        if cleaned_en_cap is not None:
            names, fam = op_adjectives(df, [cleaned_en_cap], {}, lex)
            built(names, "adjectives", fam, [cleaned_en_cap])
            _sentiment(df, cleaned_en_cap, manifest, log_path, track, built, skip)
        else:
            for n in ["adj_count", "superlative_count", "adj_density", "mood_score", "personal_score"]:
                skip(n, "cleaned_caption_en absent on this deploy")

    # ── write ───────────────────────────────────────────────────────────────────
    _assert_preserved(df, r1, n0, keys0, "final")
    df.to_parquet(args.out, index=False)
    Path(args.manifest).write_text(json.dumps(manifest, indent=2, ensure_ascii=False))
    n_built = sum(1 for m in manifest if m.get("status") == "ok")
    n_pt = sum(1 for m in manifest if m.get("status") == "ok_passthrough")
    n_sk = sum(1 for m in manifest if m.get("status") == "skipped")
    log(log_path, track, {"step": "build_summary", "out": args.out, "rows": len(df), "total_columns": df.shape[1],
                          "fe_built_count": n_built, "passthrough_count": n_pt, "skipped_count": n_sk,
                          "skipped_features": [m["feature"] for m in manifest if m.get("status") == "skipped"]})
    print(f"FE build {track}: {n_built} built / {n_pt} pass-through / {n_sk} skipped; "
          f"rows preserved at {len(df)} -> {args.out}")


def _emoji_count(s):
    if not isinstance(s, str):
        return 0
    try:
        import emoji
        return emoji.emoji_count(s)
    except Exception:
        # deterministic fallback: count chars in the common emoji unicode blocks
        return sum(1 for ch in s if ord(ch) >= 0x1F000 or 0x2600 <= ord(ch) <= 0x27BF)


def _sentiment(df, en_col, manifest, log_path, track, built, skip):
    """mood_score = TextBlob.sentiment.polarity, personal_score = .subjectivity on the
    provided EN text; empty -> 0.0. Conditional-skip if the EN source is absent."""
    if en_col is None:
        skip("mood_score", "cleaned EN text source absent on this deploy")
        skip("personal_score", "cleaned EN text source absent on this deploy")
        return
    from textblob import TextBlob

    def pol(s):
        return float(TextBlob(s).sentiment.polarity) if isinstance(s, str) and s.strip() else 0.0

    def subj(s):
        return float(TextBlob(s).sentiment.subjectivity) if isinstance(s, str) and s.strip() else 0.0

    df["mood_score"] = df[en_col].map(pol).astype(float)
    df["personal_score"] = df[en_col].map(subj).astype(float)
    built(["mood_score", "personal_score"], "sentiment", "text", [en_col])


def _build_story_group_core(df, r1, creator_col, brand_col, dt_col, manifest, log_path, track):
    """Deterministic story-group core (fe.methodology §3c): group by creator (R2) + brand
    (R8) + filename A_B prefix, ordered by time. The semantic refinement phase is NOT run
    here (best-effort, optional). Used only when the heavy file did NOT precompute them."""
    n0, keys0 = len(df), set(df[r1].dropna().astype(str))   # taken BEFORE the build, for the check below
    pref = df[r1].astype(str).str.split("_").str[:2].str.join("_")
    key = (df[creator_col].astype(str) if creator_col else "") + "|" + \
          (df[brand_col].astype(str) if brand_col else "") + "|" + pref
    t = pd.to_datetime(df[dt_col], errors="coerce")
    order = pd.DataFrame({"k": key, "t": t, "_i": range(len(df))})
    gid = key.astype("category").cat.codes.astype("int64")
    df["story_group_id"] = gid
    df["n_stories_in_group"] = key.map(key.value_counts()).astype("Int64")
    pos = order.sort_values(["k", "t"]).groupby("k").cumcount() + 1
    pos = pos.reindex(order.index)
    df["position_in_group"] = pos.astype("Int64")
    df["is_first_in_group"] = (df["position_in_group"] == 1).astype("Int64")
    df["is_last_in_group"] = (df["position_in_group"] == df["n_stories_in_group"]).astype("Int64")
    _assert_preserved(df, r1, n0, keys0, "story_group_core")
    for c in STORY_GROUP_COLS:
        manifest.append({"feature": c, "op": "story_group_core", "family": "story-group",
                         "status": "ok", "source": "built"})
    log(log_path, track, {"step": "param_tuned", "feature": "story_group(core)",
                          "note": "deterministic core (filename A_B + R2 + R8 + time order); semantic phase skipped"})


if __name__ == "__main__":
    main()
