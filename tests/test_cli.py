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
    SmtpConfig,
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
        notifications=NotificationConfig(enabled=False, channel="email"),
        smtp=SmtpConfig(
            host=None,
            port=587,
            user=None,
            password=None,
            email_from=None,
            email_to=None,
        ),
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


def test_cli_test_notification_formats_sample_and_returns_zero_without_smtp_config(
    tmp_path, monkeypatch, capsys
):
    import main as cli

    monkeypatch.setattr(sys, "argv", ["main.py", "test-notification"])
    monkeypatch.setattr(cli, "load_config", lambda config_path: sample_config(tmp_path))

    exit_code = cli.main()
    output = capsys.readouterr().out

    assert exit_code == 0
    assert "Wine Agent: New Test offer detected" in output
    assert "This is a test notification from Wine Deal Scorer." in output
    assert "not sent: Missing SMTP config:" in output


def test_cli_test_notification_returns_nonzero_when_configured_send_fails(
    tmp_path, monkeypatch, capsys
):
    import main as cli

    config = replace(
        sample_config(tmp_path),
        smtp=SmtpConfig(
            host="smtp.example.com",
            port=587,
            user=None,
            password=None,
            email_from="from@example.com",
            email_to="to@example.com",
        ),
    )

    class FailingEmailNotifier:
        def __init__(self, smtp_config):
            self.smtp_config = smtp_config

        def send_offer(self, offer):
            return NotificationResult(sent=False, error="connection refused")

    monkeypatch.setattr(sys, "argv", ["main.py", "test-notification"])
    monkeypatch.setattr(cli, "load_config", lambda config_path: config)
    monkeypatch.setattr(cli, "EmailNotifier", FailingEmailNotifier)

    exit_code = cli.main()
    output = capsys.readouterr().out

    assert exit_code == 1
    assert "Wine Agent: New Test offer detected" in output
    assert "not sent: connection refused" in output
