from __future__ import annotations

from typing import Protocol

from wine_deal_scorer.models import Offer


class SourceError(RuntimeError):
    pass


class OfferSource(Protocol):
    def fetch_offers(self) -> list[Offer]:
        pass
