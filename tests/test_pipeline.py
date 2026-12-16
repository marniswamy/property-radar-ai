from agents import filter_agent, scoring_agent
from services.immobilienscout import build_search_urls
from services.storage import Listing, Storage


def _criteria():
    return {
        "search": {
            "locations": ["Frankfurt", "Eschborn", "Bad Homburg"],
            "price_max": 650000,
            "rooms_min": 4,
            "living_area_min": 120,
            "parking": True,
            "garden": True,
            "property_type": ["house"],
            "distance_to_work_max": 30,
        },
        "filter": {
            "price_max": 650000,
            "rooms_min": 4,
            "living_area_min": 120,
            "parking": True,
            "garden": True,
            "distance_to_work_max": 30,
            "exclude_keywords": ["sanierungsbedürftig"],
        },
        "scoring": {
            "min_score": 50,
            "weights": {"price": 0.35, "rooms": 0.15, "area": 0.15,
                        "price_per_sqm": 0.15, "parking": 0.05,
                        "garden": 0.05, "commute": 0.10},
        },
    }


def test_build_search_urls_per_location():
    urls = build_search_urls(_criteria())
    assert len(urls) == 3
    assert "/Suche/de/Frankfurt/haus-kaufen" in urls[0]
    assert "/Suche/de/Eschborn/haus-kaufen" in urls[1]
    assert "/Suche/de/Bad%20Homburg/haus-kaufen" in urls[2]
    assert "price=-650000.0" in urls[0]
    assert "numberofrooms=4.0-" in urls[0]
    assert "livingspace=120.0-" in urls[0]


def test_build_search_urls_rent_apartment():
    criteria = {
        "search": {
            "locations": ["60326"],
            "price_max": 1600,
            "rooms_min": 3,
            "living_area_min": 70,
            "property_type": ["apartment"],
            "offer_type": "rent",
        }
    }
    urls = build_search_urls(criteria)
    assert len(urls) == 1
    assert "/Suche/de/60326/wohnung-mieten" in urls[0]
    assert "numberofrooms=3.0-" in urls[0]
    assert "price=-1600.0" in urls[0]
    assert "livingspace=70.0-" in urls[0]
    assert "pricetype=calculatedtotalrent" in urls[0]


def test_filter_rejects_small_expensive():
    small = Listing(title="Tiny flat", price_eur=700000, rooms=2, area_sqm=60)
    assert filter_agent.run([small], _criteria()) == []


def test_filter_rejects_no_parking():
    no_parking = Listing(title="House", price_eur=500000, rooms=5, area_sqm=140,
                         parking=False, garden=True, commute_min=20)
    assert filter_agent.run([no_parking], _criteria()) == []


def test_filter_rejects_far_commute():
    far = Listing(title="House", price_eur=500000, rooms=5, area_sqm=140,
                  parking=True, garden=True, commute_min=45)
    assert filter_agent.run([far], _criteria()) == []


def test_filter_keeps_good_house():
    good = Listing(title="Family house", price_eur=620000, rooms=5, area_sqm=140,
                   parking=True, garden=True, commute_min=20)
    assert filter_agent.run([good], _criteria()) == [good]


def test_filter_keeps_unknown_amenities():
    # Amenities unknown (None) must not be rejected — cards often omit them
    unknown = Listing(title="House", price_eur=500000, rooms=5, area_sqm=140)
    assert filter_agent.run([unknown], _criteria()) == [unknown]


def test_scoring_ranks_cheaper_higher():
    criteria = _criteria()
    criteria["scoring"]["min_score"] = 0  # isolate ranking from threshold
    cheap = Listing(title="Cheap", price_eur=400000, rooms=5, area_sqm=140,
                    parking=True, garden=True, commute_min=10)
    pricey = Listing(title="Pricey", price_eur=640000, rooms=4, area_sqm=120,
                     parking=True, garden=True, commute_min=25)
    scored = scoring_agent.run([pricey, cheap], criteria)
    assert scored[0].title == "Cheap"
    assert scored[0].score > scored[1].score


def test_storage_dedup(tmp_path):
    store = Storage(tmp_path / "test.db")
    listing = Listing(title="House", price_eur=400000, url="https://example.com/1")
    assert store.is_new(listing)
    store.save(listing)
    assert not store.is_new(listing)
    assert store.count() == 1
    store.close()
