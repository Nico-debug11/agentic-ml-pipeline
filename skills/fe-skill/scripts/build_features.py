#!/usr/bin/env python3
"""build_features.py — deterministic, row-/R1-preserving light-feature primitives.

A TOOLKIT, driven by a plan. WHICH features to build is decided by
fe.methodology.md — this script ships row-preserving primitives, it does NOT
invent feature families. Every primitive asserts the R1 key and row count are
unchanged (a builder that drops/duplicates rows is a structural break ->
fail-and-diagnose). Each built feature is tagged in the manifest with its
`source` (built) and family for the FE_context emitter.

Primitives (plan "op"):
  temporal       cols=[date_col]                         -> hour_of_day, day_of_week, month, quarter,
                                                            week_of_year, is_weekend  (family: temporal)
  holiday_it     cols=[date_col] params={name?}          -> days_to_holiday (Italian calendar, regenerated
                                                            for the dataset's years)  (family: temporal)
  time_slot      cols=[date_col] params={night_start,morning_start} -> time_slot      (family: temporal)
  flag           cols=[col] params={op,value,name,family?}-> a logged binary flag      (family: flag)
  rolling_count  cols=[group_col,date_col] params={days,name} -> backward-looking count in (t-days, t)
                                                            (family: rolling; causal, no leakage)
  group_agg      cols=[group_col,value_col] params={agg,name} -> transform aggregate   (family: story-group)
  lexicon_regex  cols=[text_col] params={lexicon,name}    -> regex-pattern hit count (e.g. cta_keywords_it)
  hashtag_not_in cols=[text_col] params={lexicon,name}    -> count of '#\\w+' tags NOT in a set (sponsored_tags)
  adjectives     cols=[en_text_col]                       -> adj_count, superlative_count, adj_density
                                                            (TextBlob Penn-Treebank POS on the EN text)  (family: text)

Deterministic POS counts (the `adjectives` op above, via TextBlob) ARE primitives —
they are reproducible given the same text. Heavier NLP (TextBlob sentiment
polarity/subjectivity, emoji and word counts) is not a primitive here: build_fe_track.py,
which the standard FE build runs, computes it deterministically.

Usage:
  python build_features.py --data <..._joined.parquet> --plan fe_plan.json \
      --r1-col <R1-name> [--lexicons fe_lexicons.json] \
      --out <..._built.parquet> --manifest feature_manifest_FE_<track>.json
"""
import argparse
import json
import re
import sys
from pathlib import Path

try:
    import pandas as pd
    import numpy as np
except ImportError:
    sys.exit("ERROR: pandas/numpy required.")


def _assert_preserved(df, r1, n0, keys0, where):
    if len(df) != n0:
        sys.exit(f"ERROR (fail-and-diagnose): {where} changed row count {n0}->{len(df)}")
    if set(df[r1].dropna().astype(str)) != keys0:
        sys.exit(f"ERROR (fail-and-diagnose): {where} altered the R1 key set")


def op_temporal(df, cols, params, lex):
    dt = pd.to_datetime(df[cols[0]], errors="coerce")
    df["hour_of_day"] = dt.dt.hour
    df["day_of_week"] = dt.dt.dayofweek
    df["month"] = dt.dt.month
    df["quarter"] = dt.dt.quarter
    df["week_of_year"] = dt.dt.isocalendar().week.astype("Int64")
    df["is_weekend"] = (dt.dt.dayofweek >= 5).astype("Int64")
    return ["hour_of_day", "day_of_week", "month", "quarter", "week_of_year", "is_weekend"], "temporal"


def op_time_slot(df, cols, params, lex):
    dt = pd.to_datetime(df[cols[0]], errors="coerce")
    ns, ms = int(params.get("night_start", 0)), int(params.get("morning_start", 7))
    h = dt.dt.hour
    def slot(x):
        if pd.isna(x): return None
        x = int(x)
        if ns <= x < ms: return "night"
        if ms <= x < 13: return "morning"
        if 13 <= x < 18: return "afternoon"
        return "evening"
    df["time_slot"] = h.map(slot)
    return ["time_slot"], "temporal"


def op_holiday_it(df, cols, params, lex):
    import holidays
    dt = pd.to_datetime(df[cols[0]], errors="coerce")
    years = sorted({int(y) for y in dt.dt.year.dropna().unique()})
    if not years:
        sys.exit(f"ERROR (fail-and-diagnose): no parseable years in '{cols[0]}'")
    hol = pd.to_datetime(sorted(holidays.Italy(years=years).keys()))
    d = dt.dt.normalize()
    name = params.get("name", "days_to_holiday")
    df[name] = d.map(lambda x: int(min(abs((hol - x).days)) ) if pd.notna(x) and len(hol) else np.nan)
    return [name], "temporal"


def op_flag(df, cols, params, lex):
    c = cols[0]; name = params.get("name", f"{c}_flag"); op = params.get("op", "notna"); v = params.get("value")
    s = df[c]
    if op == "notna": df[name] = s.notna().astype("Int64")
    elif op == "gt": df[name] = (pd.to_numeric(s, errors="coerce") > v).astype("Int64")
    elif op == "lt": df[name] = (pd.to_numeric(s, errors="coerce") < v).astype("Int64")
    elif op == "eq": df[name] = (s == v).astype("Int64")
    elif op == "contains": df[name] = s.astype(str).str.contains(str(v), case=False, na=False).astype("Int64")
    else: sys.exit(f"ERROR: unknown flag op '{op}'")
    return [name], params.get("family", "flag")


def op_rolling_count(df, cols, params, lex):
    group_col, date_col = cols[0], cols[1]
    days = int(params.get("days", 30)); name = params["name"]
    t = pd.to_datetime(df[date_col], errors="coerce")
    tmp = pd.DataFrame({"g": df[group_col].astype(str), "t": t, "_i": range(len(df))})
    counts = np.zeros(len(df), dtype="int64")
    for g, sub in tmp.dropna(subset=["t"]).groupby("g"):
        s = sub.sort_values("t")
        times = s["t"].values
        for k, (idx, ti) in enumerate(zip(s["_i"].values, times)):
            lo = ti - np.timedelta64(days, "D")
            counts[idx] = int(((times[:k] > lo) & (times[:k] < ti)).sum())  # backward-looking, strict
    df[name] = counts
    return [name], "rolling"


def op_group_agg(df, cols, params, lex):
    g, v = cols[0], cols[1]; agg = params.get("agg", "mean"); name = params.get("name", f"{v}_{agg}_by_{g}")
    df[name] = df.groupby(g)[v].transform(agg)
    return [name], params.get("family", "story-group")


def op_lexicon_regex(df, cols, params, lex):
    c = cols[0]; lx = params["lexicon"]; name = params.get("name", f"{c}_{lx}_hits")
    if not lex or lx not in lex:
        sys.exit(f"ERROR (fail-and-diagnose): lexicon '{lx}' not loaded (run load_lexicons.py)")
    pat = re.compile("|".join(lex[lx]), flags=re.IGNORECASE)
    df[name] = df[c].astype(str).map(lambda s: len(pat.findall(s))).astype("Int64")
    return [name], "text"


def op_hashtag_not_in(df, cols, params, lex):
    c = cols[0]; lx = params["lexicon"]; name = params.get("name", "n_of_not_adv_hashtags")
    if not lex or lx not in lex:
        sys.exit(f"ERROR (fail-and-diagnose): lexicon '{lx}' not loaded")
    block = {t.lower() for t in lex[lx]}
    def cnt(s):
        tags = re.findall(r"#\w+", str(s).lower())
        return len([t for t in tags if t not in block])
    df[name] = df[c].map(cnt).astype("Int64")
    return [name], "text"


def op_adjectives(df, cols, params, lex):
    """Adjective features from a (translated EN) text column via TextBlob POS-tagging
    (fe.methodology §3e; faithful to the original NLP notebook). Penn-Treebank tags:
      adj_count          = # tags starting 'JJ'  (JJ / JJR / JJS)
      superlative_count  = # tags == 'JJS'
      adj_density        = adj_count / total_words,  total_words = len(TextBlob(text).words)
    Empty / non-text / 0-words → 0, 0, 0.0. TextBlob is deterministic (nltk
    averaged_perceptron_tagger); the EN translation is provided upstream (heavy input)."""
    from textblob import TextBlob
    c = cols[0]
    def feats(text):
        if not isinstance(text, str) or text.strip() == "":
            return (0, 0, 0.0)
        blob = TextBlob(text)
        total = len(blob.words)
        if total == 0:
            return (0, 0, 0.0)
        tags = blob.tags
        adj = sum(1 for _w, t in tags if t.startswith("JJ"))
        sup = sum(1 for _w, t in tags if t == "JJS")
        return (adj, sup, adj / total)
    res = list(df[c].map(feats))
    df["adj_count"] = pd.Series([r[0] for r in res], index=df.index).astype("Int64")
    df["superlative_count"] = pd.Series([r[1] for r in res], index=df.index).astype("Int64")
    df["adj_density"] = pd.Series([r[2] for r in res], index=df.index).astype(float)
    return ["adj_count", "superlative_count", "adj_density"], "text"


OPS = {"temporal": op_temporal, "time_slot": op_time_slot, "holiday_it": op_holiday_it,
       "flag": op_flag, "rolling_count": op_rolling_count, "group_agg": op_group_agg,
       "lexicon_regex": op_lexicon_regex, "hashtag_not_in": op_hashtag_not_in,
       "adjectives": op_adjectives}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", required=True)
    ap.add_argument("--plan", required=True)
    ap.add_argument("--r1-col", required=True)
    ap.add_argument("--lexicons", default=None)
    ap.add_argument("--out", required=True)
    ap.add_argument("--manifest", required=True)
    args = ap.parse_args()

    Path(args.out).parent.mkdir(parents=True, exist_ok=True)
    Path(args.manifest).parent.mkdir(parents=True, exist_ok=True)
    df = pd.read_parquet(args.data) if Path(args.data).suffix.lower() in {".parquet", ".pq"} \
        else pd.read_csv(args.data, low_memory=False)
    r1 = args.r1_col
    if r1 not in df.columns:
        sys.exit(f"ERROR (fail-and-diagnose): R1 column '{r1}' not in data")
    n0, keys0 = len(df), set(df[r1].dropna().astype(str))
    plan = json.loads(Path(args.plan).read_text())
    lex = json.loads(Path(args.lexicons).read_text()) if args.lexicons and Path(args.lexicons).exists() else None

    manifest = []
    for step in plan:
        op = step["op"]
        if op not in OPS:
            sys.exit(f"ERROR: unknown op '{op}'")
        cols = step.get("cols", [])
        missing = [c for c in cols if c not in df.columns]
        if missing:  # source column absent on this deploy -> conditional-skip + log
            manifest.append({"op": op, "cols": cols, "status": "skipped",
                             "reason": f"input columns absent: {missing}", "source": "built"})
            continue
        built, family = OPS[op](df, cols, step.get("params", {}), lex)
        _assert_preserved(df, r1, n0, keys0, f"op {op}")
        for b in built:
            manifest.append({"feature": b, "op": op, "family": family, "inputs": cols,
                             "status": "ok", "source": "built"})

    df.to_parquet(args.out, index=False)
    Path(args.manifest).write_text(json.dumps(manifest, indent=2, ensure_ascii=False))
    ok = sum(1 for m in manifest if m["status"] == "ok")
    print(f"Built {ok} features; rows preserved at {n0} -> {args.out}")
    for m in manifest:
        if m["status"] != "ok":
            print(f"  ! {m['op']} {m.get('cols')}: {m['reason']}")


if __name__ == "__main__":
    main()
