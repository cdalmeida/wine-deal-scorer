from datetime import UTC, datetime
from pathlib import Path

from wine_deal_scorer.app import RunSummary, run_once
from wine_deal_scorer.config import (
    AppConfig,
    GmailConfig,
    GmailSourceConfig,
    LastBottleConfig,
    NotificationConfig,
    SmtpConfig,
    SourceConfig,
)
from wine_deal_scorer.models import NotificationResult, Offer


def sample_config(tmp_path):
    return AppConfig(
        database_path=tmp_path / "wine.sqlite3",
        sources=SourceConfig(
            last_bottle=LastBottleConfig(enabled=True, url="https://example.com"),
            gmail=GmailSourceConfig(enabled=False, query="from:lastbottlewines.com"),
        ),
        notifications=NotificationConfig(enabled=True, channel="email"),
        smtp=SmtpConfig(
            host="smtp.example.com",
            port=587,
            user=None,
            password=None,
            email_from="from@example.com",
            email_to="to@example.com",
        ),
        gmail=GmailConfig(
            client_secret_path=Path("credentials/client.json"),
            token_path=Path("credentials/token.json"),
        ),
    )


def sample_offer():
    return Offer(
        source="last_bottle",
        source_offer_id="abc123",
        url="https://example.com/offer",
        detected_at=datetime(2026, 6, 15, tzinfo=UTC),
        wine_name_raw="Example Wine",
        producer_raw=None,
        vintage_raw="2021",
        region_raw=None,
        variety_raw=None,
        offer_price=59.95,
        claimed_retail_price=None,
        claimed_best_web_price=None,
        shipping_terms=None,
        raw_text="Example offer text",
        raw_html_hash="hash",
        raw_payload=None,
    )


def test_run_once_inserts_new_offer_and_sends_notification(tmp_path):
    class Source:
        def fetch_offers(self):
            return [sample_offer()]

    class Notifier:
        def __init__(self):
            self.sent = []

        def send_offer(self, offer):
            self.sent.append(offer)
            return NotificationResult(sent=True)

    notifier = Notifier()

    summary = run_once(
        config=sample_config(tmp_path),
        sources=[Source()],
        notifier=notifier,
    )

    assert summary == RunSummary(seen=1, inserted=1, duplicates=0, notified=1, errors=0)
    assert len(notifier.sent) == 1


def test_run_once_counts_duplicate_without_notification(tmp_path):
    class Source:
        def fetch_offers(self):
            return [sample_offer()]

    class Notifier:
        def __init__(self):
            self.sent = []

        def send_offer(self, offer):
            self.sent.append(offer)
            return NotificationResult(sent=True)

    config = sample_config(tmp_path)
    notifier = Notifier()
    run_once(config=config, sources=[Source()], notifier=notifier)
    summary = run_once(config=config, sources=[Source()], notifier=notifier)

    assert summary.inserted == 0
    assert summary.duplicates == 1
    assert len(notifier.sent) == 1
