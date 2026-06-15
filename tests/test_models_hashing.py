from datetime import UTC, datetime

from wine_deal_scorer.models import Offer
from wine_deal_scorer.utils.hashing import normalize_text, stable_hash, stable_offer_id


def test_normalize_text_collapses_case_and_spacing():
    assert normalize_text("  Château   Foo  2021\nCabernet  ") == "chateau foo 2021 cabernet"


def test_stable_hash_is_repeatable_and_short():
    assert stable_hash("abc") == stable_hash("abc")
    assert len(stable_hash("abc")) == 16


def test_stable_offer_id_uses_source_name_price_and_text():
    offer_id = stable_offer_id(
        source="last_bottle",
        wine_name="Example Cabernet",
        price=59.95,
        raw_text="A long offer description for an example Cabernet.",
    )

    assert offer_id == stable_offer_id(
        source="last_bottle",
        wine_name=" Example   Cabernet ",
        price=59.95,
        raw_text="A long offer description for an example Cabernet.",
    )


def test_offer_snippet_limits_raw_text():
    offer = Offer(
        source="gmail",
        source_offer_id="abc123",
        url="https://example.com/offer",
        detected_at=datetime(2026, 6, 15, tzinfo=UTC),
        wine_name_raw="Example Wine",
        producer_raw=None,
        vintage_raw="2021",
        region_raw=None,
        variety_raw=None,
        offer_price=49.99,
        claimed_retail_price=None,
        claimed_best_web_price=None,
        shipping_terms="Free on 2+",
        raw_text="A" * 300,
        raw_html_hash=None,
        raw_payload=None,
    )

    assert offer.display_name == "Example Wine"
    assert offer.raw_snippet.endswith("...")
    assert len(offer.raw_snippet) == 203
