from pathlib import Path

from wine_deal_scorer.config import load_config


def test_load_config_reads_yaml_and_env(tmp_path, monkeypatch):
    config_path = tmp_path / "config.yaml"
    config_path.write_text(
        """
database_path: ./data/test.sqlite3
sources:
  last_bottle:
    enabled: true
    url: "https://example.com/last-bottle"
  gmail:
    enabled: false
    query: 'from:lastbottlewines.com newer_than:7d'
notifications:
  enabled: true
  channel: email
""".strip(),
        encoding="utf-8",
    )

    monkeypatch.setenv("SMTP_HOST", "smtp.example.com")
    monkeypatch.setenv("SMTP_PORT", "587")
    monkeypatch.setenv("SMTP_USER", "user@example.com")
    monkeypatch.setenv("SMTP_PASSWORD", "secret")
    monkeypatch.setenv("NOTIFY_EMAIL_FROM", "from@example.com")
    monkeypatch.setenv("NOTIFY_EMAIL_TO", "to@example.com")
    monkeypatch.setenv("GMAIL_CLIENT_SECRET_PATH", "credentials/client.json")
    monkeypatch.setenv("GMAIL_TOKEN_PATH", "credentials/token.json")

    config = load_config(config_path)

    assert config.database_path == Path("./data/test.sqlite3")
    assert config.sources.last_bottle.enabled is True
    assert config.sources.last_bottle.url == "https://example.com/last-bottle"
    assert config.sources.gmail.enabled is False
    assert config.sources.gmail.query == "from:lastbottlewines.com newer_than:7d"
    assert config.notifications.enabled is True
    assert config.smtp.host == "smtp.example.com"
    assert config.smtp.port == 587
    assert config.gmail.client_secret_path == Path("credentials/client.json")
    assert config.gmail.token_path == Path("credentials/token.json")


def test_load_config_defaults_missing_sections(tmp_path, monkeypatch):
    config_path = tmp_path / "config.yaml"
    config_path.write_text("database_path: ./data/test.sqlite3\n", encoding="utf-8")

    config = load_config(config_path)

    assert config.sources.last_bottle.enabled is True
    assert config.sources.gmail.enabled is False
    assert config.notifications.enabled is False
