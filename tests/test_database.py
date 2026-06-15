from datetime import UTC, datetime

from wine_deal_scorer.db.database import Database
from wine_deal_scorer.models import Offer


def sample_offer(source_offer_id="offer-1", source="last_bottle"):
    return Offer(
        source=source,
        source_offer_id=source_offer_id,
        url="https://example.com/offer",
        detected_at=datetime(2026, 6, 15, 12, 0, tzinfo=UTC),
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


def test_mark_notified_sets_timestamp(tmp_path):
    db = Database(tmp_path / "wine.sqlite3")
    db.initialize()
    offer_id = db.insert_offer(sample_offer())

    db.mark_notified(offer_id)
    stored = db.list_recent(limit=1)[0]

    assert stored["notified_at"] is not None
