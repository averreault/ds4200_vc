"""Load, clean and harmonize the two venture-capital datasets.

Both eras are mapped onto the same industry groups, funding-stage buckets and
country codes so they can be compared side by side.

* Era 1 ("2005–2014"): Crunchbase 2015 export, every startup that raised money.
* Era 2 ("2021–2025"): AI startup funding sample, every company is an AI startup.
"""
from pathlib import Path
import re

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
OLD_PATH = ROOT / "data" / "crunchbase_rounds_2015.csv"
NEW_PATH = ROOT / "data" / "ai_startup_funding_sample.csv"

ERA_OLD, ERA_NEW = "2005–2014", "2021–2025"
ERAS = [ERA_OLD, ERA_NEW]
ERA_LABELS = {ERA_OLD: "2005–2014 · all startups (Crunchbase)",
              ERA_NEW: "2021–2025 · AI startups"}

# ---- Inflation: convert every amount to constant 2025 US dollars -----------
# BLS CPI-U, all items, U.S. city average, not seasonally adjusted (series CUUR0000SA0),
# annual average = mean of the two published half-year averages
# (2025's October value was never published, so its annual figure uses the half-year averages).
CPI_U = {2005: 195.3, 2006: 201.6, 2007: 207.343, 2008: 215.303, 2009: 214.537, 2010: 218.056,
         2011: 224.939, 2012: 229.594, 2013: 232.957, 2014: 236.736,
         2021: 270.970, 2022: 292.655, 2023: 304.702, 2024: 313.689, 2025: 322.115}
BASE_YEAR = 2025

MEGA_ROUND_USD = 1e9
MIN_VALID_AMOUNT = 10_000
MAX_VALID_AMOUNT = 1e10   # e.g. Freescale's $17.6B 2006 buyout is not a venture round

# --------------------------------------------------------------------------
# Industry groups. Colours follow a fixed categorical order (validated for
# colour-vision deficiency on adjacent pairs); "Other" is a neutral grey.
# --------------------------------------------------------------------------
GROUP_ORDER = [
    "Core AI & Deep Tech",
    "Enterprise Software",
    "Healthcare & Biotech",
    "Fintech",
    "Consumer & Retail",
    "Climate & Energy",
    "Other",
]
GROUP_COLORS = ["#257de0", "#f47230", "#00b894", "#f2a600",
                "#ee7fac", "#008a17", "#9a9a9a"]

STAGE_ORDER = ["Pre-seed / Seed / Angel", "Series A", "Series B", "Series C",
               "Series D+", "Growth / PE", "Unlabeled"]

# ---- Era 2: the dataset's own sector field -> group -----------------------
NEW_SECTOR_GROUPS = {
    "Core AI & Deep Tech": ["High Tech", "AI-native", "Semiconductors",
                            "Internet of Things - Industry Applications",
                            "Trending Themes In Chatbots",
                            "Trending Themes In Data Center Infrastructure"],
    "Enterprise Software": ["Enterprise Applications", "Enterprise Infrastructure",
                            "Business Services", "Vertical SAAS",
                            "Trending Themes In Marketing Tech",
                            "Trending Themes In Scm Software",
                            "Trending Themes In Grc Software",
                            "Trending Themes In Legal Tech"],
    "Healthcare & Biotech": ["Healthtech", "Healthcare", "Life Sciences"],
    "Fintech": ["Fintech", "Financial Services", "Insurtech", "Investment Industry",
                "Unbundling of Bank", "Blockchain Technology"],
    "Consumer & Retail": ["Consumer", "Retail", "Consumer Goods", "Media & Entertainment",
                          "Gaming", "Edtech", "Education", "Mobile",
                          "Travel and Hospitality Tech", "Travel and Hospitality",
                          "Trending Themes In Gaming", "Trending Themes In Online Travel",
                          "Trending Themes In Media and Entertainment Tech"],
    "Climate & Energy": ["Energy Tech", "Energy", "Environment Tech", "Environment"],
}
NEW_SECTOR_TO_GROUP = {s: g for g, ss in NEW_SECTOR_GROUPS.items() for s in ss}
NEW_EXCLUDED_STAGES = {"Debt", "Venture debt", "Grant", "Crowdfunding"}  # not equity VC

# ---- Era 1: Crunchbase categories -> group, by keyword --------------------
# A company can list many categories. It is assigned ONE group using the
# priority below: specific domains (health, finance, climate) win over core
# tech, which wins over generic software / consumer labels. This keeps one
# group per round so stacked totals never double count.
OLD_RULES = [  # (group, regex) in priority order
    ("Healthcare & Biotech", r"health|medic|biotech|pharma|life science|diagnost|hospital(?!ity)|"
                             r"therapeut|genetic|bioinformatic|dental|clinic|doctor|nursing"),
    ("Fintech", r"fintech|financ|payment|bank|bitcoin|lending|insurance|accounting|credit|"
                r"trading|invest|crowdfunding|p2p money|venture capital|wealth"),
    ("Climate & Energy", r"clean ?tech|clean energy|energy|solar|renewable|wind|batter|"
                         r"electric vehicle|green|environment|recycl|water|sustainab|fuel|"
                         r"oil (and|&) gas|carbon"),
    ("Core AI & Deep Tech", r"artificial intelligence|machine learning|natural language|"
                            r"computer vision|robot|semiconductor|hardware|nanotech|"
                            r"3d|drone|sensor|internet of things|augmented reality|"
                            r"virtual reality|quantum|electronics|speech recognition|"
                            r"image recognition|predictive analytics|deep learning"),
    ("Enterprise Software", r"enterprise|saas|cloud|crm|business intelligence|analytics|"
                            r"big data|security|b2b|advertis|marketing|sales|human resources|"
                            r"recruit|legal|logistic|developer|database|it management|"
                            r"infrastructure|collaboration|project management|"
                            r"business services|consulting|email|hosting"),
    ("Consumer & Retail", r"e-commerce|ecommerce|retail|consumer|mobile|social|game|gaming|"
                          r"media|video|music|education|fashion|food|restaurant|travel|"
                          r"apps|curated web|entertainment|sport|fitness|lifestyle|"
                          r"messaging|photo|news|publishing|shopping|hospitality|events|"
                          r"dating|kids|pets|beauty|internet|web"),
    ("Enterprise Software", r"software"),  # generic "Software" is a last resort
]


def _old_category_group(cat):
    c = cat.lower()
    for priority, (group, pattern) in enumerate(OLD_RULES):
        if re.search(pattern, c):
            return priority, group
    return len(OLD_RULES), "Other"


def _assign_old_group(category_list, cat_lookup, cat_freq):
    """Return (group, subcategory) for a pipe-separated Crunchbase category list."""
    if pd.isna(category_list):
        return "Other", "Uncategorized"
    cats = [c for c in str(category_list).split("|") if c]
    # best = lowest priority number; ties go to the more common category
    best = min(cats, key=lambda c: (cat_lookup[c][0], -cat_freq.get(c, 0)))
    return cat_lookup[best][1], best


def _old_stage(row):
    t, code = row["funding_round_type"], row["funding_round_code"]
    if t in ("seed", "angel"):
        return "Pre-seed / Seed / Angel"
    if t == "private_equity":
        return "Growth / PE"
    if t == "venture" and isinstance(code, str):
        return {"A": "Series A", "B": "Series B", "C": "Series C"}.get(code, "Series D+")
    return "Unlabeled"


def _new_stage(s):
    if s in ("Pre-seed", "Seed", "Angel"):
        return "Pre-seed / Seed / Angel"
    if s in ("Series A", "Pre-Series A"):
        return "Series A"
    if s in ("Series B", "Pre-Series B"):
        return "Series B"
    if s == "Series C":
        return "Series C"
    if re.fullmatch(r"Series [D-Z]", str(s)):
        return "Series D+"
    if s in ("Growth / PE", "Strategic"):
        return "Growth / PE"
    return "Unlabeled"


# ---- Countries -> ISO numeric (matches the world-110m TopoJSON ids) --------
_NAME_FIXES = {"England, United Kingdom": "United Kingdom", "South Korea": "Korea, Republic of",
               "Russia": "Russian Federation", "Taiwan": "Taiwan, Province of China",
               "Vietnam": "Viet Nam", "Czech Republic": "Czechia", "Iran": "Iran, Islamic Republic of",
               "Turkey": "Türkiye", "Tanzania": "Tanzania, United Republic of",
               "Venezuela": "Venezuela, Bolivarian Republic of", "Moldova": "Moldova, Republic of",
               "Bolivia": "Bolivia, Plurinational State of", "Ivory Coast": "Côte d'Ivoire",
               "United States (Usa)": "United States", "Can": "Canada", "Ger": "Germany"}


def _country_tables():
    import pycountry
    by_a3 = {c.alpha_3: (int(c.numeric), getattr(c, "common_name", c.name)) for c in pycountry.countries}
    by_name = {}
    for c in pycountry.countries:
        for n in {c.name, getattr(c, "common_name", c.name), getattr(c, "official_name", c.name)}:
            by_name[n] = (int(c.numeric), getattr(c, "common_name", c.name))
    # Crunchbase uses a few non-standard codes
    by_a3["ROM"] = by_a3["ROU"]
    by_a3["TAN"] = by_a3["TZA"]
    return by_a3, by_name


def _short_country(name):
    return {"United States": "United States", "United Kingdom": "United Kingdom",
            "Korea, Republic of": "South Korea", "Russian Federation": "Russia",
            "Taiwan, Province of China": "Taiwan", "Iran, Islamic Republic of": "Iran"}.get(name, name)


# --------------------------------------------------------------------------
def load_old(year_min=2005, year_max=2014):
    raw = pd.read_csv(OLD_PATH)
    df = raw[raw["funding_round_type"].isin(
        ["venture", "seed", "angel", "private_equity", "undisclosed", "convertible_note"])].copy()
    df = df.drop_duplicates(subset=["funding_round_permalink"])
    # the same round is sometimes entered twice under different ids
    df = df.drop_duplicates(subset=["company_permalink", "funded_at", "funding_round_type",
                                    "funding_round_code", "raised_amount_usd"])
    df["date"] = pd.to_datetime(df["funded_at"], errors="coerce")
    df = df.dropna(subset=["date"])
    df["year"] = df["date"].dt.year
    df = df[df["year"].between(year_min, year_max)].copy()

    cats = df["company_category_list"].dropna().str.split("|").explode()
    cat_freq = cats.value_counts().to_dict()
    cat_lookup = {c: _old_category_group(c) for c in cat_freq}
    gs = df["company_category_list"].apply(lambda s: _assign_old_group(s, cat_lookup, cat_freq))
    df["industry"] = [g for g, _ in gs]
    df["subsector"] = [s for _, s in gs]

    by_a3, _ = _country_tables()
    df["country_id"] = df["company_country_code"].map(lambda a: by_a3.get(a, (np.nan, None))[0])
    df["country"] = df["company_country_code"].map(lambda a: _short_country(by_a3.get(a, (None, a))[1]) if isinstance(a, str) else None)

    df["stage"] = df.apply(_old_stage, axis=1)
    out = pd.DataFrame({
        "era": ERA_OLD, "year": df["year"], "company": df["company_name"],
        "industry": df["industry"], "subsector": df["subsector"],
        "country": df["country"], "country_id": df["country_id"],
        "stage": df["stage"], "amount_usd": pd.to_numeric(df["raised_amount_usd"], errors="coerce"),
    })
    return _finish(out), len(raw), raw.shape[1]


def load_new(include_partial_2026=False):
    raw = pd.read_csv(NEW_PATH)
    df = raw.drop_duplicates(subset=["company_name", "announced_date", "stage", "amount_usd"]).copy()
    df["date"] = pd.to_datetime(df["announced_date"], errors="coerce")
    df["year"] = df["date"].dt.year
    if not include_partial_2026:
        df = df[df["year"] < 2026]
    df = df[~df["stage"].isin(NEW_EXCLUDED_STAGES)].copy()

    df["sector"] = df["sector"].fillna("Unknown")
    _, by_name = _country_tables()
    names = df["country"].replace(_NAME_FIXES)
    df["country_id"] = names.map(lambda n: by_name.get(n, (np.nan, None))[0])
    df["country_clean"] = names.map(lambda n: _short_country(by_name.get(n, (None, n))[1]) if isinstance(n, str) else None)

    out = pd.DataFrame({
        "era": ERA_NEW, "year": df["year"], "company": df["company_name"],
        "industry": df["sector"].map(NEW_SECTOR_TO_GROUP).fillna("Other"),
        "subsector": df["sector"].str.replace("Trending Themes In ", "", regex=False),
        "country": df["country_clean"], "country_id": df["country_id"],
        "stage": df["stage"].map(_new_stage), "amount_usd": pd.to_numeric(df["amount_usd"], errors="coerce"),
    })
    return _finish(out), len(raw), raw.shape[1]


def _finish(df):
    df = df[~(df["amount_usd"] >= MAX_VALID_AMOUNT)].copy()
    df.loc[df["amount_usd"] < MIN_VALID_AMOUNT, "amount_usd"] = np.nan
    df["has_amount"] = df["amount_usd"].notna()
    # thresholds and the mega-round flag use the amount as announced (nominal)
    df["is_mega"] = df["amount_usd"] >= MEGA_ROUND_USD
    df["year"] = df["year"].astype(int)
    df["amount_nominal_usd"] = df["amount_usd"]
    df["amount_usd"] = df["amount_usd"] * df["year"].map(lambda y: CPI_U[BASE_YEAR] / CPI_U[y])
    return df.reset_index(drop=True)


def load_all():
    old, old_raw_n, old_cols = load_old()
    new, new_raw_n, new_cols = load_new()
    meta = {"old_raw": old_raw_n, "old_cols": old_cols, "new_raw": new_raw_n, "new_cols": new_cols}
    return pd.concat([old, new], ignore_index=True), meta
