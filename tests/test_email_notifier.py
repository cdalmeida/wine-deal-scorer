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


def smtp_config(**overrides):
    values = {
        "host": "smtp.example.com",
        "port": 587,
        "user": "user@example.com",
        "password": "secret",
        "email_from": "from@example.com",
        "email_to": "to@example.com",
    }
    values.update(overrides)
    return SmtpConfig(**values)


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

    notifier = EmailNotifier(config=smtp_config(), smtp_factory=SMTP)
    result = notifier.send_offer(sample_offer())

    assert result.sent is True
    assert sent["host"] == "smtp.example.com"
    assert sent["port"] == 587
    assert sent["tls"] is True
    assert sent["login"] == ("user@example.com", "secret")
    assert sent["subject"] == "Wine Agent: New Last Bottle offer detected"
    assert sent["to"] == "to@example.com"


def test_email_notifier_missing_required_config_does_not_instantiate_smtp():
    calls = []

    def smtp_factory(host, port):
        calls.append((host, port))

    notifier = EmailNotifier(
        config=smtp_config(host=None, email_from=None, email_to=None),
        smtp_factory=smtp_factory,
    )

    result = notifier.send_offer(sample_offer())

    assert result.sent is False
    assert result.error == "Missing SMTP config: SMTP_HOST, NOTIFY_EMAIL_FROM, NOTIFY_EMAIL_TO"
    assert calls == []


def test_email_notifier_returns_error_when_starttls_fails():
    class SMTP:
        def __init__(self, host, port):
            pass

        def __enter__(self):
            return self

        def __exit__(self, exc_type, exc, tb):
            return False

        def starttls(self):
            raise RuntimeError("tls failed")

    notifier = EmailNotifier(config=smtp_config(), smtp_factory=SMTP)
    result = notifier.send_offer(sample_offer())

    assert result.sent is False
    assert result.error == "tls failed"


def test_email_notifier_returns_error_when_login_fails():
    class SMTP:
        def __init__(self, host, port):
            pass

        def __enter__(self):
            return self

        def __exit__(self, exc_type, exc, tb):
            return False

        def starttls(self):
            pass

        def login(self, user, password):
            raise RuntimeError("login failed")

    notifier = EmailNotifier(config=smtp_config(), smtp_factory=SMTP)
    result = notifier.send_offer(sample_offer())

    assert result.sent is False
    assert result.error == "login failed"


def test_email_notifier_returns_error_when_send_message_fails():
    class SMTP:
        def __init__(self, host, port):
            pass

        def __enter__(self):
            return self

        def __exit__(self, exc_type, exc, tb):
            return False

        def starttls(self):
            pass

        def login(self, user, password):
            pass

        def send_message(self, message):
            raise RuntimeError("send failed")

    notifier = EmailNotifier(config=smtp_config(), smtp_factory=SMTP)
    result = notifier.send_offer(sample_offer())

    assert result.sent is False
    assert result.error == "send failed"


def test_email_notifier_skips_login_without_credentials():
    sent = {}

    class SMTP:
        def __init__(self, host, port):
            pass

        def __enter__(self):
            return self

        def __exit__(self, exc_type, exc, tb):
            return False

        def starttls(self):
            pass

        def login(self, user, password):
            sent["login"] = (user, password)

        def send_message(self, message):
            sent["subject"] = message["Subject"]

    notifier = EmailNotifier(
        config=smtp_config(user=None, password=None),
        smtp_factory=SMTP,
    )
    result = notifier.send_offer(sample_offer())

    assert result.sent is True
    assert "login" not in sent
    assert sent["subject"] == "Wine Agent: New Last Bottle offer detected"


def test_email_notifier_sends_expected_headers_and_body():
    sent = {}

    class SMTP:
        def __init__(self, host, port):
            pass

        def __enter__(self):
            return self

        def __exit__(self, exc_type, exc, tb):
            return False

        def starttls(self):
            pass

        def login(self, user, password):
            pass

        def send_message(self, message):
            sent["message"] = message

    notifier = EmailNotifier(config=smtp_config(), smtp_factory=SMTP)
    result = notifier.send_offer(sample_offer())
    message = sent["message"]

    assert result.sent is True
    assert message["From"] == "from@example.com"
    assert message["To"] == "to@example.com"
    assert message["Subject"] == "Wine Agent: New Last Bottle offer detected"
    assert "Wine: 2021 Example Cabernet" in message.get_content()
    assert "A classic Napa Cabernet with cassis." in message.get_content()


def test_email_notifier_returns_error_for_malformed_header_value():
    calls = []

    def smtp_factory(host, port):
        calls.append((host, port))

    notifier = EmailNotifier(
        config=smtp_config(email_from="from@example.com\nBcc: other@example.com"),
        smtp_factory=smtp_factory,
    )

    result = notifier.send_offer(sample_offer())

    assert result.sent is False
    assert result.error is not None
    assert calls == []
