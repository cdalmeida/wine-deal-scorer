from __future__ import annotations

import logging
from dataclasses import dataclass

from wine_deal_scorer.config import AppConfig
from wine_deal_scorer.db.database import Database
from wine_deal_scorer.models import NotificationResult, Offer


logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class RunSummary:
    seen: int
    inserted: int
    duplicates: int
    notified: int
    errors: int


class OfferNotifierProtocol:
    def send_offer(self, offer: Offer) -> NotificationResult:
        raise NotImplementedError


def run_once(
    config: AppConfig,
    sources: list[object],
    notifier: OfferNotifierProtocol | None,
) -> RunSummary:
    db = Database(config.database_path)
    db.initialize()

    seen = inserted = duplicates = notified = errors = 0
    for source in sources:
        try:
            offers = source.fetch_offers()
        except Exception as exc:
            logger.warning("source_fetch_failed", extra={"error": str(exc)})
            errors += 1
            continue

        for offer in offers:
            seen += 1
            if db.offer_exists(offer.source, offer.source_offer_id):
                duplicates += 1
                continue

            offer_id = db.insert_offer(offer)
            inserted += 1

            if config.notifications.enabled and notifier is not None:
                result = notifier.send_offer(offer)
                if result.sent:
                    db.mark_notified(offer_id)
                    notified += 1
                else:
                    logger.warning(
                        "notification_failed",
                        extra={"offer_id": offer_id, "error": result.error},
                    )
                    errors += 1

    return RunSummary(
        seen=seen,
        inserted=inserted,
        duplicates=duplicates,
        notified=notified,
        errors=errors,
    )
