from __future__ import annotations

import hashlib
import re
import unicodedata


def normalize_text(value: str | None) -> str:
    if not value:
        return ""
    ascii_text = unicodedata.normalize("NFKD", value).encode("ascii", "ignore").decode("ascii")
    return re.sub(r"\s+", " ", ascii_text).strip().lower()


def stable_hash(value: str, length: int = 16) -> str:
    if not 1 <= length <= 64:
        raise ValueError("hash length must be between 1 and 64")
    return hashlib.sha256(value.encode("utf-8")).hexdigest()[:length]


def stable_offer_id(
    source: str,
    wine_name: str | None,
    price: float | None,
    raw_text: str,
) -> str:
    price_text = "" if price is None else f"{price:.2f}"
    raw_prefix = normalize_text(raw_text)[:500]
    identity = "|".join([normalize_text(source), normalize_text(wine_name), price_text, raw_prefix])
    return stable_hash(identity)
