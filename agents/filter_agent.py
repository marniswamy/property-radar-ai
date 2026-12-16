"""Filter agent: apply hard rules from configs/criteria.yaml.

Rules fall back to the search values when not set in the filter section.
Amenity rules (parking/garden) only reject when the listing explicitly
states the amenity is absent (False) — unknown (None) is kept, since
scraped cards often omit amenity details.
"""
from __future__ import annotations

import logging

from services.storage import Listing

log = logging.getLogger(__name__)


def _rule(criteria: dict, key: str):
    """Filter value, falling back to the search value."""
    f = criteria.get("filter", {})
    if f.get(key) is not None:
        return f[key]
    return criteria.get("search", {}).get(key)


def passes(listing: Listing, criteria: dict) -> bool:
    price_max = _rule(criteria, "price_max")
    if price_max and listing.price_eur and listing.price_eur > price_max:
        return False
    rooms_min = _rule(criteria, "rooms_min")
    if rooms_min and listing.rooms is not None and listing.rooms < rooms_min:
        return False
    area_min = _rule(criteria, "living_area_min")
    if area_min and listing.area_sqm is not None and listing.area_sqm < area_min:
        return False
    if _rule(criteria, "parking") and listing.parking is False:
        return False
    if _rule(criteria, "garden") and listing.garden is False:
        return False
    commute_max = _rule(criteria, "distance_to_work_max")
    if commute_max and listing.commute_min is not None and listing.commute_min > commute_max:
        return False

    text = f"{listing.title} {listing.location}".lower()
    for kw in criteria.get("filter", {}).get("exclude_keywords", []):
        if kw.lower() in text:
            return False
    for kw in criteria.get("filter", {}).get("must_contain", []):
        if kw.lower() not in text:
            return False
    return True


def run(listings: list[Listing], criteria: dict) -> list[Listing]:
    kept = [l for l in listings if passes(l, criteria)]
    log.info("Filter: %d/%d passed", len(kept), len(listings))
    return kept
