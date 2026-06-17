import base64
import json
import stat
from datetime import UTC, datetime
from pathlib import Path

from wine_deal_scorer.sources.gmail_offers import (
    GmailOfferClient,
    _write_private_token,
    parse_gmail_message,
)


def _encoded_body(text: str) -> str:
    return base64.urlsafe_b64encode(text.encode("utf-8")).decode("ascii").rstrip("=")


def test_parse_gmail_message_extracts_offer():
    message = json.loads(Path("tests/fixtures/gmail_last_bottle_message.json").read_text())

    offer = parse_gmail_message(message)

    assert offer.source == "gmail"
    assert offer.source_offer_id.startswith("18ff-example")
    assert offer.wine_name_raw == "Last Bottle - 2021 Example Producer Cabernet - $59.95"
    assert offer.offer_price == 59.95
    assert offer.shipping_terms == "Free shipping on 2+"
    assert offer.url == "https://www.lastbottlewines.com/products/example-producer-cabernet"
    assert "2021 Example Producer" in offer.raw_text


def test_parse_gmail_message_extracts_nested_plain_text_parts_before_snippet():
    nested_text = (
        "2022 Nested Producer Syrah $49.95\n"
        "Free shipping on 3+\n"
        "https://www.lastbottlewines.com/products/nested-producer-syrah"
    )
    message = {
        "id": "nested-example",
        "payload": {
            "headers": [
                {"name": "Subject", "value": "Nested Last Bottle Offer"},
                {"name": "Date", "value": "Mon, 15 Jun 2026 12:00:00 -0400"},
            ],
            "mimeType": "multipart/mixed",
            "parts": [
                {
                    "mimeType": "application/json",
                    "body": {"data": _encoded_body('{"ignored": true}')},
                },
                {
                    "mimeType": "multipart/alternative",
                    "parts": [
                        {
                            "mimeType": "text/html",
                            "body": {
                                "data": _encoded_body(
                                    "<p>HTML fallback should not win</p>"
                                )
                            },
                        },
                        {
                            "mimeType": "text/plain",
                            "body": {"data": _encoded_body(nested_text)},
                        },
                    ],
                },
            ],
        },
        "snippet": "Snippet fallback $1.00 https://snippet.example/nope",
    }

    offer = parse_gmail_message(message)

    assert offer.offer_price == 49.95
    assert offer.shipping_terms == "Free shipping on 3+"
    assert offer.url == "https://www.lastbottlewines.com/products/nested-producer-syrah"
    assert "2022 Nested Producer" in offer.raw_text
    assert "Snippet fallback" not in offer.raw_text


def test_parse_gmail_message_converts_html_body_to_text_and_extracts_url():
    html = """
    <html>
      <body>
        <h1>2020 HTML Producer Chardonnay $39.95</h1>
        <p>Free shipping on 4+</p>
        <a href="https://www.lastbottlewines.com/products/html-producer-chardonnay">
          View offer
        </a>
      </body>
    </html>
    """
    message = {
        "id": "html-example",
        "payload": {
            "headers": [
                {"name": "Subject", "value": "HTML Last Bottle Offer"},
                {"name": "Date", "value": "Mon, 15 Jun 2026 12:00:00 -0400"},
            ],
            "body": {"data": _encoded_body(html)},
            "mimeType": "text/html",
        },
        "snippet": "",
    }

    offer = parse_gmail_message(message)

    assert offer.offer_price == 39.95
    assert offer.shipping_terms == "Free shipping on 4+"
    assert offer.url == "https://www.lastbottlewines.com/products/html-producer-chardonnay"
    assert "2020 HTML Producer Chardonnay" in offer.raw_text


def test_parse_gmail_message_supports_comma_separated_prices():
    whole_dollar_message = {
        "id": "comma-price-whole-dollar-example",
        "payload": {
            "headers": [
                {
                    "name": "Subject",
                    "value": "Last Bottle - 2019 Library Cabernet - $1,200",
                },
                {"name": "Date", "value": "Mon, 15 Jun 2026 12:00:00 -0400"},
            ],
            "body": {"data": _encoded_body("Library offer body")},
        },
        "snippet": "",
    }
    decimal_message = {
        "id": "comma-price-example",
        "payload": {
            "headers": [
                {
                    "name": "Subject",
                    "value": "Last Bottle - 2019 Library Cabernet - $1,200.00",
                },
                {"name": "Date", "value": "Mon, 15 Jun 2026 12:00:00 -0400"},
            ],
            "body": {"data": _encoded_body("Library offer body")},
        },
        "snippet": "",
    }

    whole_dollar_offer = parse_gmail_message(whole_dollar_message)
    decimal_offer = parse_gmail_message(decimal_message)

    assert whole_dollar_offer.offer_price == 1200.0
    assert decimal_offer.offer_price == 1200.0


def test_parse_gmail_message_handles_invalid_dates_and_converts_valid_dates_to_utc():
    invalid_date_message = {
        "id": "invalid-date-example",
        "payload": {
            "headers": [
                {"name": "Subject", "value": "Invalid Date Offer"},
                {"name": "Date", "value": "not a real date"},
            ],
            "body": {"data": _encoded_body("2021 Invalid Date Producer $29.95")},
        },
        "snippet": "",
    }
    valid_date_message = {
        "id": "valid-date-example",
        "payload": {
            "headers": [
                {"name": "Subject", "value": "Valid Date Offer"},
                {"name": "Date", "value": "Mon, 15 Jun 2026 12:00:00 -0400"},
            ],
            "body": {"data": _encoded_body("2021 Valid Date Producer $29.95")},
        },
        "snippet": "",
    }

    invalid_offer = parse_gmail_message(invalid_date_message)
    valid_offer = parse_gmail_message(valid_date_message)

    assert invalid_offer.detected_at.tzinfo is not None
    assert invalid_offer.detected_at.utcoffset() == UTC.utcoffset(datetime.now(UTC))
    assert valid_offer.detected_at == datetime(2026, 6, 15, 16, 0, tzinfo=UTC)


def test_gmail_client_fetches_messages_with_injected_service():
    message = json.loads(Path("tests/fixtures/gmail_last_bottle_message.json").read_text())

    class ExecuteResult:
        def __init__(self, value):
            self.value = value

        def execute(self):
            return self.value

    class MessagesResource:
        def list(self, userId, q, maxResults):
            assert userId == "me"
            assert q == "from:lastbottlewines.com newer_than:7d"
            assert maxResults == 10
            return ExecuteResult({"messages": [{"id": "18ff-example"}]})

        def get(self, userId, id, format):
            assert userId == "me"
            assert id == "18ff-example"
            assert format == "full"
            return ExecuteResult(message)

    class UsersResource:
        def messages(self):
            return MessagesResource()

    class Service:
        def users(self):
            return UsersResource()

    client = GmailOfferClient(
        query="from:lastbottlewines.com newer_than:7d",
        client_secret_path=Path("credentials/client.json"),
        token_path=Path("credentials/token.json"),
        service=Service(),
    )

    offers = client.fetch_offers()

    assert len(offers) == 1
    assert offers[0].source == "gmail"


def test_write_private_token_uses_owner_read_write_permissions(tmp_path):
    token_path = tmp_path / "credentials" / "gmail_token.json"

    _write_private_token(token_path, '{"token": true}')

    assert token_path.read_text(encoding="utf-8") == '{"token": true}'
    assert stat.S_IMODE(token_path.stat().st_mode) == 0o600


def test_write_private_token_replaces_permissive_existing_file(tmp_path):
    token_path = tmp_path / "credentials" / "gmail_token.json"
    token_path.parent.mkdir()
    token_path.write_text('{"token": false}', encoding="utf-8")
    token_path.chmod(0o644)
    original_inode = token_path.stat().st_ino

    _write_private_token(token_path, '{"token": true}')

    assert token_path.read_text(encoding="utf-8") == '{"token": true}'
    assert stat.S_IMODE(token_path.stat().st_mode) == 0o600
    assert token_path.stat().st_ino != original_inode
