import subprocess
import sys
from dataclasses import replace
from pathlib import Path

import pytest

from wine_deal_scorer.app import RunSummary
from wine_deal_scorer.config import (
    AppConfig,
    GmailConfig,
    GmailSourceConfig,
    LastBottleConfig,
    NotificationConfig,
    SourceConfig,
)
from wine_deal_scorer.models import NotificationResult


def test_cli_help_runs():
    result = subprocess.run(
        [sys.executable, "main.py", "--help"],
        capture_output=True,
        text=True,
        check=False,
    )

    assert result.returncode == 0
    assert "run-once" in result.stdout
    assert "list-recent" in result.stdout
    assert "test-notification" in result.stdout


def sample_config(tmp_path):
    return AppConfig(
        database_path=tmp_path / "wine.sqlite3",
        sources=SourceConfig(
            last_bottle=LastBottleConfig(enabled=False, url="https://example.com"),
            gmail=GmailSourceConfig(enabled=False, query="from:lastbottlewines.com"),
        ),
        notifications=NotificationConfig(enabled=False, channel="gmail"),
        gmail=GmailConfig(
            client_secret_path=Path("credentials/client.json"),
            token_path=Path("credentials/token.json"),
        ),
    )


def test_cli_run_once_returns_nonzero_when_summary_has_errors(tmp_path, monkeypatch, capsys):
    import main as cli

    monkeypatch.setattr(sys, "argv", ["main.py", "run-once"])
    monkeypatch.setattr(cli, "load_config", lambda config_path: sample_config(tmp_path))
    monkeypatch.setattr(
        cli,
        "run_once",
        lambda *, config, sources, notifier: RunSummary(
            seen=1,
            inserted=1,
            duplicates=0,
            notified=0,
            errors=1,
        ),
    )

    exit_code = cli.main()

    assert exit_code == 1
    assert "seen=1 inserted=1 duplicates=0 notified=0 errors=1" in capsys.readouterr().out


def test_cli_run_once_does_not_create_gmail_provider_when_gmail_features_are_disabled(
    tmp_path, monkeypatch
):
    import main as cli

    config = replace(
        sample_config(tmp_path),
        sources=replace(
            sample_config(tmp_path).sources,
            last_bottle=LastBottleConfig(enabled=True, url="https://lastbottle.example"),
        ),
    )
    last_bottle_urls = []
    captured = {}

    class UnexpectedProvider:
        def __init__(self, *args, **kwargs):
            raise AssertionError("Gmail provider must not be created")

    class FakeLastBottleClient:
        def __init__(self, url):
            last_bottle_urls.append(url)

    def fake_run_once(*, config, sources, notifier):
        captured["sources"] = sources
        captured["notifier"] = notifier
        return RunSummary(0, 0, 0, 0, 0)

    monkeypatch.setattr(sys, "argv", ["main.py", "run-once"])
    monkeypatch.setattr(cli, "load_config", lambda config_path: config)
    monkeypatch.setattr(cli, "GmailServiceProvider", UnexpectedProvider)
    monkeypatch.setattr(cli, "LastBottleClient", FakeLastBottleClient)
    monkeypatch.setattr(cli, "run_once", fake_run_once)

    assert cli.main() == 0
    assert last_bottle_urls == ["https://lastbottle.example"]
    assert len(captured["sources"]) == 1
    assert isinstance(captured["sources"][0], FakeLastBottleClient)
    assert captured["notifier"] is None


@pytest.mark.parametrize(
    ("gmail_source_enabled", "notifications_enabled"),
    [(True, False), (False, True)],
)
def test_cli_run_once_creates_one_provider_when_either_gmail_feature_is_enabled(
    tmp_path,
    monkeypatch,
    gmail_source_enabled,
    notifications_enabled,
):
    import main as cli

    base_config = sample_config(tmp_path)
    config = replace(
        base_config,
        sources=replace(
            base_config.sources,
            gmail=replace(
                base_config.sources.gmail,
                enabled=gmail_source_enabled,
            ),
        ),
        notifications=replace(
            base_config.notifications,
            enabled=notifications_enabled,
        ),
    )
    providers = []
    captured = {}

    class FakeProvider:
        def __init__(self, client_secret_path, token_path):
            self.client_secret_path = client_secret_path
            self.token_path = token_path
            providers.append(self)

    class FakeGmailOfferClient:
        def __init__(self, query, service_provider):
            self.query = query
            self.service_provider = service_provider

    class FakeNotifier:
        def __init__(self, service_provider):
            self.service_provider = service_provider

    def fake_run_once(*, config, sources, notifier):
        captured["sources"] = sources
        captured["notifier"] = notifier
        return RunSummary(0, 0, 0, 0, 0)

    monkeypatch.setattr(sys, "argv", ["main.py", "run-once"])
    monkeypatch.setattr(cli, "load_config", lambda config_path: config)
    monkeypatch.setattr(cli, "GmailServiceProvider", FakeProvider)
    monkeypatch.setattr(cli, "GmailOfferClient", FakeGmailOfferClient)
    monkeypatch.setattr(cli, "GmailApiNotifier", FakeNotifier)
    monkeypatch.setattr(cli, "run_once", fake_run_once)

    assert cli.main() == 0
    assert len(providers) == 1
    assert providers[0].client_secret_path == config.gmail.client_secret_path
    assert providers[0].token_path == config.gmail.token_path
    assert bool(captured["sources"]) is gmail_source_enabled
    assert (captured["notifier"] is not None) is notifications_enabled


def test_cli_run_once_shares_provider_between_gmail_source_and_notifier(
    tmp_path, monkeypatch
):
    import main as cli

    base_config = sample_config(tmp_path)
    config = replace(
        base_config,
        sources=replace(
            base_config.sources,
            gmail=replace(base_config.sources.gmail, enabled=True),
        ),
        notifications=replace(base_config.notifications, enabled=True),
    )
    providers = []
    captured = {}

    class FakeProvider:
        def __init__(self, client_secret_path, token_path):
            providers.append(self)

    class FakeGmailOfferClient:
        def __init__(self, query, service_provider):
            self.service_provider = service_provider

    class FakeNotifier:
        def __init__(self, service_provider):
            self.service_provider = service_provider

    def fake_run_once(*, config, sources, notifier):
        captured["source"] = sources[0]
        captured["notifier"] = notifier
        return RunSummary(0, 0, 0, 0, 0)

    monkeypatch.setattr(sys, "argv", ["main.py", "run-once"])
    monkeypatch.setattr(cli, "load_config", lambda config_path: config)
    monkeypatch.setattr(cli, "GmailServiceProvider", FakeProvider)
    monkeypatch.setattr(cli, "GmailOfferClient", FakeGmailOfferClient)
    monkeypatch.setattr(cli, "GmailApiNotifier", FakeNotifier)
    monkeypatch.setattr(cli, "run_once", fake_run_once)

    assert cli.main() == 0
    assert len(providers) == 1
    assert captured["source"].service_provider is providers[0]
    assert captured["notifier"].service_provider is providers[0]


@pytest.mark.parametrize(
    "argv",
    [
        ["main.py", "--config", "{config_path}", "list-recent"],
        ["main.py", "list-recent", "--config", "{config_path}"],
    ],
)
def test_cli_supports_config_before_or_after_subcommand(tmp_path, monkeypatch, argv):
    import main as cli

    config_path = tmp_path / "custom.yaml"
    seen_config_paths = []

    class FakeDatabase:
        def __init__(self, path):
            self.path = path

        def initialize(self):
            pass

        def list_recent(self, limit=10):
            return []

    def fake_load_config(path):
        seen_config_paths.append(path)
        return sample_config(tmp_path)

    resolved_argv = [item.format(config_path=config_path) for item in argv]
    monkeypatch.setattr(sys, "argv", resolved_argv)
    monkeypatch.setattr(cli, "load_config", fake_load_config)
    monkeypatch.setattr(cli, "Database", FakeDatabase)

    assert cli.main() == 0
    assert seen_config_paths == [str(config_path)]


def test_cli_test_notification_sends_sample_and_returns_zero(tmp_path, monkeypatch, capsys):
    import main as cli

    providers = []
    sent_offers = []

    class FakeProvider:
        def __init__(self, client_secret_path, token_path):
            providers.append(self)

    class SuccessfulNotifier:
        def __init__(self, service_provider):
            assert service_provider is providers[0]

        def send_offer(self, offer):
            sent_offers.append(offer)
            return NotificationResult(sent=True)

    monkeypatch.setattr(sys, "argv", ["main.py", "test-notification"])
    monkeypatch.setattr(cli, "load_config", lambda config_path: sample_config(tmp_path))
    monkeypatch.setattr(cli, "GmailServiceProvider", FakeProvider)
    monkeypatch.setattr(cli, "GmailApiNotifier", SuccessfulNotifier)

    exit_code = cli.main()
    output = capsys.readouterr().out

    assert exit_code == 0
    assert len(providers) == 1
    assert len(sent_offers) == 1
    assert output.strip() == "test notification sent"


def test_cli_test_notification_formats_sample_and_returns_nonzero_when_send_fails(
    tmp_path, monkeypatch, capsys
):
    import main as cli

    providers = []

    class FakeProvider:
        def __init__(self, client_secret_path, token_path):
            providers.append(self)

    class FailingNotifier:
        def __init__(self, service_provider):
            assert service_provider is providers[0]

        def send_offer(self, offer):
            return NotificationResult(sent=False, error="connection refused")

    monkeypatch.setattr(sys, "argv", ["main.py", "test-notification"])
    monkeypatch.setattr(cli, "load_config", lambda config_path: sample_config(tmp_path))
    monkeypatch.setattr(cli, "GmailServiceProvider", FakeProvider)
    monkeypatch.setattr(cli, "GmailApiNotifier", FailingNotifier)

    exit_code = cli.main()
    output = capsys.readouterr().out

    assert exit_code == 1
    assert len(providers) == 1
    assert "Wine Agent: New Test offer detected" in output
    assert "This is a test notification from Wine Deal Scorer." in output
    assert "not sent: connection refused" in output
