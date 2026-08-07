"""Logique de detection des 'pepites' : mots-cles + decote vs prix de reference."""
from __future__ import annotations

import unicodedata
from dataclasses import dataclass

from ebay_bot.ebay_client import Listing


def _normalize(text: str) -> str:
    text = text.lower()
    text = unicodedata.normalize("NFKD", text)
    return "".join(c for c in text if not unicodedata.combining(c))


@dataclass
class Match:
    listing: Listing
    matched_keywords: list[str]
    discount_pct: float | None


def evaluate(
    listing: Listing,
    include_keywords: list[str],
    exclude_keywords: list[str],
    reference_price: float | None,
    min_discount_pct: float,
) -> Match | None:
    haystack = _normalize(f"{listing.title} {listing.short_description}")

    for excluded in exclude_keywords:
        if _normalize(excluded) in haystack:
            return None

    matched = [kw for kw in include_keywords if _normalize(kw) in haystack]

    discount_pct = None
    if reference_price and reference_price > 0:
        discount_pct = round((reference_price - listing.price) / reference_price * 100, 1)

    is_deal_by_discount = discount_pct is not None and discount_pct >= min_discount_pct
    is_deal_by_keyword = len(matched) > 0

    if not (is_deal_by_keyword or is_deal_by_discount):
        return None

    return Match(listing=listing, matched_keywords=matched, discount_pct=discount_pct)
