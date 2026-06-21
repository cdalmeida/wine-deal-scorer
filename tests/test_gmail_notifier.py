import base64
from datetime import UTC, datetime
from email import message_from_bytes
from email.policy import default

import pytest

from wine_deal_scorer.models import Offer
from wine_deal_scorer.notify.email_formatting import format_offer_email
from wine_deal_scorer.notify.gmail_notifier import GmailApiNotifier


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


class ExecuteResult:
    def __init__(self, value):
        self.value = value

    def execute(self):
        if isinstance(self.value, Exception):
            raise self.value
        return self.value


class RecordingService:
    def __init__(
        self,
        *,
        profile=None,
        profile_error=None,
        send_error=None,
    ):
        self.profile = (
            {"emailAddress": "owner@example.com"} if profile is None else profile
        )
        self.profile_error = profile_error
        self.send_error = send_error
        self.profile_calls = []
        self.send_calls = []

    def users(self):
        return self

    def getProfile(self, **kwargs):
        self.profile_calls.append(kwargs)
        return ExecuteResult(self.profile_error or self.profile)

    def messages(self):
        return self

    def send(self, **kwargs):
        self.send_calls.append(kwargs)
        return ExecuteResult(self.send_error or {"id": "sent-message"})


class Provider:
    def __init__(self, service):
        self.service = service
        self.calls = 0

    def get_service(self):
        self.calls += 1
        return self.service


def test_format_offer_email_preserves_offer_summary():
    subject, body = format_offer_email(sample_offer())

    assert subject == "Wine Agent: New Last Bottle offer detected"
    assert body == "\n".join(
        [
            "New Last Bottle offer detected",
            "",
            "Wine: 2021 Example Cabernet",
            "Source: last_bottle",
            "Price: $59.95",
            "Shipping: Free shipping on 2+",
            "URL: https://example.com/offer",
            "Detected: 2026-06-15T16:30:00+00:00",
            "",
            "Snippet:",
            "A classic Napa Cabernet with cassis.",
        ]
    )


def test_gmail_notifier_sends_from_authenticated_account_to_itself():
    service = RecordingService()
    provider = Provider(service)

    result = GmailApiNotifier(provider).send_offer(sample_offer())

    assert result.sent is True
    assert result.error is None
    assert provider.calls == 1
    assert service.profile_calls == [{"userId": "me"}]
    assert len(service.send_calls) == 1

    send_call = service.send_calls[0]
    assert send_call["userId"] == "me"
    assert send_call["body"].keys() == {"raw"}

    decoded = base64.urlsafe_b64decode(send_call["body"]["raw"])
    message = message_from_bytes(decoded, policy=default)
    assert message["From"] == "owner@example.com"
    assert message["To"] == "owner@example.com"
    assert message["Subject"] == "Wine Agent: New Last Bottle offer detected"
    assert message.get_content() == (
        "New Last Bottle offer detected\n"
        "\n"
        "Wine: 2021 Example Cabernet\n"
        "Source: last_bottle\n"
        "Price: $59.95\n"
        "Shipping: Free shipping on 2+\n"
        "URL: https://example.com/offer\n"
        "Detected: 2026-06-15T16:30:00+00:00\n"
        "\n"
        "Snippet:\n"
        "A classic Napa Cabernet with cassis.\n"
    )


def test_gmail_notifier_returns_unsent_result_for_profile_failure():
    service = RecordingService(profile_error=RuntimeError("profile failed"))

    result = GmailApiNotifier(Provider(service)).send_offer(sample_offer())

    assert result.sent is False
    assert result.error == "profile failed"
    assert service.send_calls == []


def test_gmail_notifier_returns_unsent_result_for_send_failure():
    service = RecordingService(send_error=RuntimeError("send failed"))

    result = GmailApiNotifier(Provider(service)).send_offer(sample_offer())

    assert result.sent is False
    assert result.error == "send failed"


@pytest.mark.parametrize(
    ("profile", "expected_error"),
    [
        ({}, "'emailAddress'"),
        ({"emailAddress": "owner@example.com\nBcc: other@example.com"}, "header"),
    ],
)
def test_gmail_notifier_returns_unsent_result_for_invalid_profile_address(
    profile,
    expected_error,
):
    service = RecordingService(profile=profile)

    result = GmailApiNotifier(Provider(service)).send_offer(sample_offer())

    assert result.sent is False
    assert expected_error.lower() in result.error.lower()
    assert service.send_calls == []


def test_gmail_notifier_returns_unsent_result_for_formatting_failure(monkeypatch):
    def fail_formatting(offer):
        raise RuntimeError("formatting failed")

    monkeypatch.setattr(
        "wine_deal_scorer.notify.gmail_notifier.format_offer_email",
        fail_formatting,
    )
    service = RecordingService()

    result = GmailApiNotifier(Provider(service)).send_offer(sample_offer())

    assert result.sent is False
    assert result.error == "formatting failed"
    assert service.send_calls == []


def test_gmail_notifier_returns_unsent_result_for_encoding_failure(monkeypatch):
    def fail_encoding(message):
        raise RuntimeError("encoding failed")

    monkeypatch.setattr(
        "wine_deal_scorer.notify.gmail_notifier.base64.urlsafe_b64encode",
        fail_encoding,
    )
    service = RecordingService()

    result = GmailApiNotifier(Provider(service)).send_offer(sample_offer())

    assert result.sent is False
    assert result.error == "encoding failed"
    assert service.send_calls == []
