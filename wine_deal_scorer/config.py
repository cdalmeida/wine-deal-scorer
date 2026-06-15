from __future__ import annotations

import os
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


def load_config(config_path: str | Path = "config.yaml") -> AppConfig:
    load_dotenv()
    path = Path(config_path)
    data: dict[str, Any] = {}
    if path.exists():
        loaded = yaml.safe_load(path.read_text(encoding="utf-8"))
        if isinstance(loaded, dict):
            data = loaded

    sources = data.get("sources", {})
    last_bottle = sources.get("last_bottle", {})
    gmail_source = sources.get("gmail", {})
    notifications = data.get("notifications", {})

    return AppConfig(
        database_path=Path(data.get("database_path", "./data/wine_deals.sqlite3")),
        sources=SourceConfig(
            last_bottle=LastBottleConfig(
                enabled=bool(last_bottle.get("enabled", True)),
                url=str(last_bottle.get("url", "https://www.lastbottlewines.com/")),
            ),
            gmail=GmailSourceConfig(
                enabled=bool(gmail_source.get("enabled", False)),
                query=str(
                    gmail_source.get(
                        "query",
                        "from:(lastbottlewines.com OR lastbottle.com) newer_than:7d",
                    )
                ),
            ),
        ),
        notifications=NotificationConfig(
            enabled=bool(notifications.get("enabled", False)),
            channel=str(notifications.get("channel", "email")),
        ),
        smtp=SmtpConfig(
            host=os.getenv("SMTP_HOST"),
            port=int(os.getenv("SMTP_PORT", "587")),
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
