from datetime import UTC, datetime

import pytest

from wine_deal_scorer.models import Offer, SourceResult
from wine_deal_scorer.utils.hashing import normalize_text, stable_hash, stable_offer_id


def make_offer(**overrides):
    values = {
        "source": "gmail",
        "source_offer_id": "abc123",
        "url": "https://example.com/offer",
        "detected_at": datetime(2026, 6, 15, tzinfo=UTC),
        "wine_name_raw": "Example Wine",
        "producer_raw": None,
        "vintage_raw": "2021",
        "region_raw": None,
        "variety_raw": None,
        "offer_price": 49.99,
        "claimed_retail_price": None,
        "claimed_best_web_price": None,
        "shipping_terms": "Free on 2+",
        "raw_text": "A" * 300,
        "raw_html_hash": None,
        "raw_payload": None,
    }
    values.update(overrides)
    return Offer(**values)


def test_normalize_text_collapses_case_and_spacing():
    assert normalize_text("  Château   Foo  2021\nCabernet  ") == "chateau foo 2021 cabernet"


def test_stable_hash_is_repeatable_and_short():
    assert stable_hash("abc") == "ba7816bf8f01cfea"


@pytest.mark.parametrize("length", [0, -1, 65])
def test_stable_hash_rejects_invalid_lengths(length):
    with pytest.raises(ValueError, match="hash length must be between 1 and 64"):
        stable_hash("abc", length=length)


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


def test_stable_offer_id_changes_when_identity_inputs_change():
    base = {
        "source": "last_bottle",
        "wine_name": "Example Cabernet",
        "price": 59.95,
        "raw_text": "A long offer description for an example Cabernet.",
    }
    offer_id = stable_offer_id(**base)

    assert stable_offer_id(**(base | {"source": "gmail"})) != offer_id
    assert stable_offer_id(**(base | {"wine_name": "Different Cabernet"})) != offer_id
    assert stable_offer_id(**(base | {"price": 60.95})) != offer_id
    assert stable_offer_id(**(base | {"raw_text": "Different offer description."})) != offer_id


def test_stable_offer_id_ignores_raw_text_after_first_500_normalized_chars():
    prefix = "A" * 500

    assert stable_offer_id(
        source="last_bottle",
        wine_name="Example Cabernet",
        price=59.95,
        raw_text=f"{prefix} first ending",
    ) == stable_offer_id(
        source="last_bottle",
        wine_name="Example Cabernet",
        price=59.95,
        raw_text=f"{prefix} second ending",
    )


def test_offer_display_name_collapses_whitespace():
    offer = make_offer(wine_name_raw="  Example\n\tWine  ")

    assert offer.display_name == "Example Wine"


def test_offer_display_name_falls_back_for_missing_or_blank_names():
    assert make_offer(wine_name_raw=None).display_name == "Unknown wine offer"
    assert make_offer(wine_name_raw=" \n\t ").display_name == "Unknown wine offer"


def test_offer_snippet_collapses_whitespace():
    offer = make_offer(raw_text="  A   compact\nsnippet\tfor display.  ")

    assert offer.raw_snippet == "A compact snippet for display."


def test_offer_snippet_leaves_short_text_unellipsized():
    offer = make_offer(raw_text="A" * 199)

    assert offer.raw_snippet == "A" * 199


def test_offer_snippet_leaves_exactly_200_chars_unellipsized():
    offer = make_offer(raw_text="A" * 200)

    assert offer.raw_snippet == "A" * 200


def test_offer_snippet_ellipsizes_longer_text_to_203_chars():
    offer = make_offer(raw_text="A" * 300)

    assert offer.display_name == "Example Wine"
    assert offer.raw_snippet.endswith("...")
    assert len(offer.raw_snippet) == 203


def test_source_result_stores_offers_immutably():
    offer = make_offer()
    result = SourceResult(source="gmail", offers=[offer])

    assert result.offers == (offer,)
    assert isinstance(result.offers, tuple)
