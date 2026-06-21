from __future__ import annotations

from wine_deal_scorer.models import Offer


def format_offer_email(offer: Offer) -> tuple[str, str]:
    source_label = offer.source.replace("_", " ").title()
    subject = f"Wine Agent: New {source_label} offer detected"
    price = "unknown" if offer.offer_price is None else f"${offer.offer_price:.2f}"
    body = "\n".join(
        [
            f"New {source_label} offer detected",
            "",
            f"Wine: {offer.display_name}",
            f"Source: {offer.source}",
            f"Price: {price}",
            f"Shipping: {offer.shipping_terms or 'unknown'}",
            f"URL: {offer.url or 'not found'}",
            f"Detected: {offer.detected_at.isoformat()}",
            "",
            "Snippet:",
            offer.raw_snippet,
        ]
    )
    return subject, body
