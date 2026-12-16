"""Search agent: fetch listings from ImmobilienScout24."""
from __future__ import annotations

import logging

from services import immobilienscout
from services.storage import Listing

log = logging.getLogger(__name__)


async def run(criteria: dict, demo: bool = False) -> list[Listing]:
    if demo or criteria.get("demo_mode"):
        log.info("Demo mode: using sample listings")
        return immobilienscout.demo_listings()
    listings = await immobilienscout.fetch_listings(criteria)
    log.info("Found %d listings", len(listings))
    return listings
