from datetime import UTC, datetime

from wine_deal_scorer.config import SmtpConfig
from wine_deal_scorer.models import Offer
from wine_deal_scorer.notify.email_notifier import EmailNotifier, format_offer_email


def sample_offer():
    return Offer(
        source="last_bottle",
        source_offer_id="abc123",
        url="https://example.com/offer",
        detected_at=datetime(2026, 6, 15, 16, 30, tzinfo=UTC),
        wine_name_raw="2021 Example Cabernet",
        producer_raw=None,
        vintage_raw="2021",
        region_raw=None,
        variety_raw=None,
        offer_price=59.95,
        claimed_retail_price=90.0,
        claimed_best_web_price=None,
        shipping_terms="Free shipping on 2+",
        raw_text="A classic Napa Cabernet with cassis.",
        raw_html_hash="hash",
        raw_payload=None,
    )


def test_format_offer_email_contains_offer_summary():
    subject, body = format_offer_email(sample_offer())

    assert subject == "Wine Agent: New Last Bottle offer detected"
    assert "2021 Example Cabernet" in body
    assert "Source: last_bottle" in body
    assert "$59.95" in body
    assert "Free shipping on 2+" in body
    assert "https://example.com/offer" in body
    assert "2026-06-15T16:30:00+00:00" in body
    assert "A classic Napa Cabernet with cassis." in body


def test_email_notifier_sends_with_injected_smtp():
    sent = {}

    class SMTP:
        def __init__(self, host, port):
            sent["host"] = host
            sent["port"] = port

        def __enter__(self):
            return self

        def __exit__(self, exc_type, exc, tb):
            return False

        def starttls(self):
            sent["tls"] = True

        def login(self, user, password):
            sent["login"] = (user, password)

        def send_message(self, message):
            sent["subject"] = message["Subject"]
            sent["to"] = message["To"]

    config = SmtpConfig(
        host="smtp.example.com",
        port=587,
        user="user@example.com",
        password="secret",
        email_from="from@example.com",
        email_to="to@example.com",
    )

    notifier = EmailNotifier(config=config, smtp_factory=SMTP)
    result = notifier.send_offer(sample_offer())

    assert result.sent is True
    assert sent["host"] == "smtp.example.com"
    assert sent["tls"] is True
    assert sent["login"] == ("user@example.com", "secret")
    assert sent["subject"] == "Wine Agent: New Last Bottle offer detected"
    assert sent["to"] == "to@example.com"
