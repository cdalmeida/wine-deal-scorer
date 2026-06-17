from pathlib import Path

from wine_deal_scorer.sources.last_bottle import LastBottleClient, parse_last_bottle_offer


def _parse(html: str, base_url: str = "https://www.lastbottlewines.com/"):
    return parse_last_bottle_offer(html, base_url)


def test_parse_last_bottle_offer_extracts_basic_fields():
    html = Path("tests/fixtures/last_bottle_offer.html").read_text(encoding="utf-8")

    offer = _parse(html)

    assert offer.source == "last_bottle"
    assert offer.source_offer_id
    assert offer.wine_name_raw == "2021 Example Producer Napa Valley Cabernet Sauvignon"
    assert offer.vintage_raw == "2021"
    assert offer.offer_price == 59.95
    assert offer.claimed_retail_price == 90.0
    assert offer.shipping_terms == "Free shipping on 2 or more bottles."
    assert offer.url == "https://www.lastbottlewines.com/products/example-producer-cabernet"
    assert "classic Napa Cabernet" in offer.raw_text
    assert offer.raw_html_hash is not None
    assert offer.detected_at.tzinfo is not None
    assert offer.detected_at.utcoffset() is not None


def test_parse_last_bottle_offer_prefers_semantic_offer_price_over_earlier_retail():
    html = """
    <main>
      <h1>2020 Example Producer Pinot Noir</h1>
      <div class="retail">Retail: $90</div>
      <div class="savings">Savings: $30</div>
      <div class="price">$59.95</div>
      <a href="/products/example-producer-pinot">View offer</a>
    </main>
    """

    offer = _parse(html)

    assert offer.offer_price == 59.95
    assert offer.claimed_retail_price == 90.0


def test_parse_last_bottle_offer_supports_comma_separated_prices():
    html = """
    <main>
      <h1>2019 Example Producer Library Cabernet</h1>
      <div class="price">$1,200.00</div>
      <div class="retail">Retail: $1,500</div>
      <a href="/products/example-producer-library-cabernet">View offer</a>
    </main>
    """

    offer = _parse(html)

    assert offer.offer_price == 1200.0
    assert offer.claimed_retail_price == 1500.0


def test_source_offer_id_ignores_marketing_copy_changes():
    html = """
    <main>
      <h1>2021 Example Producer Napa Valley Cabernet Sauvignon</h1>
      <div class="price">$59.95</div>
      <div class="retail">Retail: $90</div>
      <p>Free shipping on 2 or more bottles.</p>
      <a href="/products/example-producer-cabernet">View offer</a>
      <section>A classic Napa Cabernet with cassis.</section>
    </main>
    """
    changed_copy_html = """
    <main>
      <h1>2021 Example Producer Napa Valley Cabernet Sauvignon</h1>
      <div class="price">$59.95</div>
      <div class="retail">Retail: $90</div>
      <p>Free shipping today only.</p>
      <a href="/products/example-producer-cabernet">View offer</a>
      <section>New copy about graphite and polished tannins.</section>
    </main>
    """

    offer = _parse(html)
    changed_copy_offer = _parse(changed_copy_html)

    assert changed_copy_offer.source_offer_id == offer.source_offer_id
    assert changed_copy_offer.raw_html_hash != offer.raw_html_hash


def test_source_offer_id_ignores_dynamic_login_tracking_links():
    def html_with_tracking_token(token: str) -> str:
        return f"""
        <main>
          <h1>Palazzo Rivolo Brunello di Montalcino 2020</h1>
          <div class="price">$75.00</div>
          <a href="/customer_authentication/login?return_to=%2F%3Fdailyoffer%3Dtrue%26_kx%3D{token}&locale=en">
            View Offer
          </a>
        </main>
        """

    offer = _parse(html_with_tracking_token("first-token"))
    refreshed_offer = _parse(html_with_tracking_token("second-token"))

    assert refreshed_offer.source_offer_id == offer.source_offer_id


def test_source_offer_id_uses_base_url_when_no_offer_anchor_exists():
    html = """
    <main>
      <h1>2021 Example Producer Napa Valley Cabernet Sauvignon</h1>
      <div class="price">$59.95</div>
      <a href="/about">About Last Bottle</a>
    </main>
    """

    offer = _parse(html, "https://www.lastbottlewines.com/")
    alternate_base_offer = _parse(html, "https://lastbottle.example/")

    assert offer.url == "https://www.lastbottlewines.com/"
    assert alternate_base_offer.url == "https://lastbottle.example/"
    assert alternate_base_offer.source_offer_id != offer.source_offer_id


def test_parse_last_bottle_offer_ignores_unrelated_product_links():
    html = """
    <main>
      <h1>Palazzo Rivolo Brunello di Montalcino 2020</h1>
      <div class="price">$75.00</div>
      <a href="/products/last-bottle-gift-card">Gift Card</a>
    </main>
    """

    offer = _parse(html, "https://www.lastbottlewines.com/")

    assert offer.url == "https://www.lastbottlewines.com/"


def test_price_only_parse_uses_raw_html_hash_as_source_offer_id():
    html = """
    <main>
      <div class="price">$59.95</div>
    </main>
    """

    offer = _parse(html, "https://www.lastbottlewines.com/")

    assert offer.wine_name_raw is None
    assert offer.url == "https://www.lastbottlewines.com/"
    assert offer.source_offer_id == offer.raw_html_hash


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
