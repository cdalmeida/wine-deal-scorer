from __future__ import annotations

import base64
import json
import os
import re
import tempfile
from datetime import UTC, datetime
from email.utils import parsedate_to_datetime
from pathlib import Path
from typing import Any

from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow
from googleapiclient.discovery import build
from bs4 import BeautifulSoup

from wine_deal_scorer.models import Offer


SCOPES = ["https://www.googleapis.com/auth/gmail.readonly"]
PRICE_RE = re.compile(
    r"\$\s*([0-9]{1,3}(?:,[0-9]{3})+(?:\.[0-9]{2})?|[0-9]+(?:\.[0-9]{2})?)"
)
URL_RE = re.compile(r"https?://\S+")


class GmailOfferClient:
    def __init__(
        self,
        query: str,
        client_secret_path: Path,
        token_path: Path,
        service: Any | None = None,
    ):
        self.query = query
        self.client_secret_path = client_secret_path
        self.token_path = token_path
        self._service = service

    def fetch_offers(self) -> list[Offer]:
        service = self._service or self._build_service()
        result = (
            service.users()
            .messages()
            .list(userId="me", q=self.query, maxResults=10)
            .execute()
        )
        offers: list[Offer] = []
        for item in result.get("messages", []):
            message = (
                service.users()
                .messages()
                .get(userId="me", id=item["id"], format="full")
                .execute()
            )
            offers.append(parse_gmail_message(message))
        return offers

    def _build_service(self):
        creds = None
        if self.token_path.exists():
            creds = Credentials.from_authorized_user_file(str(self.token_path), SCOPES)
        if not creds or not creds.valid:
            if creds and creds.expired and creds.refresh_token:
                creds.refresh(Request())
            else:
                flow = InstalledAppFlow.from_client_secrets_file(
                    str(self.client_secret_path), SCOPES
                )
                creds = flow.run_local_server(port=0)
            _write_private_token(self.token_path, creds.to_json())
        return build("gmail", "v1", credentials=creds)


def _write_private_token(token_path: Path, token_json: str) -> None:
    should_chmod_parent = (
        not token_path.parent.exists() or token_path.parent.name == "credentials"
    )
    token_path.parent.mkdir(parents=True, exist_ok=True)
    if should_chmod_parent:
        _chmod_where_possible(token_path.parent, 0o700)
    fd: int | None = None
    temp_path: Path | None = None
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
    except FileNotFoundError:
        pass
    except OSError:
        pass


def parse_gmail_message(message: dict[str, Any]) -> Offer:
    headers = _headers_by_name(message)
    subject = headers.get("subject")
    date_header = headers.get("date")
    raw_text = _extract_body_text(message) or message.get("snippet", "")
    price = _find_price(f"{subject or ''}\n{raw_text}")
    url = _find_url(raw_text)
    shipping_terms = _find_shipping_terms(raw_text)
    detected_at = _parse_date(date_header)
    payload = json.dumps(message, sort_keys=True)
    message_id = str(message["id"])
    url_or_subject = url or subject or message_id

    return Offer(
        source="gmail",
        source_offer_id=f"{message_id}:{url_or_subject}",
        url=url,
        detected_at=detected_at,
        wine_name_raw=subject,
        producer_raw=None,
        vintage_raw=_find_vintage(subject or raw_text),
        region_raw=None,
        variety_raw=None,
        offer_price=price,
        claimed_retail_price=None,
        claimed_best_web_price=None,
        shipping_terms=shipping_terms,
        raw_text=raw_text,
        raw_html_hash=None,
        raw_payload=payload,
    )


def _headers_by_name(message: dict[str, Any]) -> dict[str, str]:
    headers = message.get("payload", {}).get("headers", [])
    return {item["name"].lower(): item["value"] for item in headers if "name" in item}


def _extract_body_text(message: dict[str, Any]) -> str:
    payload = message.get("payload", {})
    plain_texts: list[str] = []
    html_texts: list[str] = []
    _collect_body_texts(payload, plain_texts, html_texts, allow_unknown=True)
    if plain_texts:
        return "\n".join(plain_texts)
    if html_texts:
        return "\n".join(html_texts)
    return ""


def _collect_body_texts(
    part: dict[str, Any],
    plain_texts: list[str],
    html_texts: list[str],
    *,
    allow_unknown: bool,
) -> None:
    mime_type = part.get("mimeType", "").lower()
    body_data = part.get("body", {}).get("data")
    if body_data:
        decoded = _decode_base64url(body_data)
        if mime_type == "text/plain" or (allow_unknown and not mime_type):
            plain_texts.append(decoded)
        elif mime_type == "text/html":
            html_texts.append(_html_to_text(decoded))

    for child in part.get("parts", []):
        _collect_body_texts(child, plain_texts, html_texts, allow_unknown=False)


def _decode_base64url(value: str) -> str:
    padding = "=" * (-len(value) % 4)
    return base64.urlsafe_b64decode(f"{value}{padding}").decode("utf-8", errors="replace")


def _html_to_text(value: str) -> str:
    soup = BeautifulSoup(value, "html.parser")
    text_parts = [soup.get_text("\n", strip=True)]
    text_parts.extend(anchor["href"] for anchor in soup.find_all("a", href=True))
    return "\n".join(part for part in text_parts if part)


def _find_price(text: str) -> float | None:
    match = PRICE_RE.search(text)
    return None if match is None else float(match.group(1).replace(",", ""))


def _find_url(text: str) -> str | None:
    match = URL_RE.search(text)
    return None if match is None else match.group(0).rstrip(").,")


def _find_shipping_terms(text: str) -> str | None:
    for line in text.splitlines():
        if "shipping" in line.lower():
            return " ".join(line.split())
    return None


def _find_vintage(text: str) -> str | None:
    match = re.search(r"\b(19[5-9][0-9]|20[0-4][0-9])\b", text)
    return None if match is None else match.group(1)


def _parse_date(value: str | None) -> datetime:
    if not value:
        return datetime.now(UTC)
    try:
        parsed = parsedate_to_datetime(value)
    except (TypeError, ValueError):
        return datetime.now(UTC)
    if parsed.tzinfo is None:
        return parsed.replace(tzinfo=UTC)
    return parsed.astimezone(UTC)
