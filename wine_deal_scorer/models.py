from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime


@dataclass(frozen=True)
class Offer:
    source: str
    source_offer_id: str
    url: str | None
    detected_at: datetime
    wine_name_raw: str | None
    producer_raw: str | None
    vintage_raw: str | None
    region_raw: str | None
    variety_raw: str | None
    offer_price: float | None
    claimed_retail_price: float | None
    claimed_best_web_price: float | None
    shipping_terms: str | None
    raw_text: str
    raw_html_hash: str | None
    raw_payload: str | None

    @property
    def display_name(self) -> str:
        normalized_name = " ".join(self.wine_name_raw.split()) if self.wine_name_raw else ""
        if normalized_name:
            return normalized_name
        return "Unknown wine offer"

    @property
    def raw_snippet(self) -> str:
        text = " ".join(self.raw_text.split())
        if len(text) <= 200:
            return text
        return f"{text[:200]}..."


@dataclass(frozen=True)
class SourceResult:
    source: str
    offers: tuple[Offer, ...]

    def __post_init__(self) -> None:
        object.__setattr__(self, "offers", tuple(self.offers))


@dataclass(frozen=True)
class NotificationResult:
    sent: bool
    error: str | None = None
