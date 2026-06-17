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
from wine_deal_scorer.db.database import Database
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


def test_run_once_retries_unnotified_duplicate_and_marks_notified(tmp_path):
    class Source:
        def fetch_offers(self):
            return [sample_offer()]

    class FailingNotifier:
        def send_offer(self, offer):
            return NotificationResult(sent=False, error="smtp unavailable")

    class SuccessfulNotifier:
        def __init__(self):
            self.sent = []

        def send_offer(self, offer):
            self.sent.append(offer)
            return NotificationResult(sent=True)

    config = sample_config(tmp_path)

    first_summary = run_once(config=config, sources=[Source()], notifier=FailingNotifier())
    stored_after_failure = Database(config.database_path).list_recent(limit=1)[0]
    successful_notifier = SuccessfulNotifier()
    retry_summary = run_once(
        config=config,
        sources=[Source()],
        notifier=successful_notifier,
    )
    stored_after_retry = Database(config.database_path).list_recent(limit=1)[0]

    assert first_summary == RunSummary(seen=1, inserted=1, duplicates=0, notified=0, errors=1)
    assert stored_after_failure["notified_at"] is None
    assert retry_summary == RunSummary(seen=1, inserted=0, duplicates=1, notified=1, errors=0)
    assert len(successful_notifier.sent) == 1
    assert stored_after_retry["notified_at"] is not None


def test_run_once_uses_insert_result_to_avoid_duplicate_notification(tmp_path, monkeypatch):
    class Source:
        def fetch_offers(self):
            return [sample_offer()]

    class FakeDatabase:
        def __init__(self, path):
            self.path = path

        def initialize(self):
            pass

        def insert_offer_result(self, offer):
            return 42, False

        def get_offer_by_source_id(self, source, source_offer_id):
            return {"id": 42, "notified_at": "2026-06-15T12:00:00+00:00"}

        def mark_notified(self, offer_id):
            raise AssertionError("duplicates must not be marked notified")

    class Notifier:
        def __init__(self):
            self.sent = []

        def send_offer(self, offer):
            self.sent.append(offer)
            return NotificationResult(sent=True)

    monkeypatch.setattr("wine_deal_scorer.app.Database", FakeDatabase)
    notifier = Notifier()

    summary = run_once(
        config=sample_config(tmp_path),
        sources=[Source()],
        notifier=notifier,
    )

    assert summary == RunSummary(seen=1, inserted=0, duplicates=1, notified=0, errors=0)
    assert notifier.sent == []


def test_run_once_counts_notifier_exception_as_error(tmp_path):
    class Source:
        def fetch_offers(self):
            return [sample_offer()]

    class Notifier:
        def send_offer(self, offer):
            raise RuntimeError("smtp unavailable")

    summary = run_once(
        config=sample_config(tmp_path),
        sources=[Source()],
        notifier=Notifier(),
    )

    assert summary == RunSummary(seen=1, inserted=1, duplicates=0, notified=0, errors=1)


def test_run_once_counts_unsent_notification_as_error(tmp_path):
    class Source:
        def fetch_offers(self):
            return [sample_offer()]

    class Notifier:
        def send_offer(self, offer):
            return NotificationResult(sent=False, error="missing recipient")

    summary = run_once(
        config=sample_config(tmp_path),
        sources=[Source()],
        notifier=Notifier(),
    )

    assert summary == RunSummary(seen=1, inserted=1, duplicates=0, notified=0, errors=1)


def test_run_once_counts_mark_notified_exception_as_error(tmp_path, monkeypatch):
    class Source:
        def fetch_offers(self):
            return [sample_offer()]

    class FakeDatabase:
        def __init__(self, path):
            self.path = path

        def initialize(self):
            pass

        def insert_offer_result(self, offer):
            return 42, True

        def mark_notified(self, offer_id):
            raise RuntimeError("database locked")

    class Notifier:
        def send_offer(self, offer):
            return NotificationResult(sent=True)

    monkeypatch.setattr("wine_deal_scorer.app.Database", FakeDatabase)

    summary = run_once(
        config=sample_config(tmp_path),
        sources=[Source()],
        notifier=Notifier(),
    )

    assert summary == RunSummary(seen=1, inserted=1, duplicates=0, notified=0, errors=1)
