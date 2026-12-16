"""ImmobilienScout24 search via Playwright.

Note: ImmobilienScout24 uses bot detection and may require login.
If scraping is blocked, the agent logs a warning and returns [] —
the pipeline still runs (filter/score/email on whatever was found).
Use --demo for offline testing with sample data.
"""
from __future__ import annotations

import logging
import re
from urllib.parse import quote, urlencode

from services.storage import Listing

log = logging.getLogger(__name__)

BASE_URL = "https://www.immobilienscout24.de"

# Keyword hints used to detect amenities in listing text
PARKING_KEYWORDS = ["stellplatz", "garage", "carport", "tiefgarage", "parkplatz", "parking"]
GARDEN_KEYWORDS = ["garten", "garden", "terrasse", "terrace", "hof", "grundstück"]


def _locations(criteria: dict) -> list[str]:
    s = criteria.get("search", {})
    locs = s.get("locations") or []
    if isinstance(locs, str):
        locs = [locs]
    if not locs and s.get("location"):
        locs = [s["location"]]
    return locs or [""]


def build_search_urls(criteria: dict) -> list[str]:
    """One URL per location (or a single unscoped URL).

    Uses the /Suche/de/{zip}/{type}-{offer} path format, e.g.:
    /Suche/de/60326/wohnung-mieten?numberofrooms=3.0-&price=-1600.0&livingspace=70.0-
    """
    s = criteria.get("search", {})
    types = s.get("property_type") or ["house"]
    if isinstance(types, str):
        types = [types]
    offer = "mieten" if s.get("offer_type", "buy") == "rent" else "kaufen"
    urls = []
    for location in _locations(criteria):
        for ptype in types:
            slug = "wohnung" if ptype == "apartment" else "haus"
            params = {
                "numberofrooms": f"{s['rooms_min']}.0-" if s.get("rooms_min") else "",
                "price": f"-{s['price_max']}.0" if s.get("price_max") else "",
                "livingspace": f"{s['living_area_min']}.0-" if s.get("living_area_min") else "",
                "pricetype": "calculatedtotalrent" if offer == "mieten" else "",
                "enteredFrom": "result_list",
                "sorting": "DATE",
            }
            params = {k: v for k, v in params.items() if v != ""}
            if location:
                path = f"/Suche/de/{quote(location)}/{slug}-{offer}"
            else:
                path = f"/Suche/de/{slug}-{offer}"
            urls.append(f"{BASE_URL}{path}?{urlencode(params)}")
    return urls


def build_search_url(criteria: dict) -> str:
    """Backwards-compatible single URL (first location)."""
    return build_search_urls(criteria)[0]


def demo_listings() -> list[Listing]:
    """Sample data for offline runs / tests (Frankfurt rental apartments)."""
    return [
        Listing(
            title="Bright 3-room apartment near park",
            price_eur=1450,
            location="60326 Frankfurt am Main, Bahnhofsviertel",
            rooms=3,
            area_sqm=85,
            url="https://www.immobilienscout24.de/demo/1",
            parking=True,
            garden=False,
            commute_min=20,
        ),
        Listing(
            title="Modern 3-room flat with balcony",
            price_eur=1550,
            location="60326 Frankfurt am Main, Bahnhofsviertel",
            rooms=3,
            area_sqm=78,
            url="https://www.immobilienscout24.de/demo/2",
            parking=False,
            garden=False,
            commute_min=15,
        ),
        Listing(
            title="Expensive 2-room studio",
            price_eur=1800,
            location="60326 Frankfurt am Main, Bahnhofsviertel",
            rooms=2,
            area_sqm=55,
            url="https://www.immobilienscout24.de/demo/3",
            parking=False,
            garden=False,
            commute_min=10,
        ),
    ]


def _parse_price(text: str) -> float | None:
    m = re.search(r"([\d\.\s]+)\s*€", text)
    if not m:
        return None
    try:
        return float(m.group(1).replace(".", "").replace(" ", ""))
    except ValueError:
        return None


def _detect_amenities(text: str) -> tuple[bool | None, bool | None, float | None]:
    """Best-effort extraction of parking/garden/commute from card text."""
    low = text.lower()
    parking = any(k in low for k in PARKING_KEYWORDS) or None
    garden = any(k in low for k in GARDEN_KEYWORDS) or None
    commute = None
    m = re.search(r"(\d+)\s*(?:min|Min\.?)\s*(?:zum|bis|to|from)", text)
    if m:
        commute = float(m.group(1))
    return parking, garden, commute


async def _scrape_url(page, url: str, max_results: int) -> list[Listing]:
    log.info("Searching %s", url)
    await page.goto(url, wait_until="domcontentloaded", timeout=30000)
    for sel in ["button:has-text('Alle akzeptieren')", "button:has-text('Accept all')"]:
        try:
            await page.click(sel, timeout=2000)
            break
        except Exception:
            pass
    listings: list[Listing] = []
    cards = await page.query_selector_all(
        "[data-testid='card'], .result-list__listing, article"
    )
    for card in cards[:max_results]:
        try:
            title_el = await card.query_selector("[data-testid='title'], h2, h3")
            title = (await title_el.inner_text()).strip() if title_el else "Untitled"
            price_el = await card.query_selector(
                "[data-testid='price'], .result-list-entry__primary-criterion"
            )
            price_text = (await price_el.inner_text()) if price_el else ""
            link_el = await card.query_selector("a")
            href = await link_el.get_attribute("href") if link_el else ""
            full_url = href if href.startswith("http") else BASE_URL + href
            text = await card.inner_text()
            rooms_m = re.search(r"([\d,\.]+)\s*Zimmer", text)
            area_m = re.search(r"([\d,\.]+)\s*m²", text)
            parking, garden, commute = _detect_amenities(text)
            listings.append(
                Listing(
                    title=title,
                    price_eur=_parse_price(price_text),
                    location=text.split("\n")[0][:80],
                    rooms=float(rooms_m.group(1).replace(",", ".")) if rooms_m else None,
                    area_sqm=float(area_m.group(1).replace(".", "").replace(",", ".")) if area_m else None,
                    url=full_url,
                    parking=parking,
                    garden=garden,
                    commute_min=commute,
                )
            )
        except Exception as exc:  # keep going on bad cards
            log.debug("Skipping card: %s", exc)
    return listings


async def fetch_listings(criteria: dict, headless: bool = True) -> list[Listing]:
    """Scrape all search URLs with Playwright. Returns [] on block/error."""
    from playwright.async_api import async_playwright

    urls = build_search_urls(criteria)
    max_results = criteria.get("search", {}).get("max_results", 50)
    listings: list[Listing] = []
    seen: set[str] = set()
    try:
        async with async_playwright() as p:
            browser = await p.chromium.launch(headless=headless)
            page = await browser.new_page(
                user_agent=(
                    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
                    "AppleWebKit/537.36 (KHTML, like Gecko) "
                    "Chrome/124.0 Safari/537.36"
                )
            )
            for url in urls:
                try:
                    for listing in await _scrape_url(page, url, max_results):
                        if listing.listing_id not in seen:
                            seen.add(listing.listing_id)
                            listings.append(listing)
                except Exception as exc:
                    log.warning("Search failed for %s: %s", url, exc)
            await browser.close()
    except Exception as exc:
        log.warning("Scraping failed (bot detection / network?): %s", exc)
    return listings
