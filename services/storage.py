"""SQLite storage for seen listings."""
from __future__ import annotations

import hashlib
import json
import sqlite3
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from pathlib import Path


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


@dataclass
class Listing:
    title: str
    price_eur: float | None = None
    location: str = ""
    rooms: float | None = None
    area_sqm: float | None = None
    url: str = ""
    listing_id: str = ""
    score: float | None = None
    reason: str = ""
    # Amenities / commute extracted from the listing text
    parking: bool | None = None
    garden: bool | None = None
    commute_min: float | None = None
    raw: dict = field(default_factory=dict)

    def __post_init__(self) -> None:
        if not self.listing_id:
            key = self.url or f"{self.title}|{self.location}|{self.price_eur}"
            self.listing_id = hashlib.sha256(key.encode()).hexdigest()[:16]

    def to_dict(self) -> dict:
        return asdict(self)


class Storage:
    def __init__(self, db_path: str | Path = "database/properties.db") -> None:
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self.conn = sqlite3.connect(self.db_path)
        self.conn.row_factory = sqlite3.Row
        self._init_schema()

    def _init_schema(self) -> None:
        self.conn.execute(
            """
            CREATE TABLE IF NOT EXISTS listings (
                listing_id TEXT PRIMARY KEY,
                title TEXT NOT NULL,
                price_eur REAL,
                location TEXT,
                rooms REAL,
                area_sqm REAL,
                url TEXT,
                score REAL,
                reason TEXT,
                parking INTEGER,
                garden INTEGER,
                commute_min REAL,
                first_seen TEXT NOT NULL,
                last_seen TEXT NOT NULL,
                raw_json TEXT
            )
            """
        )
        # Migrate older DBs that lack the new columns
        cols = {r[1] for r in self.conn.execute("PRAGMA table_info(listings)")}
        for col, ddl in {
            "parking": "INTEGER",
            "garden": "INTEGER",
            "commute_min": "REAL",
        }.items():
            if col not in cols:
                self.conn.execute(f"ALTER TABLE listings ADD COLUMN {col} {ddl}")
        self.conn.commit()

    def is_new(self, listing: Listing) -> bool:
        row = self.conn.execute(
            "SELECT 1 FROM listings WHERE listing_id = ?", (listing.listing_id,)
        ).fetchone()
        return row is None

    def save(self, listing: Listing) -> None:
        now = _now()
        self.conn.execute(
            """
            INSERT INTO listings
                (listing_id, title, price_eur, location, rooms, area_sqm,
                 url, score, reason, parking, garden, commute_min,
                 first_seen, last_seen, raw_json)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(listing_id) DO UPDATE SET
                last_seen = excluded.last_seen,
                score = excluded.score,
                reason = excluded.reason
            """,
            (
                listing.listing_id,
                listing.title,
                listing.price_eur,
                listing.location,
                listing.rooms,
                listing.area_sqm,
                listing.url,
                listing.score,
                listing.reason,
                None if listing.parking is None else int(listing.parking),
                None if listing.garden is None else int(listing.garden),
                listing.commute_min,
                now,
                now,
                json.dumps(listing.raw, ensure_ascii=False),
            ),
        )
        self.conn.commit()

    def count(self) -> int:
        return self.conn.execute("SELECT COUNT(*) FROM listings").fetchone()[0]

    def close(self) -> None:
        self.conn.close()
