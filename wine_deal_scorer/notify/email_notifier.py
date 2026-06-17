from __future__ import annotations

import smtplib
from email.message import EmailMessage
from typing import Callable

from wine_deal_scorer.config import SmtpConfig
from wine_deal_scorer.models import NotificationResult, Offer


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


class EmailNotifier:
    def __init__(
        self,
        config: SmtpConfig,
        smtp_factory: Callable[[str, int], object] = smtplib.SMTP,
    ):
        self.config = config
        self.smtp_factory = smtp_factory

    def send_offer(self, offer: Offer) -> NotificationResult:
        missing = self._missing_fields()
        if missing:
            return NotificationResult(sent=False, error=f"Missing SMTP config: {', '.join(missing)}")

        try:
            subject, body = format_offer_email(offer)
            message = EmailMessage()
            message["Subject"] = subject
            message["From"] = self.config.email_from
            message["To"] = self.config.email_to
            message.set_content(body)

            with self.smtp_factory(self.config.host, self.config.port) as smtp:
                smtp.starttls()
                if self.config.user and self.config.password:
                    smtp.login(self.config.user, self.config.password)
                smtp.send_message(message)
        except Exception as exc:
            return NotificationResult(sent=False, error=str(exc))
        return NotificationResult(sent=True)

    def _missing_fields(self) -> list[str]:
        required = {
            "SMTP_HOST": self.config.host,
            "NOTIFY_EMAIL_FROM": self.config.email_from,
            "NOTIFY_EMAIL_TO": self.config.email_to,
        }
        return [name for name, value in required.items() if not value]
