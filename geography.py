"""Geographic breakdown of the portfolio (by country and by region).

An "MSCI World" ETF is not a country: it's ~71% US equities, ~5% Japanese, etc.
Tagging each line with a single label would hide the very thing this chart is
for — the real country concentration. So every fund is exploded into per-country
weights (`INDEX_PROFILES`), while individual stocks are placed via their ISIN
(the first two letters are the country of issue).

How a fund is recognised, in order:
1. its ISIN is in `ISIN_PROFILES` (derived from ticker_map.py) → exact profile;
2. otherwise, keywords in the name ("World", "S&P 500", "Emerging"…);
3. otherwise, if the ISIN looks like a stock → country from the ISIN code;
4. otherwise → "Unallocated" (never invented).

Index weights are APPROXIMATE and frozen (public order-of-magnitude figures,
worth refreshing ~once a year). They are meant to show an exposure, not to do
accounting to the cent.
"""
import pandas as pd

from ticker_map import ISIN_TO_TICKER

UNALLOCATED = "Unallocated"
COMMODITY = "Gold / commodity"
TAIL = "Other countries"          # regroupement d'affichage (petits pays)
# Reliquats internes aux indices : étiquetés par zone pour rester rattachables
# à une région (un « Autres » unique rendrait l'agrégation régionale fausse).
OTHER_DEV = "Other developed"
OTHER_EM = "Other emerging"
OTHER_EUR = "Other Europe"

# ─── Index profiles: {country: weight %} ─────────────────────────────
# Détaillés jusqu'aux petits poids pour que le reliquat reste marginal.
INDEX_PROFILES = {
    # MSCI World = DEVELOPED markets only (no emerging)
    "world_dev": {
        "United States": 71.0, "Japan": 5.5, "United Kingdom": 3.7,
        "Canada": 3.2, "France": 2.8, "Switzerland": 2.4, "Germany": 2.4,
        "Australia": 1.8, "Netherlands": 1.3, "Sweden": 0.9, "Denmark": 0.9,
        "Italy": 0.8, "Spain": 0.7, "Hong Kong": 0.5, "Singapore": 0.4,
        "Finland": 0.3, "Belgium": 0.3, "Norway": 0.2, "Israel": 0.2,
        "Ireland": 0.2, OTHER_DEV: 0.5,
    },
    # FTSE All-World / ACWI = developed + emerging
    "world_all": {
        "United States": 63.0, "Japan": 5.2, "United Kingdom": 3.4,
        "Canada": 2.9, "France": 2.5, "Switzerland": 2.2, "Germany": 2.2,
        "Australia": 1.6, "Netherlands": 1.2, "Sweden": 0.8, "Denmark": 0.8,
        "Italy": 0.7, "Spain": 0.6, "Hong Kong": 0.5, "Singapore": 0.3,
        "Finland": 0.3, "Belgium": 0.3, "Ireland": 0.2, "Israel": 0.2,
        "Norway": 0.2, "China": 3.3, "India": 2.0, "Taiwan": 2.0,
        "South Korea": 1.2, "Brazil": 0.5, "Saudi Arabia": 0.4,
        "South Africa": 0.3, "Mexico": 0.2, OTHER_DEV: 0.5, OTHER_EM: 0.5,
    },
    "usa": {"United States": 100.0},
    # STOXX Europe 600 / MSCI Europe
    "europe": {
        "United Kingdom": 22.0, "France": 16.0, "Switzerland": 15.0,
        "Germany": 14.0, "Netherlands": 7.0, "Sweden": 5.0, "Italy": 4.0,
        "Spain": 4.0, "Denmark": 4.0, "Finland": 1.5, "Belgium": 1.5,
        "Norway": 1.5, "Ireland": 1.0, "Austria": 0.5, "Portugal": 0.5,
        "Poland": 0.5, OTHER_EUR: 2.0,
    },
    # Eurozone only (no UK/Switzerland)
    "eurozone": {
        "France": 30.0, "Germany": 26.0, "Netherlands": 13.0, "Italy": 8.0,
        "Spain": 8.0, "Ireland": 4.0, "Belgium": 3.0, "Finland": 3.0,
        "Austria": 1.0, "Portugal": 1.0, OTHER_EUR: 3.0,
    },
    "emerging": {
        "China": 27.0, "India": 18.0, "Taiwan": 18.0, "South Korea": 11.0,
        "Brazil": 4.5, "Saudi Arabia": 4.0, "South Africa": 3.0,
        "Mexico": 2.0, "Indonesia": 2.0, "Malaysia": 1.5, "Thailand": 1.5,
        "United Arab Emirates": 1.5, "Poland": 1.0, "Turkey": 0.8,
        "Qatar": 0.8, "Greece": 0.5, "Philippines": 0.5, "Chile": 0.5,
        "Hungary": 0.4, OTHER_EM: 1.5,
    },
    "japan": {"Japan": 100.0},
    "china": {"China": 100.0},
    "commodity": {COMMODITY: 100.0},
    # Bonds: we keep the issuer's country/zone
    "bond_us": {"United States": 100.0},
    "bond_eur": {
        "France": 25.0, "Germany": 22.0, "Netherlands": 12.0, "Italy": 10.0,
        "Spain": 9.0, "Belgium": 5.0, "Austria": 4.0, "Ireland": 3.0,
        "Finland": 3.0, OTHER_EUR: 7.0,
    },
    "bond_uk": {"United Kingdom": 100.0},
}

# ─── ISIN → profile (covers the ETFs listed in ticker_map.py) ────────
_BY_PROFILE = {
    "world_dev": [
        "IE00B4L5Y983", "LU1781541179", "IE00BJ0KDQ92", "LU2572257124",
        "IE00B0M62Q58", "IE00BFY0GT14", "FR0010315770", "LU0392494562",
        "IE000BI8OT95",
        # Factor / sector funds built on the World universe
        "IE00BL25JP72", "IE00BP3QZ825", "IE00BL25JN58", "IE00BL25JM42",
        "IE00BYTRRD19", "IE00BFYN8Y92", "IE000U58J0M1", "IE00B1XNHC34",
        "LU1437016972",
    ],
    "world_all": ["IE00BK5BQT80", "IE00B3RBWM25"],
    "usa": [
        "IE00B5BMR087", "IE00BFMXXD54", "IE0031442068", "IE00B3XXRP09",
        "LU0496786574", "IE000XZSV718", "LU1681048804",
        "IE00B53SZB19", "IE00BFMNHK08", "LU1681038243",
    ],
    "europe": [
        "LU0908500753", "DE0002635307", "LU0378434582", "IE00B4K48X80",
        "LU1681042609", "IE00BFNM3D14", "LU0846194776",
    ],
    "emerging": [
        "LU1681045370", "IE00BKM4GZ66", "IE00B4L5YC18", "LU0635178014",
        "IE00BZ163L38",
    ],
    "commodity": [
        "IE00B4ND3602", "JE00B1VS3770", "DE000A0S9GB0", "JE00B588CD74",
        "IE00B579F325",
    ],
    "bond_us": ["IE00BYXYYK40", "LU1681046691"],
    "bond_eur": ["IE00B1FZSC47", "LU0290355717", "IE00B3F81R35", "LU1437016204"],
    "bond_uk": ["IE0032895942"],
}
ISIN_PROFILES = {isin: prof for prof, isins in _BY_PROFILE.items() for isin in isins}

# ─── Name fallback: (keywords, profile) — order = priority ───────────
# "All-World" BEFORE "World": otherwise an All-World fund would be read as a
# developed-only World and we'd lose its ~10% emerging sleeve.
_NAME_RULES = [
    (("all-world", "all world", "acwi"), "world_all"),
    (("emerging", "émergent", "emergents", " em ", "msci em"), "emerging"),
    (("s&p 500", "s&p500", "sp500", "nasdaq", "russell", "usa", "us equity",
      "united states"), "usa"),
    (("eurostoxx", "euro stoxx 50", "msci emu", "eurozone"), "eurozone"),
    (("europe", "stoxx", "euro "), "europe"),
    (("japan", "japon", "topix", "nikkei"), "japan"),
    (("china", "chine", "csi 300", "hang seng"), "china"),
    (("gold", "or physique", "silver", "argent", "commodity", "platinum"), "commodity"),
    (("treasury", "us govt", "us aggregate"), "bond_us"),
    (("gilt",), "bond_uk"),
    (("bond", "oblig", "aggregate", "corp"), "bond_eur"),
    (("world", "monde", "global", "développé", "developed"), "world_dev"),
]

# A fund is recognised by these markers (otherwise we assume a stock)
_FUND_MARKERS = ("msci", "ftse", "stoxx", "s&p", "index", "ucits", "etf",
                 "(acc)", "(dist)", "nasdaq", "bloomberg", "solactive",
                 "physical", "treasury", "bond")

# ISIN 2-letter prefix → country. Offshore codes (IE, LU, JE…) are fund
# domiciles, NOT an exposure, so they are excluded on purpose.
_ISIN_COUNTRY = {
    "US": "United States", "CA": "Canada", "GB": "United Kingdom",
    "FR": "France", "DE": "Germany", "NL": "Netherlands", "CH": "Switzerland",
    "IT": "Italy", "ES": "Spain", "DK": "Denmark", "SE": "Sweden",
    "FI": "Finland", "NO": "Norway", "BE": "Belgium", "AT": "Austria",
    "PT": "Portugal", "JP": "Japan", "CN": "China", "HK": "Hong Kong",
    "TW": "Taiwan", "KR": "South Korea", "IN": "India", "AU": "Australia",
    "BR": "Brazil", "MX": "Mexico", "ZA": "South Africa", "SG": "Singapore",
    "IL": "Israel", "KY": "Cayman Islands", "BM": "Bermuda",
}
_FUND_DOMICILES = {"IE", "LU", "JE", "GG", "IM"}

# ─── Country → region ────────────────────────────────────────────────
# South Korea sits in Emerging markets (MSCI classification — and it is where
# the emerging profile puts it); Israel is developed but neither Europe nor
# Asia-Pacific, so it lands in "Other developed".
_REGIONS = {
    "North America": {"United States", "Canada"},
    "Europe": {"United Kingdom", "France", "Germany", "Switzerland",
               "Netherlands", "Italy", "Spain", "Denmark", "Sweden", "Finland",
               "Norway", "Belgium", "Austria", "Portugal", "Ireland", OTHER_EUR},
    "Developed Asia-Pacific": {"Japan", "Australia", "Hong Kong", "Singapore",
                               "New Zealand"},
    "Emerging markets": {"China", "India", "Taiwan", "South Korea", "Brazil",
                         "Saudi Arabia", "South Africa", "Mexico", "Indonesia",
                         "Malaysia", "Thailand", "United Arab Emirates",
                         "Poland", "Turkey", "Qatar", "Greece", "Philippines",
                         "Chile", "Hungary", "Cayman Islands", "Bermuda",
                         OTHER_EM},
    "Other developed": {"Israel", OTHER_DEV},
}
_COUNTRY_TO_REGION = {c: r for r, cs in _REGIONS.items() for c in cs}


def _profile_for(name, isin):
    """Geographic profile of a line, or None if it can't be identified."""
    if isin and isin in ISIN_PROFILES:
        return ISIN_PROFILES[isin]

    label = (name or "").lower()
    looks_like_fund = any(m in label for m in _FUND_MARKERS)
    if looks_like_fund:
        for keywords, profile in _NAME_RULES:
            if any(k in label for k in keywords):
                return profile

    # Individual stock: country comes from the ISIN (skipping fund domiciles)
    if isin and len(isin) >= 2:
        prefix = isin[:2].upper()
        if prefix not in _FUND_DOMICILES and prefix in _ISIN_COUNTRY:
            return {"__country__": _ISIN_COUNTRY[prefix]}

    return None


def _country_exposure(holdings):
    """Full per-country exposure in €, WITHOUT any display truncation.

    Kept separate so region aggregation always works on the complete
    breakdown: collapsing small countries first would strip India, Taiwan &
    co. into a generic bucket and understate the emerging-markets region.
    """
    exposure, unknown = {}, []
    if holdings is None or holdings.empty or "value_eur" not in holdings.columns:
        return exposure, unknown

    for _, row in holdings.iterrows():
        value = row.get("value_eur")
        if pd.isna(value) or value <= 0:
            continue

        profile = _profile_for(row.get("name"), row.get("isin"))
        if profile is None:
            exposure[UNALLOCATED] = exposure.get(UNALLOCATED, 0.0) + float(value)
            unknown.append(row.get("name"))
            continue

        if "__country__" in profile:          # individual stock
            country = profile["__country__"]
            exposure[country] = exposure.get(country, 0.0) + float(value)
            continue

        weights = INDEX_PROFILES[profile]     # fund: explode into countries
        total_w = sum(weights.values())
        for country, w in weights.items():
            exposure[country] = exposure.get(country, 0.0) + float(value) * w / total_w

    return exposure, unknown


def _as_frame(mapping, label_col):
    df = (pd.DataFrame(sorted(mapping.items()), columns=[label_col, "value_eur"])
          .sort_values("value_eur", ascending=False).reset_index(drop=True))
    total = df["value_eur"].sum()
    df["weight"] = df["value_eur"] / total * 100 if total else 0.0
    return df


def compute_geo_allocation(holdings, top_n=8):
    """Per-country exposure (€ and %), ready to plot.

    Small countries are merged into "Other countries" to keep the donut
    readable. Returns (DataFrame [country, value_eur, weight], infos).
    """
    exposure, unknown = _country_exposure(holdings)
    if not exposure:
        return pd.DataFrame(columns=["country", "value_eur", "weight"]), {}

    df = _as_frame(exposure, "country")

    # Collapse the tail. Special buckets stay visible and are never merged.
    special = {TAIL, UNALLOCATED, COMMODITY}
    main = df[~df["country"].isin(special)]
    if len(main) > top_n:
        keep = main.head(top_n)
        tail_value = main.iloc[top_n:]["value_eur"].sum()
        rest = df[df["country"].isin(special)]
        df = pd.concat([keep, rest], ignore_index=True)
        if tail_value > 0:
            df.loc[len(df)] = [TAIL, tail_value, 0.0]
        total = df["value_eur"].sum()
        df["weight"] = df["value_eur"] / total * 100 if total else 0.0
        df = df.sort_values("value_eur", ascending=False).reset_index(drop=True)

    infos = {
        "unallocated_names": [n for n in unknown if n],
        "unallocated_value": float(exposure.get(UNALLOCATED, 0.0)),
        "total": float(sum(exposure.values())),
    }
    return df, infos


def compute_region_allocation(holdings):
    """Exposure aggregated into broad regions.

    Takes `holdings` (not the truncated country table) so that every country
    keeps its region — see `_country_exposure`.
    """
    exposure, _ = _country_exposure(holdings)
    if not exposure:
        return pd.DataFrame(columns=["region", "value_eur", "weight"])

    rows = {}
    for country, value in exposure.items():
        if country in (UNALLOCATED, COMMODITY):
            region = country
        else:
            region = _COUNTRY_TO_REGION.get(country, "Other developed")
        rows[region] = rows.get(region, 0.0) + float(value)

    return _as_frame(rows, "region")


if __name__ == "__main__":
    # Table sanity check (no network needed)
    for profile, weights in INDEX_PROFILES.items():
        total = sum(weights.values())
        flag = "" if abs(total - 100) < 0.01 else f"  ⚠ sums to {total}"
        print(f"  {profile:12s} {len(weights):2d} entries{flag}")

    missing = {c for w in INDEX_PROFILES.values() for c in w
               if c not in _COUNTRY_TO_REGION and c != COMMODITY}
    print(f"\n{len(ISIN_PROFILES)} fund ISINs covered out of {len(ISIN_TO_TICKER)}")
    print("countries without a region:", missing or "none ✓")
