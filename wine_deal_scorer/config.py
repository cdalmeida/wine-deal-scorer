from __future__ import annotations

import os
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml
from dotenv import load_dotenv


@dataclass(frozen=True)
class LastBottleConfig:
    enabled: bool = True
    url: str = "https://www.lastbottlewines.com/"


@dataclass(frozen=True)
class GmailSourceConfig:
    enabled: bool = False
    query: str = "from:(lastbottlewines.com OR lastbottle.com) newer_than:7d"


@dataclass(frozen=True)
class SourceConfig:
    last_bottle: LastBottleConfig
    gmail: GmailSourceConfig


@dataclass(frozen=True)
class NotificationConfig:
    enabled: bool = False
    channel: str = "email"


@dataclass(frozen=True)
class SmtpConfig:
    host: str | None
    port: int
    user: str | None
    password: str | None
    email_from: str | None
    email_to: str | None


@dataclass(frozen=True)
class GmailConfig:
    client_secret_path: Path
    token_path: Path


@dataclass(frozen=True)
class AppConfig:
    database_path: Path
    sources: SourceConfig
    notifications: NotificationConfig
    smtp: SmtpConfig
    gmail: GmailConfig


def _load_yaml_mapping(path: Path) -> dict[str, Any]:
    if not path.exists():
        return {}

    loaded = yaml.safe_load(path.read_text(encoding="utf-8"))
    if loaded is None:
        return {}
    if not isinstance(loaded, Mapping):
        raise ValueError(f"{path}: top-level config must be a mapping")
    return dict(loaded)


def _optional_mapping(data: Mapping[str, Any], key: str, section_name: str) -> dict[str, Any]:
    if key not in data:
        return {}

    value = data[key]
    if not isinstance(value, Mapping):
        raise ValueError(f"{section_name} must be a mapping")
    return dict(value)


def _parse_yaml_bool(value: Any, field_name: str) -> bool:
    if isinstance(value, bool):
        return value
    if isinstance(value, str):
        normalized = value.strip().lower()
        if normalized in {"true", "yes", "1", "on"}:
            return True
        if normalized in {"false", "no", "0", "off"}:
            return False

    raise ValueError(f"{field_name} must be a boolean")


def _parse_smtp_port() -> int:
    try:
        return int(os.getenv("SMTP_PORT", "587"))
    except ValueError as exc:
        raise ValueError("SMTP_PORT must be an integer") from exc


def load_config(config_path: str | Path = "config.yaml") -> AppConfig:
    load_dotenv()
    path = Path(config_path)
    data = _load_yaml_mapping(path)

    sources = _optional_mapping(data, "sources", "sources")
    last_bottle = _optional_mapping(sources, "last_bottle", "sources.last_bottle")
    gmail_source = _optional_mapping(sources, "gmail", "sources.gmail")
    notifications = _optional_mapping(data, "notifications", "notifications")

    return AppConfig(
        database_path=Path(data.get("database_path", "./data/wine_deals.sqlite3")),
        sources=SourceConfig(
            last_bottle=LastBottleConfig(
                enabled=_parse_yaml_bool(
                    last_bottle.get("enabled", True),
                    "sources.last_bottle.enabled",
                ),
                url=str(last_bottle.get("url", "https://www.lastbottlewines.com/")),
            ),
            gmail=GmailSourceConfig(
                enabled=_parse_yaml_bool(
                    gmail_source.get("enabled", False),
                    "sources.gmail.enabled",
                ),
                query=str(
                    gmail_source.get(
                        "query",
                        "from:(lastbottlewines.com OR lastbottle.com) newer_than:7d",
                    )
                ),
            ),
        ),
        notifications=NotificationConfig(
            enabled=_parse_yaml_bool(
                notifications.get("enabled", False),
                "notifications.enabled",
            ),
            channel=str(notifications.get("channel", "email")),
        ),
        smtp=SmtpConfig(
            host=os.getenv("SMTP_HOST"),
            port=_parse_smtp_port(),
            user=os.getenv("SMTP_USER"),
            password=os.getenv("SMTP_PASSWORD"),
            email_from=os.getenv("NOTIFY_EMAIL_FROM"),
            email_to=os.getenv("NOTIFY_EMAIL_TO"),
        ),
        gmail=GmailConfig(
            client_secret_path=Path(
                os.getenv("GMAIL_CLIENT_SECRET_PATH", "credentials/gmail_client_secret.json")
            ),
            token_path=Path(os.getenv("GMAIL_TOKEN_PATH", "credentials/gmail_token.json")),
        ),
    )
