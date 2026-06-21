# Gmail API Notifications Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Replace SMTP notifications with Gmail API delivery that sends alerts from the authenticated Gmail account back to itself.

**Architecture:** Extract OAuth, token validation, refresh, secure token persistence, and Gmail service construction into one shared provider. Both Gmail intake and a new Gmail API notifier use that provider, allowing one authenticated service per CLI run. Keep message formatting separate from transport and preserve the existing notification retry contract.

**Tech Stack:** Python 3.11+, Gmail API, `google-auth`, `google-auth-oauthlib`, `google-api-python-client`, RFC 2822 `EmailMessage`, URL-safe base64, pytest.

---

## File Structure

- Create `wine_deal_scorer/gmail_service.py`: shared scopes, OAuth/token lifecycle, service construction, and setup errors.
- Create `wine_deal_scorer/notify/email_formatting.py`: transport-independent offer email formatting.
- Create `wine_deal_scorer/notify/gmail_notifier.py`: self-addressed Gmail API delivery.
- Create `tests/test_gmail_service.py`: shared auth and token behavior.
- Create `tests/test_gmail_notifier.py`: profile lookup, message encoding, sending, and failures.
- Modify `wine_deal_scorer/sources/gmail_offers.py`: consume the shared service provider and retain only intake/parsing behavior.
- Modify `wine_deal_scorer/config.py`: remove SMTP configuration and default the notification channel to Gmail.
- Modify `main.py`: create one shared Gmail provider and use it for intake and notifications.
- Modify `tests/test_gmail_offers.py`: inject a fake provider instead of a raw service.
- Modify `tests/test_config.py`: remove SMTP expectations and validate Gmail-only configuration.
- Modify `tests/test_cli.py`: verify Gmail notifier wiring and test-notification behavior.
- Delete `wine_deal_scorer/notify/email_notifier.py`: remove SMTP transport after formatting moves.
- Delete `tests/test_email_notifier.py`: replace SMTP tests with formatting and Gmail notifier tests.
- Modify `.env.example`: remove SMTP variables.
- Modify `config.yaml.example`: use notification channel `gmail`.
- Modify `README.md`: document Gmail send authorization and token migration.

### Task 1: Shared Gmail OAuth And Service Provider

**Files:**
- Create: `wine_deal_scorer/gmail_service.py`
- Create: `tests/test_gmail_service.py`
- Modify: `wine_deal_scorer/sources/gmail_offers.py`
- Modify: `tests/test_gmail_offers.py`

- [ ] **Step 1: Write failing shared-service tests**

Create `tests/test_gmail_service.py` with focused fakes:

```python
import json
import stat
from pathlib import Path

import pytest

from wine_deal_scorer.gmail_service import (
    GMAIL_SCOPES,
    GmailAuthorizationError,
    GmailServiceProvider,
)


class FakeCredentials:
    def __init__(
        self,
        *,
        valid=True,
        expired=False,
        refresh_token=None,
        has_required_scopes=True,
    ):
        self.valid = valid
        self.expired = expired
        self.refresh_token = refresh_token
        self.has_required_scopes = has_required_scopes
        self.refresh_calls = 0

    def has_scopes(self, scopes):
        assert scopes == GMAIL_SCOPES
        return self.has_required_scopes

    def refresh(self, request):
        self.refresh_calls += 1
        self.valid = True

    def to_json(self):
        return json.dumps({"scopes": GMAIL_SCOPES})


def test_provider_builds_and_caches_service(tmp_path):
    token_path = tmp_path / "credentials" / "gmail_token.json"
    token_path.parent.mkdir()
    token_path.write_text("{}", encoding="utf-8")
    credentials = FakeCredentials()
    built = []

    provider = GmailServiceProvider(
        client_secret_path=tmp_path / "client.json",
        token_path=token_path,
        credentials_loader=lambda path, scopes: credentials,
        service_builder=lambda name, version, credentials: built.append(
            (name, version, credentials)
        )
        or object(),
    )

    first = provider.get_service()
    second = provider.get_service()

    assert first is second
    assert built == [("gmail", "v1", credentials)]


def test_provider_rejects_token_missing_send_scope(tmp_path):
    token_path = tmp_path / "gmail_token.json"
    token_path.write_text("{}", encoding="utf-8")
    credentials = FakeCredentials(has_required_scopes=False)
    provider = GmailServiceProvider(
        client_secret_path=tmp_path / "client.json",
        token_path=token_path,
        credentials_loader=lambda path, scopes: credentials,
    )

    with pytest.raises(GmailAuthorizationError, match="delete.*gmail_token.json"):
        provider.get_service()


def test_provider_refreshes_and_rewrites_token_privately(tmp_path):
    token_path = tmp_path / "credentials" / "gmail_token.json"
    token_path.parent.mkdir()
    token_path.write_text("{}", encoding="utf-8")
    credentials = FakeCredentials(
        valid=False,
        expired=True,
        refresh_token="refresh-token",
    )
    provider = GmailServiceProvider(
        client_secret_path=tmp_path / "client.json",
        token_path=token_path,
        credentials_loader=lambda path, scopes: credentials,
        request_factory=lambda: object(),
        service_builder=lambda *args, **kwargs: object(),
    )

    provider.get_service()

    assert credentials.refresh_calls == 1
    assert json.loads(token_path.read_text(encoding="utf-8"))["scopes"] == GMAIL_SCOPES
    assert stat.S_IMODE(token_path.stat().st_mode) == 0o600


def test_provider_reports_missing_client_file_before_oauth(tmp_path):
    provider = GmailServiceProvider(
        client_secret_path=tmp_path / "missing.json",
        token_path=tmp_path / "missing-token.json",
    )

    with pytest.raises(GmailAuthorizationError, match="OAuth client file not found"):
        provider.get_service()
```

- [ ] **Step 2: Run the new tests and verify RED**

Run:

```bash
.venv/bin/python -m pytest tests/test_gmail_service.py -v
```

Expected: collection fails with `ModuleNotFoundError: No module named 'wine_deal_scorer.gmail_service'`.

- [ ] **Step 3: Implement the shared Gmail provider**

Create `wine_deal_scorer/gmail_service.py`:

```python
from __future__ import annotations

import os
import tempfile
from collections.abc import Callable
from pathlib import Path
from typing import Any

from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow
from googleapiclient.discovery import build


GMAIL_SCOPES = [
    "https://www.googleapis.com/auth/gmail.readonly",
    "https://www.googleapis.com/auth/gmail.send",
]


class GmailAuthorizationError(RuntimeError):
    pass


class GmailServiceProvider:
    def __init__(
        self,
        client_secret_path: Path,
        token_path: Path,
        *,
        credentials_loader: Callable[..., Any] = Credentials.from_authorized_user_file,
        flow_factory: Callable[..., Any] = InstalledAppFlow.from_client_secrets_file,
        request_factory: Callable[[], Any] = Request,
        service_builder: Callable[..., Any] = build,
    ):
        self.client_secret_path = client_secret_path
        self.token_path = token_path
        self.credentials_loader = credentials_loader
        self.flow_factory = flow_factory
        self.request_factory = request_factory
        self.service_builder = service_builder
        self._service = None

    def get_service(self):
        if self._service is None:
            credentials = self._load_credentials()
            self._service = self.service_builder(
                "gmail",
                "v1",
                credentials=credentials,
                cache_discovery=False,
            )
        return self._service

    def _load_credentials(self):
        credentials = None
        if self.token_path.exists():
            credentials = self.credentials_loader(str(self.token_path), GMAIL_SCOPES)
            if not credentials.has_scopes(GMAIL_SCOPES):
                raise GmailAuthorizationError(
                    f"{self.token_path} is missing Gmail send access; "
                    f"delete {self.token_path} and run the command again to reauthorize"
                )

        if credentials and credentials.valid:
            return credentials

        if credentials and credentials.expired and credentials.refresh_token:
            credentials.refresh(self.request_factory())
        else:
            if not self.client_secret_path.exists():
                raise GmailAuthorizationError(
                    f"OAuth client file not found: {self.client_secret_path}"
                )
            flow = self.flow_factory(str(self.client_secret_path), GMAIL_SCOPES)
            credentials = flow.run_local_server(port=0)

        _write_private_token(self.token_path, credentials.to_json())
        return credentials


def _write_private_token(token_path: Path, token_json: str) -> None:
    should_chmod_parent = (
        not token_path.parent.exists() or token_path.parent.name == "credentials"
    )
    token_path.parent.mkdir(parents=True, exist_ok=True)
    if should_chmod_parent:
        _chmod_where_possible(token_path.parent, 0o700)
    fd = None
    temp_path = None
    try:
        fd, temp_name = tempfile.mkstemp(
            dir=token_path.parent,
            prefix=f".{token_path.name}.",
            suffix=".tmp",
        )
        temp_path = Path(temp_name)
        os.fchmod(fd, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as token_file:
            fd = None
            token_file.write(token_json)
            token_file.flush()
            os.fsync(token_file.fileno())
        os.replace(temp_path, token_path)
        temp_path = None
        _chmod_where_possible(token_path, 0o600)
        _fsync_dir_where_possible(token_path.parent)
    finally:
        if fd is not None:
            os.close(fd)
        if temp_path is not None:
            _unlink_where_possible(temp_path)


def _chmod_where_possible(path: Path, mode: int) -> None:
    try:
        path.chmod(mode)
    except OSError:
        pass


def _fsync_dir_where_possible(path: Path) -> None:
    try:
        fd = os.open(path, os.O_RDONLY)
    except OSError:
        return
    try:
        os.fsync(fd)
    except OSError:
        pass
    finally:
        os.close(fd)


def _unlink_where_possible(path: Path) -> None:
    try:
        path.unlink()
    except (FileNotFoundError, OSError):
        pass
```

When adapting the test’s `service_builder`, accept `cache_discovery=False` in the
fake or assert it explicitly.

- [ ] **Step 4: Run shared-service tests and verify GREEN**

Run:

```bash
.venv/bin/python -m pytest tests/test_gmail_service.py -v
```

Expected: all shared Gmail service tests pass.

- [ ] **Step 5: Migrate Gmail intake to the provider**

In `wine_deal_scorer/sources/gmail_offers.py`:

- remove Google OAuth imports, `SCOPES`, `_build_service`, and token helper functions;
- import `GmailServiceProvider`;
- change the constructor to:

```python
class GmailOfferClient:
    def __init__(self, query: str, service_provider: GmailServiceProvider):
        self.query = query
        self.service_provider = service_provider

    def fetch_offers(self) -> list[Offer]:
        service = self.service_provider.get_service()
        # retain the existing messages.list/messages.get logic unchanged
```

Update `test_gmail_client_fetches_messages_with_injected_service` in
`tests/test_gmail_offers.py` to inject:

```python
class ServiceProvider:
    def get_service(self):
        return Service()

client = GmailOfferClient(
    query="from:lastbottlewines.com newer_than:7d",
    service_provider=ServiceProvider(),
)
```

Move the existing private-token permission assertions from
`tests/test_gmail_offers.py` into `tests/test_gmail_service.py`.

- [ ] **Step 6: Run Gmail service and intake tests**

Run:

```bash
.venv/bin/python -m pytest tests/test_gmail_service.py tests/test_gmail_offers.py -v
```

Expected: all tests pass.

- [ ] **Step 7: Commit**

```bash
git add wine_deal_scorer/gmail_service.py wine_deal_scorer/sources/gmail_offers.py tests/test_gmail_service.py tests/test_gmail_offers.py
git commit -m "refactor: share gmail oauth service"
```

### Task 2: Transport-Independent Formatting And Gmail API Notifier

**Files:**
- Create: `wine_deal_scorer/notify/email_formatting.py`
- Create: `wine_deal_scorer/notify/gmail_notifier.py`
- Create: `tests/test_gmail_notifier.py`
- Delete: `wine_deal_scorer/notify/email_notifier.py`
- Delete: `tests/test_email_notifier.py`

- [ ] **Step 1: Write failing formatter and notifier tests**

Create `tests/test_gmail_notifier.py`:

```python
import base64
from datetime import UTC, datetime
from email import message_from_bytes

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


def test_format_offer_email_contains_offer_summary():
    subject, body = format_offer_email(sample_offer())

    assert subject == "Wine Agent: New Last Bottle offer detected"
    assert "Wine: 2021 Example Cabernet" in body
    assert "Price: $59.95" in body
    assert "Free shipping on 2+" in body
    assert "https://example.com/offer" in body


def test_gmail_notifier_sends_from_authenticated_account_to_itself():
    sent = {}

    class Messages:
        def send(self, userId, body):
            sent["user_id"] = userId
            sent["body"] = body
            return ExecuteResult({"id": "sent-message"})

    class Users:
        def getProfile(self, userId):
            assert userId == "me"
            return ExecuteResult({"emailAddress": "owner@example.com"})

        def messages(self):
            return Messages()

    class Service:
        def users(self):
            return Users()

    class Provider:
        def get_service(self):
            return Service()

    result = GmailApiNotifier(Provider()).send_offer(sample_offer())
    decoded = base64.urlsafe_b64decode(sent["body"]["raw"])
    message = message_from_bytes(decoded)

    assert result.sent is True
    assert sent["user_id"] == "me"
    assert message["From"] == "owner@example.com"
    assert message["To"] == "owner@example.com"
    assert message["Subject"] == "Wine Agent: New Last Bottle offer detected"
    assert "Wine: 2021 Example Cabernet" in message.get_payload()


def test_gmail_notifier_returns_unsent_result_for_profile_failure():
    class Users:
        def getProfile(self, userId):
            return ExecuteResult(RuntimeError("profile failed"))

    class Service:
        def users(self):
            return Users()

    class Provider:
        def get_service(self):
            return Service()

    result = GmailApiNotifier(Provider()).send_offer(sample_offer())

    assert result.sent is False
    assert result.error == "profile failed"


def test_gmail_notifier_returns_unsent_result_for_send_failure():
    class Messages:
        def send(self, userId, body):
            return ExecuteResult(RuntimeError("send failed"))

    class Users:
        def getProfile(self, userId):
            return ExecuteResult({"emailAddress": "owner@example.com"})

        def messages(self):
            return Messages()

    class Service:
        def users(self):
            return Users()

    class Provider:
        def get_service(self):
            return Service()

    result = GmailApiNotifier(Provider()).send_offer(sample_offer())

    assert result.sent is False
    assert result.error == "send failed"
```

- [ ] **Step 2: Run notifier tests and verify RED**

Run:

```bash
.venv/bin/python -m pytest tests/test_gmail_notifier.py -v
```

Expected: collection fails because `email_formatting` and `gmail_notifier` do
not exist.

- [ ] **Step 3: Move formatting into its own module**

Create `wine_deal_scorer/notify/email_formatting.py`:

```python
from __future__ import annotations

from wine_deal_scorer.models import Offer


def format_offer_email(offer: Offer) -> tuple[str, str]:
    source_label = offer.source.replace("_", " ").title()
    subject = f"Wine Agent: New {source_label} offer detected"
    price = "unknown" if offer.offer_price is None else f"${offer.offer_price:.2f}"
    body = "\n".join(
        [
            f"New {source_label} offer detected",
            "",
            f"Wine: {offer.display_name}",
            f"Source: {offer.source}",
            f"Price: {price}",
            f"Shipping: {offer.shipping_terms or 'unknown'}",
            f"URL: {offer.url or 'not found'}",
            f"Detected: {offer.detected_at.isoformat()}",
            "",
            "Snippet:",
            offer.raw_snippet,
        ]
    )
    return subject, body
```

- [ ] **Step 4: Implement Gmail API sending**

Create `wine_deal_scorer/notify/gmail_notifier.py`:

```python
from __future__ import annotations

import base64
from email.message import EmailMessage

from wine_deal_scorer.gmail_service import GmailServiceProvider
from wine_deal_scorer.models import NotificationResult, Offer
from wine_deal_scorer.notify.email_formatting import format_offer_email


class GmailApiNotifier:
    def __init__(self, service_provider: GmailServiceProvider):
        self.service_provider = service_provider

    def send_offer(self, offer: Offer) -> NotificationResult:
        try:
            service = self.service_provider.get_service()
            profile = service.users().getProfile(userId="me").execute()
            email_address = profile["emailAddress"]
            subject, body = format_offer_email(offer)

            message = EmailMessage()
            message["Subject"] = subject
            message["From"] = email_address
            message["To"] = email_address
            message.set_content(body)
            raw = base64.urlsafe_b64encode(message.as_bytes()).decode("ascii")

            service.users().messages().send(
                userId="me",
                body={"raw": raw},
            ).execute()
        except Exception as exc:
            return NotificationResult(sent=False, error=str(exc))
        return NotificationResult(sent=True)
```

Delete `wine_deal_scorer/notify/email_notifier.py`. Delete SMTP-specific tests
and retain their formatting assertion in `tests/test_gmail_notifier.py`.

- [ ] **Step 5: Run notifier tests and verify GREEN**

Run:

```bash
.venv/bin/python -m pytest tests/test_gmail_notifier.py -v
```

Expected: all formatter and Gmail notifier tests pass.

- [ ] **Step 6: Commit**

```bash
git add wine_deal_scorer/notify tests/test_gmail_notifier.py tests/test_email_notifier.py
git commit -m "feat: send notifications through gmail api"
```

### Task 3: Remove SMTP Configuration

**Files:**
- Modify: `wine_deal_scorer/config.py`
- Modify: `tests/test_config.py`
- Modify: `.env.example`
- Modify: `config.yaml.example`

- [ ] **Step 1: Update config tests first**

In `tests/test_config.py`:

- remove SMTP variables from `CONFIG_ENV_VARS`;
- remove SMTP environment setup and assertions;
- assert `config.notifications.channel == "gmail"`;
- add:

```python
def test_load_config_defaults_notification_channel_to_gmail(tmp_path):
    config_path = tmp_path / "config.yaml"
    config_path.write_text("", encoding="utf-8")

    config = load_config(config_path)

    assert config.notifications.channel == "gmail"
```

Remove `test_load_config_rejects_invalid_smtp_port`.

- [ ] **Step 2: Run config tests and verify RED**

Run:

```bash
.venv/bin/python -m pytest tests/test_config.py -v
```

Expected: the new default-channel assertion fails because the current default
is `email`, and existing code still exposes `smtp`.

- [ ] **Step 3: Remove SMTP config from production**

In `wine_deal_scorer/config.py`:

- delete `SmtpConfig`;
- delete `_parse_smtp_port`;
- remove `smtp` from `AppConfig`;
- remove the `smtp=SmtpConfig(...)` block from `load_config`;
- change:

```python
@dataclass(frozen=True)
class NotificationConfig:
    enabled: bool = False
    channel: str = "gmail"
```

and:

```python
channel=str(notifications.get("channel", "gmail"))
```

Replace `.env.example` with:

```text
GMAIL_CLIENT_SECRET_PATH=credentials/gmail_client_secret.json
GMAIL_TOKEN_PATH=credentials/gmail_token.json
```

Set in `config.yaml.example`:

```yaml
notifications:
  enabled: false
  channel: gmail
```

- [ ] **Step 4: Run config tests and verify GREEN**

Run:

```bash
.venv/bin/python -m pytest tests/test_config.py -v
```

Expected: all config tests pass.

- [ ] **Step 5: Commit**

```bash
git add wine_deal_scorer/config.py tests/test_config.py .env.example config.yaml.example
git commit -m "refactor: remove smtp configuration"
```

### Task 4: Wire Shared Gmail Service Into The CLI

**Files:**
- Modify: `main.py`
- Modify: `tests/test_cli.py`

- [ ] **Step 1: Replace CLI fixtures and write failing wiring tests**

Update imports and `sample_config` in `tests/test_cli.py` to remove
`SmtpConfig`, use `NotificationConfig(channel="gmail")`, and retain
`GmailConfig`.

Add a provider/notifier wiring test:

```python
def test_cli_run_once_shares_gmail_provider_for_source_and_notifier(
    tmp_path, monkeypatch
):
    import main as cli

    config = replace(
        sample_config(tmp_path),
        sources=SourceConfig(
            last_bottle=LastBottleConfig(enabled=False, url="https://example.com"),
            gmail=GmailSourceConfig(enabled=True, query="from:lastbottlewines.com"),
        ),
        notifications=NotificationConfig(enabled=True, channel="gmail"),
    )
    providers = []
    source_providers = []
    notifier_providers = []

    class Provider:
        def __init__(self, client_secret_path, token_path):
            providers.append(self)

    class GmailSource:
        def __init__(self, query, service_provider):
            source_providers.append(service_provider)

    class Notifier:
        def __init__(self, service_provider):
            notifier_providers.append(service_provider)

    monkeypatch.setattr(cli, "GmailServiceProvider", Provider)
    monkeypatch.setattr(cli, "GmailOfferClient", GmailSource)
    monkeypatch.setattr(cli, "GmailApiNotifier", Notifier)
    monkeypatch.setattr(cli, "load_config", lambda path: config)
    monkeypatch.setattr(
        cli,
        "run_once",
        lambda **kwargs: RunSummary(0, 0, 0, 0, 0),
    )
    monkeypatch.setattr(sys, "argv", ["main.py", "run-once"])

    assert cli.main() == 0
    assert len(providers) == 1
    assert source_providers == providers
    assert notifier_providers == providers
```

Replace the SMTP-oriented test-notification tests with:

```python
def test_cli_test_notification_sends_with_gmail_notifier(
    tmp_path, monkeypatch, capsys
):
    import main as cli

    class Provider:
        def __init__(self, client_secret_path, token_path):
            pass

    class Notifier:
        def __init__(self, service_provider):
            pass

        def send_offer(self, offer):
            return NotificationResult(sent=True)

    monkeypatch.setattr(cli, "GmailServiceProvider", Provider)
    monkeypatch.setattr(cli, "GmailApiNotifier", Notifier)
    monkeypatch.setattr(cli, "load_config", lambda path: sample_config(tmp_path))
    monkeypatch.setattr(sys, "argv", ["main.py", "test-notification"])

    assert cli.main() == 0
    assert "test notification sent" in capsys.readouterr().out


def test_cli_test_notification_reports_gmail_failure(
    tmp_path, monkeypatch, capsys
):
    import main as cli

    class Provider:
        def __init__(self, client_secret_path, token_path):
            pass

    class Notifier:
        def __init__(self, service_provider):
            pass

        def send_offer(self, offer):
            return NotificationResult(sent=False, error="reauthorization required")

    monkeypatch.setattr(cli, "GmailServiceProvider", Provider)
    monkeypatch.setattr(cli, "GmailApiNotifier", Notifier)
    monkeypatch.setattr(cli, "load_config", lambda path: sample_config(tmp_path))
    monkeypatch.setattr(sys, "argv", ["main.py", "test-notification"])

    assert cli.main() == 1
    assert "not sent: reauthorization required" in capsys.readouterr().out
```

- [ ] **Step 2: Run CLI tests and verify RED**

Run:

```bash
.venv/bin/python -m pytest tests/test_cli.py -v
```

Expected: import or attribute failures because `main.py` still uses
`EmailNotifier` and SMTP config.

- [ ] **Step 3: Implement shared provider wiring**

At module scope in `main.py`, import:

```python
from wine_deal_scorer.gmail_service import GmailServiceProvider
from wine_deal_scorer.notify.email_formatting import format_offer_email
from wine_deal_scorer.notify.gmail_notifier import GmailApiNotifier
from wine_deal_scorer.sources.gmail_offers import GmailOfferClient
```

Add:

```python
def _gmail_provider(config):
    return GmailServiceProvider(
        client_secret_path=config.gmail.client_secret_path,
        token_path=config.gmail.token_path,
    )
```

For `run-once`, create the provider only when Gmail intake or notifications are
enabled:

```python
gmail_provider = None
if config.sources.gmail.enabled or config.notifications.enabled:
    gmail_provider = _gmail_provider(config)

sources = []
if config.sources.last_bottle.enabled:
    sources.append(LastBottleClient(config.sources.last_bottle.url))
if config.sources.gmail.enabled:
    sources.append(
        GmailOfferClient(
            query=config.sources.gmail.query,
            service_provider=gmail_provider,
        )
    )

notifier = (
    GmailApiNotifier(gmail_provider)
    if config.notifications.enabled
    else None
)
```

For `test-notification`, replace SMTP construction with:

```python
notifier = GmailApiNotifier(_gmail_provider(config))
result = notifier.send_offer(offer)
if result.sent:
    print("test notification sent")
    return 0
subject, body = format_offer_email(offer)
print(subject)
print(body)
print(f"not sent: {result.error}")
return 1
```

- [ ] **Step 4: Run CLI tests and verify GREEN**

Run:

```bash
.venv/bin/python -m pytest tests/test_cli.py -v
```

Expected: all CLI tests pass.

- [ ] **Step 5: Run orchestration tests**

Run:

```bash
.venv/bin/python -m pytest tests/test_app.py tests/test_cli.py -v
```

Expected: notification retry/orchestration and CLI tests pass.

- [ ] **Step 6: Commit**

```bash
git add main.py tests/test_cli.py
git commit -m "feat: wire gmail api notifications"
```

### Task 5: Documentation, Local Migration, And Full Verification

**Files:**
- Modify: `README.md`
- Verify: `config.yaml` remains local-only and is not committed.

- [ ] **Step 1: Update README**

Replace the SMTP notification section with:

```markdown
## Gmail Notifications

The app uses the same Google OAuth client for intake and notification delivery.
The OAuth consent screen must allow:

```text
https://www.googleapis.com/auth/gmail.readonly
https://www.googleapis.com/auth/gmail.send
```

Alerts are sent from the authenticated Gmail account back to itself.

If `credentials/gmail_token.json` was created before `gmail.send` was added,
remove it and run the app again:

```bash
rm credentials/gmail_token.json
python main.py test-notification
```

The browser consent flow creates a replacement token containing both scopes.
No SMTP credentials or app password are required.
```

Also state that `notifications.enabled: true` enables delivery.

- [ ] **Step 2: Run the full automated suite**

Run:

```bash
.venv/bin/python -m pytest -v
```

Expected: all tests pass with zero failures.

- [ ] **Step 3: Run static CLI and diff checks**

Run:

```bash
.venv/bin/python main.py --help
git diff --check
git status -sb
```

Expected:

- CLI lists `run-once`, `list-recent`, and `test-notification`;
- `git diff --check` exits zero;
- only intended tracked changes plus the user's untracked `config.yaml` appear.

- [ ] **Step 4: Commit documentation**

```bash
git add README.md
git commit -m "docs: explain gmail notification authorization"
```

- [ ] **Step 5: Reauthorize the local token**

Do not delete the token automatically. Tell the user to run:

```bash
mv credentials/gmail_token.json credentials/gmail_token.readonly.backup.json
.venv/bin/python main.py test-notification
```

Expected:

- browser consent requests Gmail read and send access;
- `credentials/gmail_token.json` is recreated;
- CLI prints `test notification sent`;
- the authenticated Gmail inbox receives the self-addressed test message.

- [ ] **Step 6: Enable notifications locally after the test succeeds**

Patch the ignored local `config.yaml` only:

```yaml
notifications:
  enabled: true
  channel: gmail
```

Run:

```bash
.venv/bin/python main.py run-once
```

Expected: existing notified offers are not resent; any new or previously
unnotified offer is sent and marked notified. If all current offers are
duplicates and unnotified, the current retry behavior may send them once.

- [ ] **Step 7: Final verification and branch review**

Run:

```bash
.venv/bin/python -m pytest -v
git diff --check
git log --oneline --decorate -6
git status -sb
```

Expected: tests pass, diff check is clean, commits are scoped, and
`config.yaml` remains untracked.
