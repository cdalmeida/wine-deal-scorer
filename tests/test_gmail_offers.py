import json
from pathlib import Path

from wine_deal_scorer.sources.gmail_offers import GmailOfferClient, parse_gmail_message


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
