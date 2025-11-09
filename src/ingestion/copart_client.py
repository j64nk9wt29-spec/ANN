"""Client utilities for subscribing to Copart auction activity."""
from __future__ import annotations

import asyncio
import json
import logging
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Any, AsyncIterator, Dict, List, Optional

try:  # Optional dependency
    import websockets
except Exception:  # pragma: no cover - optional dependency
    websockets = None  # type: ignore

logger = logging.getLogger(__name__)


@dataclass(slots=True)
class BidEvent:
    """Normalized representation of an incoming bid event."""

    lot_number: str
    amount: float
    currency: str = "USD"
    bidder_id: Optional[str] = None
    timestamp: datetime = field(default_factory=datetime.utcnow)
    vehicle_make: Optional[str] = None
    vehicle_model: Optional[str] = None
    vehicle_year: Optional[int] = None
    vin: Optional[str] = None
    image_urls: List[str] = field(default_factory=list)
    raw_payload: Dict[str, Any] = field(default_factory=dict)
    is_final: bool = False


class CopartClient:
    """High-level client responsible for streaming bid events."""

    def __init__(
        self,
        websocket_url: Optional[str] = None,
        api_base_url: Optional[str] = None,
        rate_limit_seconds: float = 0.5,
    ) -> None:
        self.websocket_url = websocket_url
        self.api_base_url = api_base_url
        self.rate_limit_seconds = max(rate_limit_seconds, 0.1)

    async def bid_events(
        self, lot_number: str, duration: Optional[float] = None
    ) -> AsyncIterator[BidEvent]:
        """Yield :class:`BidEvent` instances for the requested lot."""

        if self.websocket_url and websockets is not None:
            async for event in self._listen_websocket(lot_number, duration):
                yield event
        else:
            logger.warning(
                "Falling back to simulated bid stream - install `websockets` and set ANN_COPART_WS_URL for live data."
            )
            async for event in self._simulate_events(lot_number, duration):
                yield event

    async def _listen_websocket(
        self, lot_number: str, duration: Optional[float]
    ) -> AsyncIterator[BidEvent]:
        assert self.websocket_url is not None
        assert websockets is not None

        end_time = datetime.utcnow() + timedelta(seconds=duration) if duration else None
        async with websockets.connect(self.websocket_url) as ws:  # type: ignore[arg-type]
            await ws.send(json.dumps(self._subscription_payload(lot_number)))
            while True:
                if end_time and datetime.utcnow() >= end_time:
                    logger.info("Reached recording duration for lot %s", lot_number)
                    break
                try:
                    raw_message = await asyncio.wait_for(ws.recv(), timeout=30)
                except asyncio.TimeoutError:
                    logger.debug("No websocket data for 30 seconds - continuing")
                    continue
                event = self._normalise_event(raw_message)
                if event:
                    yield event
                await asyncio.sleep(self.rate_limit_seconds)

    def _subscription_payload(self, lot_number: str) -> Dict[str, Any]:
        """Return the subscription request sent to the Copart websocket."""

        return {
            "action": "subscribe",
            "channel": "lot",
            "lotNumber": lot_number,
        }

    def _normalise_event(self, raw_message: Any) -> Optional[BidEvent]:
        """Convert raw websocket payloads into :class:`BidEvent` objects."""

        try:
            payload: Dict[str, Any]
            if isinstance(raw_message, str):
                payload = json.loads(raw_message)
            elif isinstance(raw_message, bytes):
                payload = json.loads(raw_message.decode("utf-8"))
            else:
                payload = dict(raw_message)
        except Exception as exc:  # pragma: no cover - defensive
            logger.debug("Unable to decode websocket payload: %s", exc)
            return None

        bid_info = payload.get("bid") or payload
        amount = bid_info.get("amount") or bid_info.get("bidAmount")
        if amount is None:
            return None

        currency = bid_info.get("currency", "USD")
        bidder_id = bid_info.get("bidderId") or bid_info.get("bidder")
        timestamp_raw = bid_info.get("timestamp") or bid_info.get("bidTime")
        timestamp = (
            datetime.fromisoformat(timestamp_raw)
            if isinstance(timestamp_raw, str)
            else datetime.utcnow()
        )
        metadata = payload.get("vehicle") or {}
        return BidEvent(
            lot_number=str(payload.get("lotNumber") or payload.get("lot") or ""),
            amount=float(amount),
            currency=currency,
            bidder_id=str(bidder_id) if bidder_id else None,
            timestamp=timestamp,
            vehicle_make=metadata.get("make"),
            vehicle_model=metadata.get("model"),
            vehicle_year=self._safe_int(metadata.get("year")),
            vin=metadata.get("vin"),
            image_urls=list(metadata.get("images", [])),
            raw_payload=payload,
            is_final=bool(payload.get("final")),
        )

    @staticmethod
    def _safe_int(value: Any) -> Optional[int]:
        try:
            return int(value) if value is not None else None
        except (ValueError, TypeError):
            return None

    async def _simulate_events(
        self, lot_number: str, duration: Optional[float]
    ) -> AsyncIterator[BidEvent]:
        """Generate deterministic sample data for offline testing."""

        logger.info("Simulating auction %s for %s seconds", lot_number, duration or "∞")
        bids = [
            2000.0,
            2300.0,
            2500.0,
            2900.0,
            3050.0,
        ]
        delay = self.rate_limit_seconds
        end_time = datetime.utcnow() + timedelta(seconds=duration) if duration else None
        for idx, amount in enumerate(bids, start=1):
            if end_time and datetime.utcnow() >= end_time:
                break
            yield BidEvent(
                lot_number=lot_number,
                amount=amount,
                bidder_id=f"sim-bidder-{idx}",
                vehicle_make="Sample",
                vehicle_model="Vehicle",
                vehicle_year=2020,
                vin="SIMULATEDVIN",
                image_urls=[
                    "https://example.com/sample-image-1.jpg",
                    "https://example.com/sample-image-2.jpg",
                ] if idx == 1 else [],
                raw_payload={"simulated": True, "sequence": idx},
                is_final=(idx == len(bids)),
            )
            await asyncio.sleep(delay)

        if duration and datetime.utcnow() < end_time:
            await asyncio.sleep((end_time - datetime.utcnow()).total_seconds())

