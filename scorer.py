"""Scoring engine: rank properties by renovation investment potential."""

import re
import pandas as pd

RENOVATION_KEYWORDS = [
    "modernisation", "modernization", "refurbishment", "updating",
    "project", "potential", "dated", "original features", "in need of",
    "tenant vacating", "chain free", "below market", "guide price",
    "auction", "probate", "investor", "development", "opportunity",
    "requires updating", "scope", "improve", "renovation", "doer upper",
    "cosmetic", "structural",
]

EPC_SCORES = {"G": 33, "F": 28, "E": 23, "D": 18, "C": 10, "B": 4, "A": 0}


def score_price_vs_median(price, median_price):
    """Score 0-33 based on how far below median the price sits."""
    if not median_price or not price or median_price == 0:
        return 16  # neutral
    gap = (median_price - price) / median_price
    # 33 pts at 20%+ below median, 0 pts at or above median
    score = min(33, max(0, gap / 0.20 * 33))
    return round(score)


def score_epc(epc_rating):
    """Score 0-33 based on EPC rating. Lower rating = more renovation upside."""
    if not epc_rating:
        return 16  # neutral
    return EPC_SCORES.get(epc_rating.upper(), 16)


def score_keywords(description):
    """Score 0-34 based on renovation keyword matches in description. Returns (score, matched_keywords)."""
    if not description:
        return 0, []
    desc_lower = description.lower()
    matched = [kw for kw in RENOVATION_KEYWORDS if kw in desc_lower]
    score = min(34, round(len(matched) / 4 * 34))
    return score, matched


def rank_all(listings_df):
    """Score and rank all listings. Returns DataFrame sorted by total score."""
    if listings_df.empty:
        return listings_df

    df = listings_df.copy()

    # Calculate median price per postcode for comparables
    postcode_medians = df.groupby("postcode")["price"].median()

    # Score each listing
    scores = []
    for _, row in df.iterrows():
        median = postcode_medians.get(row["postcode"], df["price"].median())
        price_score = score_price_vs_median(row["price"], median)
        epc_score = score_epc(row.get("epc_rating"))
        keyword_score, matched_keywords = score_keywords(row.get("description", ""))

        rationale = _build_rationale(
            row, price_score, epc_score, keyword_score, matched_keywords, median
        )

        scores.append({
            "score_price": price_score,
            "score_epc": epc_score,
            "score_keywords": keyword_score,
            "score_total": price_score + epc_score + keyword_score,
            "rationale": rationale,
        })

    score_df = pd.DataFrame(scores)
    df = pd.concat([df.reset_index(drop=True), score_df], axis=1)
    df = df.sort_values("score_total", ascending=False).reset_index(drop=True)

    return df


def _build_rationale(row, price_score, epc_score, keyword_score, matched_keywords, median):
    """Build a human-readable rationale explaining the score."""
    lines = []
    price = row.get("price", 0)
    epc = row.get("epc_rating", "")

    # Price rationale
    if median and price and median > 0:
        gap_pct = (median - price) / median * 100
        if gap_pct > 0:
            lines.append(
                f"**Price ({price_score}/33):** £{price:,.0f} is {gap_pct:.0f}% below "
                f"the £{median:,.0f} median for {row.get('postcode', 'this area')}."
            )
        else:
            lines.append(
                f"**Price ({price_score}/33):** £{price:,.0f} is at or above "
                f"the £{median:,.0f} median for {row.get('postcode', 'this area')}."
            )
    else:
        lines.append(f"**Price ({price_score}/33):** No comparable data available.")

    # EPC rationale
    if epc:
        if epc.upper() in ("D", "E", "F", "G"):
            lines.append(
                f"**EPC ({epc_score}/33):** Rated {epc} — poor energy efficiency "
                f"suggests renovation upside. Upgrading to C or above would add value "
                f"and meet rental minimum standards."
            )
        elif epc.upper() == "C":
            lines.append(
                f"**EPC ({epc_score}/33):** Rated {epc} — moderate efficiency. "
                f"Some improvement possible but less renovation headroom."
            )
        else:
            lines.append(
                f"**EPC ({epc_score}/33):** Rated {epc} — already efficient. "
                f"Limited renovation upside from energy improvements."
            )
    else:
        lines.append(f"**EPC ({epc_score}/33):** No EPC data available.")

    # Keyword rationale
    if matched_keywords:
        lines.append(
            f"**Keywords ({keyword_score}/34):** Description mentions: "
            f"{', '.join(matched_keywords)}."
        )
    else:
        lines.append(
            f"**Keywords ({keyword_score}/34):** No renovation keywords found in description."
        )

    total = price_score + epc_score + keyword_score
    lines.append(f"**Total: {total}/100**")

    return "\n\n".join(lines)
