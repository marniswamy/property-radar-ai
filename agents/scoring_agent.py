"""Scoring agent: heuristic score, optionally refined by GPT.

Uses OPENAI_API_KEY if set; otherwise falls back to the heuristic.
"""
from __future__ import annotations

import json
import logging
import os
from pathlib import Path

from services.storage import Listing

log = logging.getLogger(__name__)
PROMPT_PATH = Path("prompts/property_scoring.txt")


def heuristic_score(listing: Listing, criteria: dict) -> tuple[float, str]:
    s = criteria.get("search", {})
    w = criteria.get("scoring", {}).get("weights", {})
    max_price = s.get("price_max") or 1
    min_rooms = s.get("rooms_min") or 1
    min_area = s.get("living_area_min") or 1
    commute_max = s.get("distance_to_work_max") or 60

    # Price vs budget: 1.0 at <=70% of max, 0 at max (rentals cluster near budget).
    price_score = max(0.0, min(1.0, (max_price - (listing.price_eur or max_price)) / (0.3 * max_price)))
    rooms_score = min(1.0, (listing.rooms or 0) / (min_rooms * 1.5))
    # Area: 1.0 at 1.5x the minimum (or 90m2 when no minimum is set).
    area_ref = (min_area * 1.5) if min_area else 90
    area_score = min(1.0, (listing.area_sqm or 0) / area_ref)
    ppsqm = (listing.price_eur / listing.area_sqm) if listing.area_sqm else None
    # Rent: ~20 EUR/m2 is expensive; buy: ~6000 EUR/m2. Pick by budget size.
    ppsqm_ref = 20 if max_price <= 5000 else 6000
    ppsqm_score = max(0.0, 1 - (ppsqm or ppsqm_ref) / ppsqm_ref)
    parking_score = 1.0 if listing.parking else 0.0
    garden_score = 1.0 if listing.garden else 0.0
    commute_score = max(0.0, 1 - (listing.commute_min or commute_max) / commute_max)

    total = (
        price_score * w.get("price", 0.35)
        + rooms_score * w.get("rooms", 0.15)
        + area_score * w.get("area", 0.15)
        + ppsqm_score * w.get("price_per_sqm", 0.15)
        + parking_score * w.get("parking", 0.05)
        + garden_score * w.get("garden", 0.05)
        + commute_score * w.get("commute", 0.10)
    )
    score = round(total * 100, 1)
    parts = []
    if listing.price_eur:
        parts.append(f"€{listing.price_eur:,.0f} for {listing.area_sqm or '?'}m² ({ppsqm:,.0f}€/m²)")
    if listing.rooms:
        parts.append(f"{listing.rooms} rooms")
    if listing.parking:
        parts.append("parking")
    if listing.garden:
        parts.append("garden")
    if listing.commute_min is not None:
        parts.append(f"{listing.commute_min:.0f} min commute")
    return score, ", ".join(parts) or "Limited data"


def ai_score(listing: Listing, criteria: dict) -> tuple[float, str] | None:
    api_key = os.getenv("OPENAI_API_KEY")
    if not api_key:
        return None
    try:
        from openai import OpenAI

        template = PROMPT_PATH.read_text(encoding="utf-8")
        prompt = template.format(
            criteria=json.dumps(criteria.get("search", {}), ensure_ascii=False),
            listing=json.dumps(listing.to_dict(), ensure_ascii=False),
        )
        client = OpenAI(api_key=api_key)
        resp = client.chat.completions.create(
            model=os.getenv("OPENAI_MODEL", "gpt-4o-mini"),
            messages=[{"role": "user", "content": prompt}],
            temperature=0,
        )
        data = json.loads(resp.choices[0].message.content)
        return float(data["score"]), str(data.get("reason", ""))
    except Exception as exc:
        log.warning("AI scoring failed, using heuristic: %s", exc)
        return None


def run(listings: list[Listing], criteria: dict) -> list[Listing]:
    min_score = criteria.get("scoring", {}).get("min_score", 50)
    scored = []
    for listing in listings:
        result = ai_score(listing, criteria) or heuristic_score(listing, criteria)
        listing.score, listing.reason = result
        if listing.score >= min_score:
            scored.append(listing)
    scored.sort(key=lambda l: l.score or 0, reverse=True)
    log.info("Scoring: %d/%d above min_score=%s", len(scored), len(listings), min_score)
    return scored
