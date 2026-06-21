from __future__ import annotations

import argparse
import logging
from datetime import UTC, datetime

from wine_deal_scorer.app import run_once
from wine_deal_scorer.config import load_config
from wine_deal_scorer.db.database import Database
from wine_deal_scorer.gmail_service import GmailServiceProvider
from wine_deal_scorer.models import Offer
from wine_deal_scorer.notify.email_formatting import format_offer_email
from wine_deal_scorer.notify.gmail_notifier import GmailApiNotifier
from wine_deal_scorer.sources.gmail_offers import GmailOfferClient
from wine_deal_scorer.sources.last_bottle import LastBottleClient


def _add_config_argument(
    parser: argparse.ArgumentParser,
    *,
    default: str | object = argparse.SUPPRESS,
) -> None:
    parser.add_argument("--config", default=default)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Local wine deal intake monitor")
    _add_config_argument(parser, default="config.yaml")
    subparsers = parser.add_subparsers(dest="command", required=True)
    for command in ("run-once", "list-recent", "test-notification"):
        subparser = subparsers.add_parser(command)
        _add_config_argument(subparser)
    return parser


def _gmail_service_provider(config) -> GmailServiceProvider:
    return GmailServiceProvider(
        client_secret_path=config.gmail.client_secret_path,
        token_path=config.gmail.token_path,
    )


def main() -> int:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s %(message)s")
    args = build_parser().parse_args()
    config = load_config(args.config)

    if args.command == "run-once":
        sources = []
        gmail_service_provider = None
        if config.sources.gmail.enabled or config.notifications.enabled:
            gmail_service_provider = _gmail_service_provider(config)
        if config.sources.last_bottle.enabled:
            sources.append(LastBottleClient(config.sources.last_bottle.url))
        if config.sources.gmail.enabled:
            sources.append(
                GmailOfferClient(
                    query=config.sources.gmail.query,
                    service_provider=gmail_service_provider,
                )
            )
        notifier = (
            GmailApiNotifier(gmail_service_provider)
            if config.notifications.enabled
            else None
        )
        summary = run_once(config=config, sources=sources, notifier=notifier)
        print(
            f"seen={summary.seen} inserted={summary.inserted} "
            f"duplicates={summary.duplicates} notified={summary.notified} errors={summary.errors}"
        )
        return 1 if summary.errors > 0 else 0

    if args.command == "list-recent":
        db = Database(config.database_path)
        db.initialize()
        for row in db.list_recent(limit=10):
            print(
                f"{row['id']} {row['detected_at']} {row['source']} "
                f"{row['wine_name_raw'] or 'Unknown wine'} {row['offer_price'] or ''}"
            )
        return 0

    if args.command == "test-notification":
        offer = Offer(
            source="test",
            source_offer_id="test-notification",
            url="https://example.com",
            detected_at=datetime.now(UTC),
            wine_name_raw="Test Wine Offer",
            producer_raw=None,
            vintage_raw=None,
            region_raw=None,
            variety_raw=None,
            offer_price=1.23,
            claimed_retail_price=None,
            claimed_best_web_price=None,
            shipping_terms="Test shipping terms",
            raw_text="This is a test notification from Wine Deal Scorer.",
            raw_html_hash=None,
            raw_payload=None,
        )
        notifier = GmailApiNotifier(_gmail_service_provider(config))
        result = notifier.send_offer(offer)
        if result.sent:
            print("test notification sent")
            return 0
        subject, body = format_offer_email(offer)
        print(subject)
        print(body)
        print(f"not sent: {result.error}")
        return 1

    return 2


if __name__ == "__main__":
    raise SystemExit(main())
