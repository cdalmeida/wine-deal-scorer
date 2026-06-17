from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import Protocol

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


class OfferSource(Protocol):
    def fetch_offers(self) -> list[Offer]:
        raise NotImplementedError


class OfferNotifierProtocol(Protocol):
    def send_offer(self, offer: Offer) -> NotificationResult:
        raise NotImplementedError


def run_once(
    config: AppConfig,
    sources: list[OfferSource],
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
            offer_id, was_inserted = db.insert_offer_result(offer)
            if was_inserted:
                inserted += 1
            else:
                duplicates += 1

            if config.notifications.enabled and notifier is not None:
                if not was_inserted:
                    existing_offer = db.get_offer_by_source_id(
                        offer.source,
                        offer.source_offer_id,
                    )
                    if existing_offer is None:
                        logger.warning(
                            "duplicate_offer_lookup_failed",
                            extra={
                                "source": offer.source,
                                "source_offer_id": offer.source_offer_id,
                            },
                        )
                        errors += 1
                        continue
                    if existing_offer["notified_at"] is not None:
                        continue

                try:
                    result = notifier.send_offer(offer)
                except Exception as exc:
                    logger.warning(
                        "notification_send_failed",
                        extra={"offer_id": offer_id, "error": str(exc)},
                    )
                    errors += 1
                    continue

                if result.sent:
                    try:
                        db.mark_notified(offer_id)
                    except Exception as exc:
                        logger.warning(
                            "notification_mark_failed",
                            extra={"offer_id": offer_id, "error": str(exc)},
                        )
                        errors += 1
                    else:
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
