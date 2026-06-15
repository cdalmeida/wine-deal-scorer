from __future__ import annotations

import re
from datetime import UTC, datetime
from urllib.parse import urljoin

import requests
from bs4 import BeautifulSoup

from wine_deal_scorer.models import Offer
from wine_deal_scorer.utils.hashing import stable_hash, stable_offer_id


PRICE_RE = re.compile(r"\$([0-9]+(?:\.[0-9]{2})?)")
VINTAGE_RE = re.compile(r"\b(19[5-9][0-9]|20[0-4][0-9])\b")


class LastBottleClient:
    def __init__(self, url: str, session: requests.Session | None = None):
        self.url = url
        self.session = session or requests.Session()

    def fetch_offers(self) -> list[Offer]:
        response = self.session.get(self.url, timeout=20)
        response.raise_for_status()
        return [parse_last_bottle_offer(response.text, self.url)]


def parse_last_bottle_offer(html: str, base_url: str) -> Offer:
    soup = BeautifulSoup(html, "html.parser")
    raw_text = soup.get_text("\n", strip=True)
    title = _first_text(soup, ["h1", "h2", ".product-title", ".offer-title"])
    prices = [float(match.group(1)) for match in PRICE_RE.finditer(raw_text)]
    offer_price = prices[0] if prices else None
    claimed_retail = _find_labeled_price(raw_text, "retail")
    shipping_terms = _find_shipping_terms(raw_text)
    url = _find_offer_url(soup, base_url)
    vintage = _find_vintage(title or raw_text)
    raw_html_hash = stable_hash(html)

    source_offer_id = stable_offer_id(
        source="last_bottle",
        wine_name=title,
        price=offer_price,
        raw_text=raw_text or html,
    )

    return Offer(
        source="last_bottle",
        source_offer_id=source_offer_id or raw_html_hash,
        url=url,
        detected_at=datetime.now(UTC),
        wine_name_raw=title,
        producer_raw=None,
        vintage_raw=vintage,
        region_raw=None,
        variety_raw=None,
        offer_price=offer_price,
        claimed_retail_price=claimed_retail,
        claimed_best_web_price=None,
        shipping_terms=shipping_terms,
        raw_text=raw_text,
        raw_html_hash=raw_html_hash,
        raw_payload=None,
    )


def _first_text(soup: BeautifulSoup, selectors: list[str]) -> str | None:
    for selector in selectors:
        element = soup.select_one(selector)
        if element:
            text = element.get_text(" ", strip=True)
            if text:
                return text
    return None


def _find_labeled_price(text: str, label: str) -> float | None:
    pattern = re.compile(rf"{label}\s*:?\s*\$([0-9]+(?:\.[0-9]{{2}})?)", re.IGNORECASE)
    match = pattern.search(text)
    return None if match is None else float(match.group(1))


def _find_shipping_terms(text: str) -> str | None:
    for line in text.splitlines():
        if "shipping" in line.lower():
            return " ".join(line.split())
    return None


def _find_offer_url(soup: BeautifulSoup, base_url: str) -> str:
    for anchor in soup.find_all("a", href=True):
        href = anchor["href"]
        if "product" in href or "offer" in href:
            return urljoin(base_url, href)
    return base_url


def _find_vintage(text: str) -> str | None:
    match = VINTAGE_RE.search(text)
    return None if match is None else match.group(1)
