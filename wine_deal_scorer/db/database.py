from __future__ import annotations

import sqlite3
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from wine_deal_scorer.models import Offer


class Database:
    def __init__(self, path: str | Path):
        self.path = Path(path)

    def initialize(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        schema_path = Path(__file__).with_name("schema.sql")
        with self._connect() as conn:
            conn.executescript(schema_path.read_text(encoding="utf-8"))

    def offer_exists(self, source: str, source_offer_id: str) -> bool:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT 1 FROM offers WHERE source = ? AND source_offer_id = ?",
                (source, source_offer_id),
            ).fetchone()
        return row is not None

    def insert_offer(self, offer: Offer) -> int:
        existing = self._find_offer_id(offer.source, offer.source_offer_id)
        if existing is not None:
            return existing

        with self._connect() as conn:
            cursor = conn.execute(
                """
                INSERT INTO offers (
                  source, source_offer_id, url, detected_at, wine_name_raw,
                  producer_raw, vintage_raw, region_raw, variety_raw, offer_price,
                  claimed_retail_price, claimed_best_web_price, shipping_terms,
                  raw_text, raw_html_hash, raw_payload
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    offer.source,
                    offer.source_offer_id,
                    offer.url,
                    offer.detected_at.isoformat(),
                    offer.wine_name_raw,
                    offer.producer_raw,
                    offer.vintage_raw,
                    offer.region_raw,
                    offer.variety_raw,
                    offer.offer_price,
                    offer.claimed_retail_price,
                    offer.claimed_best_web_price,
                    offer.shipping_terms,
                    offer.raw_text,
                    offer.raw_html_hash,
                    offer.raw_payload,
                ),
            )
            return int(cursor.lastrowid)

    def mark_notified(self, offer_id: int) -> None:
        notified_at = datetime.now(UTC).isoformat()
        with self._connect() as conn:
            conn.execute("UPDATE offers SET notified_at = ? WHERE id = ?", (notified_at, offer_id))

    def list_recent(self, limit: int = 10) -> list[dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute(
                """
                SELECT id, source, source_offer_id, url, detected_at, wine_name_raw,
                       offer_price, shipping_terms, notified_at
                FROM offers
                ORDER BY detected_at DESC, id DESC
                LIMIT ?
                """,
                (limit,),
            ).fetchall()
        return [dict(row) for row in rows]

    def _find_offer_id(self, source: str, source_offer_id: str) -> int | None:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT id FROM offers WHERE source = ? AND source_offer_id = ?",
                (source, source_offer_id),
            ).fetchone()
        return None if row is None else int(row["id"])

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.path)
        conn.row_factory = sqlite3.Row
        return conn
