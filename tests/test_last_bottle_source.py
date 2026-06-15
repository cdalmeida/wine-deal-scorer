from pathlib import Path

from wine_deal_scorer.sources.last_bottle import LastBottleClient, parse_last_bottle_offer


def test_parse_last_bottle_offer_extracts_basic_fields():
    html = Path("tests/fixtures/last_bottle_offer.html").read_text(encoding="utf-8")

    offer = parse_last_bottle_offer(html, "https://www.lastbottlewines.com/")

    assert offer.source == "last_bottle"
    assert offer.wine_name_raw == "2021 Example Producer Napa Valley Cabernet Sauvignon"
    assert offer.vintage_raw == "2021"
    assert offer.offer_price == 59.95
    assert offer.claimed_retail_price == 90.0
    assert offer.shipping_terms == "Free shipping on 2 or more bottles."
    assert offer.url == "https://www.lastbottlewines.com/products/example-producer-cabernet"
    assert offer.raw_html_hash is not None


def test_last_bottle_client_fetches_with_injected_session():
    class Response:
        text = Path("tests/fixtures/last_bottle_offer.html").read_text(encoding="utf-8")

        def raise_for_status(self):
            return None

    class Session:
        def get(self, url, timeout):
            assert url == "https://www.lastbottlewines.com/"
            assert timeout == 20
            return Response()

    client = LastBottleClient(url="https://www.lastbottlewines.com/", session=Session())

    offers = client.fetch_offers()

    assert len(offers) == 1
    assert offers[0].source == "last_bottle"
