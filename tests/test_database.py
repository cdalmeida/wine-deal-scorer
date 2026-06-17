import sqlite3
from datetime import UTC, datetime

import pytest

from wine_deal_scorer.db.database import Database
from wine_deal_scorer.models import Offer


def sample_offer(
    source_offer_id="offer-1",
    source="last_bottle",
    detected_at=datetime(2026, 6, 15, 12, 0, tzinfo=UTC),
):
    return Offer(
        source=source,
        source_offer_id=source_offer_id,
        url="https://example.com/offer",
        detected_at=detected_at,
        wine_name_raw="Example Cabernet",
        producer_raw="Example Producer",
        vintage_raw="2021",
        region_raw="Napa Valley",
        variety_raw="Cabernet Sauvignon",
        offer_price=59.95,
        claimed_retail_price=90.0,
        claimed_best_web_price=None,
        shipping_terms="Free on 2+",
        raw_text="Example offer text",
        raw_html_hash="hash123",
        raw_payload=None,
    )


def test_database_initializes_and_inserts_offer(tmp_path):
    db = Database(tmp_path / "wine.sqlite3")
    db.initialize()

    offer_id = db.insert_offer(sample_offer())

    assert offer_id == 1
    assert db.offer_exists("last_bottle", "offer-1") is True


def test_database_ignores_duplicate_offer(tmp_path):
    db = Database(tmp_path / "wine.sqlite3")
    db.initialize()

    first_id = db.insert_offer(sample_offer())
    second_id = db.insert_offer(sample_offer())

    assert first_id == second_id
    assert len(db.list_recent(limit=10)) == 1


def test_insert_offer_result_reports_whether_inserted(tmp_path):
    db = Database(tmp_path / "wine.sqlite3")
    db.initialize()

    first_id, first_inserted = db.insert_offer_result(sample_offer())
    second_id, second_inserted = db.insert_offer_result(sample_offer())

    assert first_id == second_id
    assert first_inserted is True
    assert second_inserted is False
    assert len(db.list_recent(limit=10)) == 1


def test_get_offer_by_source_id_returns_notification_state(tmp_path):
    db = Database(tmp_path / "wine.sqlite3")
    db.initialize()
    offer_id = db.insert_offer(sample_offer())

    stored = db.get_offer_by_source_id("last_bottle", "offer-1")
    missing = db.get_offer_by_source_id("last_bottle", "missing")

    assert stored is not None
    assert stored["id"] == offer_id
    assert stored["source"] == "last_bottle"
    assert stored["source_offer_id"] == "offer-1"
    assert stored["notified_at"] is None
    assert missing is None


def test_insert_offer_returns_existing_id_after_interleaved_duplicate_insert(tmp_path, monkeypatch):
    db_path = tmp_path / "wine.sqlite3"
    db = Database(db_path)
    db.initialize()
    offer = sample_offer()
    original_connect = db._connect
    inserted_by_other_connection = None

    class InterleavingConnection:
        def __init__(self, conn):
            self.conn = conn

        def __enter__(self):
            self.conn.__enter__()
            return self

        def __exit__(self, exc_type, exc_value, traceback):
            return self.conn.__exit__(exc_type, exc_value, traceback)

        def close(self):
            self.conn.close()

        def execute(self, sql, parameters=()):
            nonlocal inserted_by_other_connection
            normalized_sql = " ".join(sql.upper().split())
            if (
                normalized_sql.startswith("INSERT ")
                and " INTO OFFERS " in normalized_sql
                and inserted_by_other_connection is None
            ):
                with sqlite3.connect(db_path) as other_conn:
                    cursor = other_conn.execute(
                        """
                        INSERT INTO offers (
                          source, source_offer_id, detected_at, raw_text
                        ) VALUES (?, ?, ?, ?)
                        """,
                        (
                            offer.source,
                            offer.source_offer_id,
                            offer.detected_at.isoformat(),
                            offer.raw_text,
                        ),
                    )
                    inserted_by_other_connection = int(cursor.lastrowid)
            return self.conn.execute(sql, parameters)

    def interleaving_connect():
        return InterleavingConnection(original_connect())

    monkeypatch.setattr(db, "_connect", interleaving_connect)

    offer_id = db.insert_offer(offer)

    assert offer_id == inserted_by_other_connection
    assert len(db.list_recent(limit=10)) == 1


def test_list_recent_orders_by_detected_at_then_id_and_includes_notified_at(tmp_path):
    db = Database(tmp_path / "wine.sqlite3")
    db.initialize()
    older_time = datetime(2026, 6, 15, 10, 0, tzinfo=UTC)
    tie_time = datetime(2026, 6, 15, 12, 0, tzinfo=UTC)
    newer_time = datetime(2026, 6, 15, 14, 0, tzinfo=UTC)

    db.insert_offer(sample_offer(source_offer_id="older", detected_at=older_time))
    db.insert_offer(sample_offer(source_offer_id="tie-1", detected_at=tie_time))
    db.insert_offer(sample_offer(source_offer_id="tie-2", detected_at=tie_time))
    db.insert_offer(sample_offer(source_offer_id="newer", detected_at=newer_time))

    rows = db.list_recent(limit=4)

    assert [row["source_offer_id"] for row in rows] == ["newer", "tie-2", "tie-1", "older"]
    assert all("notified_at" in row for row in rows)


def test_mark_notified_sets_timestamp(tmp_path):
    db = Database(tmp_path / "wine.sqlite3")
    db.initialize()
    offer_id = db.insert_offer(sample_offer())

    db.mark_notified(offer_id)
    stored = db.list_recent(limit=1)[0]

    assert stored["notified_at"] is not None


def test_mark_notified_raises_for_unknown_offer_id(tmp_path):
    db = Database(tmp_path / "wine.sqlite3")
    db.initialize()

    with pytest.raises(ValueError, match="unknown offer id: 999"):
        db.mark_notified(999)
