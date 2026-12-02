#!/usr/bin/env python3
"""make_synthetic_data.py — an invented dataset to try the pipeline end to end.

Nothing here comes from real data: creators, brands, captions and numbers are generated
from a fixed seed. The shape follows the input contract the recipe and the scripts expect
(see recipe/wiki/01-methodology/data.methodology.md and fe.methodology.md):

    <workspace>/input/csv/posts.csv                       base table, one row per post
    <workspace>/input/csv/heavy_features/heavy_sto.csv    precomputed text features, Stories
    <workspace>/input/csv/heavy_features/heavy_ttr.csv    precomputed text features, Reels + TikTok
    <workspace>/output/                                   created empty

The engagement and click rates are built from a few post characteristics plus noise
(a face on screen, the hour, emojis, the tone of the caption, a call to action, the
follower count), so the models have real signal to find and the report has drivers
to show. The effects are sector-dependent on purpose.

Usage:
    python examples/make_synthetic_data.py pipeline-data
"""
import argparse
from pathlib import Path

import numpy as np
import pandas as pd

INDUSTRIES = ["Beauty", "Food", "Tech"]
BRANDS_PER_INDUSTRY = 3
CREATORS_PER_INDUSTRY = 8
POSTS_PER_CREATOR = {"Story": 25, "Reel": 20, "TikTok": 20}   # 24 creators -> 1,560 rows

# Caption pieces: (Italian, English, tone in [-1, 1]). The Italian text is the raw caption;
# the English one plays the role of the offline translation found in the heavy files.
OPENERS = [
    ("Adoro questa novità, è davvero fantastica", "I love this new product, it is really fantastic", 0.9),
    ("Finalmente ho provato questo prodotto e sono felicissima", "I finally tried this product and I am so happy", 0.8),
    ("Una scoperta bellissima per la mia routine", "A beautiful discovery for my routine", 0.7),
    ("Ecco cosa ne penso dopo una settimana", "Here is what I think after one week", 0.1),
    ("Vi racconto la mia esperienza", "Let me tell you about my experience", 0.0),
    ("Non ero convinta all'inizio, ma ci sta", "I was not convinced at first, but it is okay", -0.1),
    ("Sinceramente mi aspettavo qualcosa di più", "Honestly I expected something better", -0.5),
    ("Non è per tutti, ve lo dico subito", "It is not for everyone, I tell you right away", -0.3),
]
CTAS = [
    ("Scopri di più con il link in bio", "Find out more with the link in bio"),
    ("Clicca sul link e approfitta dello sconto", "Click the link and get the discount"),
    ("Salva il post e condividilo con un'amica", "Save the post and share it with a friend"),
    ("Usa il mio codice per lo sconto", "Use my code for the discount"),
]
QUESTIONS = [("Voi lo avete già provato?", "Have you already tried it?"),
             ("Cosa ne pensate?", "What do you think?")]
SPONSOR_TAGS = ["#adv", "#ad", "#sponsored", "#partner", "#gifted"]
TOPIC_TAGS = {"Beauty": ["#skincare", "#makeup", "#beauty"], "Food": ["#ricetta", "#foodie", "#cucina"],
              "Tech": ["#tech", "#gadget", "#smartphone"]}
EMOJIS = ["✨", "😍", "🔥", "💛", "👇", "🙌"]
CATEGORIES = ["lifestyle", "beauty", "food", "tech", "fitness", "travel"]   # creator_category
STORY_INTENTS = ["product demo", "unboxing", "tutorial", "behind the scenes"]
NARRATIVE_ARCS = ["problem-solution", "before-after", "list", "storytelling"]


def make(workspace: Path, seed: int = 7):
    rng = np.random.default_rng(seed)
    creators, brands = [], []
    for i, ind in enumerate(INDUSTRIES):
        for b in range(BRANDS_PER_INDUSTRY):
            brands.append({"brand": f"Brand {ind[0]}{b + 1}", "code": f"BR{i * BRANDS_PER_INDUSTRY + b + 1:02d}",
                           "industry": ind})
        for c in range(CREATORS_PER_INDUSTRY):
            n = i * CREATORS_PER_INDUSTRY + c + 1
            creators.append({"name": f"creator_{n:02d}", "code": f"CR{n:02d}", "industry": ind,
                             "gender": rng.choice(["f", "m", "other"], p=[0.6, 0.35, 0.05]),
                             # followers spread over three tiers inside each industry
                             "followers": int(rng.choice([8_000, 40_000, 250_000])[()] * rng.uniform(0.6, 1.6)),
                             "category": rng.choice(CATEGORIES),
                             "skill": rng.normal(0, 0.25)})
    base_rate = {"Beauty": 0.045, "Food": 0.035, "Tech": 0.025}      # likes / reach
    base_click = {"Beauty": 0.012, "Food": 0.008, "Tech": 0.015}     # clicks / reach

    rows, heavy_sto, heavy_ttr = [], [], []
    start = pd.Timestamp("2024-01-01")
    for cr in creators:
        my_brands = [b for b in brands if b["industry"] == cr["industry"]]
        counter = {}
        last_post = None
        posts = []
        for fmt, n in POSTS_PER_CREATOR.items():
            for _ in range(n):
                ts = start + pd.Timedelta(days=int(rng.integers(0, 540)), hours=int(rng.choice(
                    range(24), p=_hour_weights())), minutes=int(rng.integers(0, 60)), seconds=int(rng.integers(0, 60)))
                posts.append((ts, fmt))
        posts.sort()
        for ts, fmt in posts:
            br = my_brands[int(rng.integers(0, len(my_brands)))]
            pair = f"{cr['code']}{br['code']}"
            counter[pair] = counter.get(pair, 0) + 1
            filename = f"{br['code']}_{pair}_{counter[pair]:03d}"
            ind = cr["industry"]
            face = rng.random() < 0.6
            hour = ts.hour
            evening = 18 <= hour <= 22
            opener = OPENERS[int(rng.integers(0, len(OPENERS)))]
            has_cta = rng.random() < 0.45
            cta = CTAS[int(rng.integers(0, len(CTAS)))] if has_cta else None
            has_q = rng.random() < 0.3
            q = QUESTIONS[int(rng.integers(0, len(QUESTIONS)))] if has_q else None
            n_emoji = int(rng.integers(0, 5))
            days_since = 0 if last_post is None else max(0, (ts - last_post).days)
            last_post = ts

            it = [opener[0]] + ([cta[0]] if cta else []) + ([q[0]] if q else [])
            en = [opener[1]] + ([cta[1]] if cta else []) + ([q[1]] if q else [])
            tags = [rng.choice(SPONSOR_TAGS)] + list(rng.choice(TOPIC_TAGS[ind], size=2, replace=False))
            caption_it = ". ".join(it) + " " + "".join(rng.choice(EMOJIS, size=n_emoji)) + " " + " ".join(tags) + f" @{br['brand'].replace(' ', '').lower()}"
            caption_en = ". ".join(en) + "."

            # ── the signal: sector-dependent effects + noise ──
            tone = opener[2]
            eff = (0.35 * face * (1.4 if ind == "Beauty" else 0.6)
                   + 0.25 * evening
                   + 0.08 * n_emoji * (1.5 if ind == "Food" else 0.5)
                   + 0.30 * tone * (1.3 if ind != "Tech" else 0.4)
                   - 0.25 * np.log10(cr["followers"] / 40_000)
                   + cr["skill"] + rng.normal(0, 0.35))
            reach = int(cr["followers"] * rng.uniform(0.08, 0.35) * (0.6 if fmt == "Story" else 1.0)) + 50
            row = {"filename": filename, "creator_name": cr["name"], "creator_gender": cr["gender"],
                   "followers": cr["followers"], "content_type": fmt,
                   "post_datetime": ts.strftime("%Y-%m-%d %H:%M:%S"),
                   "caption": caption_it if fmt != "Story" else np.nan,
                   "reach": reach, "likes": np.nan, "comments": np.nan, "total_clicks": np.nan,
                   "brand_name": br["brand"], "industry": ind,
                   "face_frame_ratio": round(float(rng.uniform(0.2, 0.9)), 3) if face else np.nan,
                   "first_face_position_ratio": round(float(rng.uniform(0, 0.5)), 3) if face else np.nan,
                   "video_duration_sec": round(float(rng.uniform(5, 15) if fmt == "Story" else rng.uniform(10, 75)), 1),
                   "brightness": round(float(rng.uniform(60, 220)), 1),
                   "colorfulness": round(float(rng.uniform(0.1, 0.9)), 3),
                   "contrast_level": round(float(rng.uniform(20, 90)), 1),
                   "edge_density": round(float(rng.uniform(50, 400)), 1),
                   "motion_score": round(float(rng.uniform(0, 1)), 3),
                   "visual_complexity": round(float(rng.uniform(0, 1)), 3)}
            if fmt == "Story":
                click_eff = eff * 0.5 + 0.6 * has_cta * (1.5 if ind == "Tech" else 0.8)
                rate = base_click[ind] * np.exp(click_eff)
                row["total_clicks"] = int(min(reach, rng.binomial(reach, min(rate, 0.5))))
                spoken = rng.random() > 0.2
                heavy_sto.append({"filename": filename,
                                  "transcription": (" ".join(it) if spoken else ""),
                                  "cleaned_transcription_en": (" ".join(en) if spoken else ""),
                                  "days_since_creator_last_post": days_since,
                                  "days_since_brand_last_story": int(rng.integers(0, 30)),
                                  "creator_category": cr["category"],
                                  "story_intent": rng.choice(STORY_INTENTS),
                                  "audio_energy": round(float(rng.uniform(0, 1)), 3)})
            else:
                rate = base_rate[ind] * np.exp(eff + (0.15 if fmt == "TikTok" else 0.0))
                likes = int(min(reach, rng.binomial(reach, min(rate, 0.6))))
                row["likes"] = likes
                row["comments"] = int(rng.binomial(max(likes, 1), 0.03))
                heavy_ttr.append({"filename": filename,
                                  "cleaned_caption_it": ". ".join(it),
                                  "cleaned_caption_en": caption_en,
                                  "transcription": " ".join(it) if rng.random() > 0.3 else "",
                                  "days_since_creator_last_post": days_since,
                                  "days_since_brand_last_post": int(rng.integers(0, 60)),
                                  "creator_category": cr["category"],
                                  "narrative_arc": rng.choice(NARRATIVE_ARCS),
                                  "hook_strength": round(float(np.clip(rng.normal(0.5, 0.2), 0, 1)), 3)})
            rows.append(row)

    csv_dir = workspace / "input" / "csv"
    heavy_dir = csv_dir / "heavy_features"
    heavy_dir.mkdir(parents=True, exist_ok=True)
    (workspace / "output").mkdir(parents=True, exist_ok=True)
    base = pd.DataFrame(rows)
    base.to_csv(csv_dir / "posts.csv", index=False)
    pd.DataFrame(heavy_sto).to_csv(heavy_dir / "heavy_sto.csv", index=False)
    pd.DataFrame(heavy_ttr).to_csv(heavy_dir / "heavy_ttr.csv", index=False)
    return base


def _hour_weights():
    w = np.array([1, 1, 1, 1, 1, 1, 2, 3, 4, 4, 4, 5, 6, 5, 4, 4, 5, 6, 8, 9, 9, 7, 4, 2], dtype=float)
    return w / w.sum()


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("workspace", help="data workspace to create, e.g. pipeline-data")
    ap.add_argument("--seed", type=int, default=7)
    args = ap.parse_args()
    ws = Path(args.workspace)
    if (ws / "input").exists() and any((ws / "input").rglob("*")):
        raise SystemExit(f"{ws}/input already has files: choose an empty workspace")
    base = make(ws, args.seed)
    by = base.groupby(["content_type", "industry"]).size().unstack()
    print(f"{len(base)} posts, {base['creator_name'].nunique()} creators, {base['brand_name'].nunique()} brands -> {ws}")
    print(by.to_string())


if __name__ == "__main__":
    main()
