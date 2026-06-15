from pathlib import Path

import pytest

from wine_deal_scorer.config import load_config


CONFIG_ENV_VARS = (
    "PYTHON_DOTENV_DISABLED",
    "SMTP_HOST",
    "SMTP_PORT",
    "SMTP_USER",
    "SMTP_PASSWORD",
    "NOTIFY_EMAIL_FROM",
    "NOTIFY_EMAIL_TO",
    "GMAIL_CLIENT_SECRET_PATH",
    "GMAIL_TOKEN_PATH",
)


@pytest.fixture(autouse=True)
def isolated_config_environment(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    for env_var in CONFIG_ENV_VARS:
        monkeypatch.delenv(env_var, raising=False)
    monkeypatch.setenv("PYTHON_DOTENV_DISABLED", "true")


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


def test_load_config_treats_empty_yaml_as_defaults(tmp_path):
    config_path = tmp_path / "config.yaml"
    config_path.write_text("", encoding="utf-8")

    config = load_config(config_path)

    assert config.database_path == Path("./data/wine_deals.sqlite3")
    assert config.sources.last_bottle.enabled is True
    assert config.sources.gmail.enabled is False
    assert config.notifications.enabled is False


def test_load_config_rejects_invalid_top_level_yaml(tmp_path):
    config_path = tmp_path / "config.yaml"
    config_path.write_text("- not\n- a\n- mapping\n", encoding="utf-8")

    with pytest.raises(ValueError, match="top-level config must be a mapping") as exc_info:
        load_config(config_path)

    assert str(config_path) in str(exc_info.value)


@pytest.mark.parametrize(
    ("yaml_text", "section_name"),
    [
        ("sources: enabled", "sources"),
        ("sources:\n  last_bottle: enabled", "sources.last_bottle"),
        ("sources:\n  gmail: enabled", "sources.gmail"),
        ("notifications: enabled", "notifications"),
    ],
)
def test_load_config_rejects_invalid_nested_section(tmp_path, yaml_text, section_name):
    config_path = tmp_path / "config.yaml"
    config_path.write_text(yaml_text, encoding="utf-8")

    with pytest.raises(ValueError, match=section_name):
        load_config(config_path)


def test_load_config_accepts_quoted_boolean_strings(tmp_path):
    config_path = tmp_path / "config.yaml"
    config_path.write_text(
        """
sources:
  last_bottle:
    enabled: "off"
  gmail:
    enabled: "yes"
notifications:
  enabled: "1"
""".strip(),
        encoding="utf-8",
    )

    config = load_config(config_path)

    assert config.sources.last_bottle.enabled is False
    assert config.sources.gmail.enabled is True
    assert config.notifications.enabled is True


def test_load_config_rejects_invalid_boolean_values(tmp_path):
    config_path = tmp_path / "config.yaml"
    config_path.write_text(
        """
sources:
  gmail:
    enabled: sometimes
""".strip(),
        encoding="utf-8",
    )

    with pytest.raises(ValueError, match="sources.gmail.enabled"):
        load_config(config_path)


def test_load_config_rejects_invalid_smtp_port(tmp_path, monkeypatch):
    config_path = tmp_path / "config.yaml"
    config_path.write_text("", encoding="utf-8")
    monkeypatch.setenv("SMTP_PORT", "not-a-port")

    with pytest.raises(ValueError, match="SMTP_PORT must be an integer"):
        load_config(config_path)
