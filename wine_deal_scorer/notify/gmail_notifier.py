from __future__ import annotations

import base64
from email.message import EmailMessage

from wine_deal_scorer.gmail_service import GmailServiceProvider
from wine_deal_scorer.models import NotificationResult, Offer
from wine_deal_scorer.notify.email_formatting import format_offer_email


class GmailApiNotifier:
    def __init__(self, service_provider: GmailServiceProvider):
        self.service_provider = service_provider

    def send_offer(self, offer: Offer) -> NotificationResult:
        try:
            service = self.service_provider.get_service()
            profile = service.users().getProfile(userId="me").execute()
            email_address = profile["emailAddress"]
            subject, body = format_offer_email(offer)

            message = EmailMessage()
            message["Subject"] = subject
            message["From"] = email_address
            message["To"] = email_address
            message.set_content(body)
            raw = base64.urlsafe_b64encode(message.as_bytes()).decode("ascii")

            service.users().messages().send(
                userId="me",
                body={"raw": raw},
            ).execute()
        except Exception as exc:
            return NotificationResult(sent=False, error=str(exc))
        return NotificationResult(sent=True)
