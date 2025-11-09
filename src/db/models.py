"""Typed records used by the database layer."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Dict, Optional


@dataclass(slots=True)
class AuctionMetadata:
    """Metadata describing a Copart auction lot."""

    lot_number: str
    vehicle_make: Optional[str] = None
    vehicle_model: Optional[str] = None
    vehicle_year: Optional[int] = None
    vin: Optional[str] = None
    final_price: Optional[float] = None
    currency: Optional[str] = "USD"
    status: str = "active"


@dataclass(slots=True)
class BidRecord:
    """Structure describing a single bid."""

    auction_id: int
    amount: float
    currency: str
    timestamp: datetime
    bidder_id: Optional[str] = None
    raw_payload: Dict[str, Any] = field(default_factory=dict)


@dataclass(slots=True)
class PhotoRecord:
    """Represents a downloaded vehicle photo."""

    auction_id: int
    url: str
    file_path: str
    downloaded_at: datetime
