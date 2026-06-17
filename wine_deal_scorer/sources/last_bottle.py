from __future__ import annotations

import re
from datetime import UTC, datetime
from urllib.parse import urljoin, urlparse

import requests
from bs4 import BeautifulSoup

from wine_deal_scorer.models import Offer
from wine_deal_scorer.utils.hashing import normalize_text, stable_hash


PRICE_RE = re.compile(r"\$\s*([0-9]{1,3}(?:,[0-9]{3})+(?:\.[0-9]{2})?|[0-9]+(?:\.[0-9]{2})?)")
VINTAGE_RE = re.compile(r"\b(19[5-9][0-9]|20[0-4][0-9])\b")
OFFER_PRICE_SELECTORS = [".offer-price", ".price", "[class*=price]", "[id*=price]"]
EXCLUDED_PRICE_HINTS = ("retail", "list", "msrp", "compare", "savings", "save")
OFFER_LINK_TEXT_HINTS = ("view offer", "view deal", "buy now", "add to cart", "shop now")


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
    offer_price = _find_offer_price(soup, raw_text)
    claimed_retail = _find_labeled_price(raw_text, "retail")
    shipping_terms = _find_shipping_terms(raw_text)
    offer_url = _find_offer_url(soup, base_url)
    url = offer_url or base_url
    vintage = _find_vintage(title or raw_text)
    raw_html_hash = stable_hash(html)
    stable_url = url if offer_url or title else None
    source_offer_id = _stable_last_bottle_offer_id(
        title=title,
        offer_price=offer_price,
        url=stable_url,
        raw_html_hash=raw_html_hash,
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
    pattern = re.compile(rf"{label}\s*:?\s*{PRICE_RE.pattern}", re.IGNORECASE)
    match = pattern.search(text)
    return None if match is None else _parse_price(match.group(1))


def _find_offer_price(soup: BeautifulSoup, raw_text: str) -> float | None:
    for selector in OFFER_PRICE_SELECTORS:
        for element in soup.select(selector):
            if _is_excluded_price_element(element):
                continue
            price = _parse_first_price(element.get_text(" ", strip=True))
            if price is not None:
                return price
    return _parse_first_price(raw_text)


def _is_excluded_price_element(element) -> bool:
    classes = " ".join(element.get("class", []))
    element_id = element.get("id", "")
    text = element.get_text(" ", strip=True)
    searchable = normalize_text(" ".join([classes, element_id, text]))
    return any(hint in searchable for hint in EXCLUDED_PRICE_HINTS)


def _parse_first_price(text: str) -> float | None:
    match = PRICE_RE.search(text)
    return None if match is None else _parse_price(match.group(1))


def _parse_price(value: str) -> float:
    return float(value.replace(",", ""))


def _find_shipping_terms(text: str) -> str | None:
    for line in text.splitlines():
        if "shipping" in line.lower():
            return " ".join(line.split())
    return None


def _find_offer_url(soup: BeautifulSoup, base_url: str) -> str | None:
    for anchor in soup.find_all("a", href=True):
        url = urljoin(base_url, anchor["href"])
        path = urlparse(url).path.lower()
        link_text = normalize_text(anchor.get_text(" ", strip=True))
        if ("product" in path or "offer" in path) and any(
            hint in link_text for hint in OFFER_LINK_TEXT_HINTS
        ):
            return url
    return None


def _find_vintage(text: str) -> str | None:
    match = VINTAGE_RE.search(text)
    return None if match is None else match.group(1)


def _stable_last_bottle_offer_id(
    title: str | None,
    offer_price: float | None,
    url: str | None,
    raw_html_hash: str,
) -> str:
    normalized_url = _canonical_identity_url(url)
    normalized_title = normalize_text(title)
    if not normalized_url and not normalized_title:
        return raw_html_hash

    price_text = "" if offer_price is None else f"{offer_price:.2f}"
    identity = "|".join(
        [
            "last_bottle",
            normalized_url,
            normalized_title,
            price_text,
        ]
    )
    return stable_hash(identity)


def _canonical_identity_url(url: str | None) -> str:
    if not url:
        return ""

    parsed = urlparse(url)
    if not parsed.scheme or not parsed.netloc:
        return normalize_text(url)

    path = parsed.path.rstrip("/") or "/"
    return normalize_text(f"{parsed.scheme}://{parsed.netloc}{path}")
