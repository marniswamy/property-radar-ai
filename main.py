"""Property Radar AI — daily house search pipeline.

Usage:
  python main.py            # live search (Playwright)
  python main.py --demo     # offline sample data
"""
from __future__ import annotations

import argparse
import asyncio
import logging
import sys
from pathlib import Path

import yaml

sys.path.insert(0, str(Path(__file__).parent))

from agents import email_agent, filter_agent, scoring_agent, search_agent
from services.storage import Storage

logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
log = logging.getLogger("main")


def load_criteria(path: str = "configs/criteria.yaml") -> dict:
    return yaml.safe_load(Path(path).read_text(encoding="utf-8"))


async def run_pipeline(criteria: dict, demo: bool = False) -> dict:
    storage = Storage()
    try:
        found = await search_agent.run(criteria, demo=demo)
        filtered = filter_agent.run(found, criteria)
        scored = scoring_agent.run(filtered, criteria)

        new_listings = []
        for listing in scored:
            if storage.is_new(listing):
                new_listings.append(listing)
            storage.save(listing)

        emailed = email_agent.run(new_listings, criteria)
        summary = {
            "found": len(found),
            "filtered": len(filtered),
            "scored": len(scored),
            "new": len(new_listings),
            "emailed": emailed,
            "db_total": storage.count(),
        }
        log.info("Summary: %s", summary)
        return summary
    finally:
        storage.close()


def main() -> None:
    parser = argparse.ArgumentParser(description="Property Radar AI")
    parser.add_argument("--demo", action="store_true", help="Use sample data, no browser")
    parser.add_argument("--config", default="configs/criteria.yaml")
    args = parser.parse_args()
    criteria = load_criteria(args.config)
    asyncio.run(run_pipeline(criteria, demo=args.demo))


if __name__ == "__main__":
    main()
