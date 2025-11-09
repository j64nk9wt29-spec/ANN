"""Co-ordinate ingestion, persistence, and media capture."""
from __future__ import annotations

import logging
from datetime import datetime
from typing import Iterable, Optional

from ..db.database import Database
from ..db.models import AuctionMetadata, BidRecord, PhotoRecord
from ..media.downloader import MediaDownloader

from .copart_client import BidEvent, CopartClient

logger = logging.getLogger(__name__)


class AuctionRecorder:
    """High level orchestration for recording auctions."""

    def __init__(
        self,
        client: CopartClient,
        database: Database,
        media_downloader: MediaDownloader,
    ) -> None:
        self.client = client
        self.database = database
        self.media_downloader = media_downloader
        self._downloaded_lots: set[str] = set()

    async def record_lot(self, lot_number: str, duration: Optional[float] = None) -> None:
        """Capture bid events for ``lot_number`` until ``duration`` seconds elapse."""

        logger.info("Starting recording for lot %s", lot_number)
        final_amount: Optional[float] = None
        async for event in self.client.bid_events(lot_number=lot_number, duration=duration):
            metadata = self._metadata_from_event(event)
            auction_id = self.database.upsert_auction(metadata)
            bid_record = BidRecord(
                auction_id=auction_id,
                amount=event.amount,
                currency=event.currency,
                timestamp=event.timestamp,
                bidder_id=event.bidder_id,
                raw_payload=event.raw_payload,
            )
            self.database.insert_bid(bid_record)
            final_amount = event.amount

            if event.image_urls:
                self._ensure_photos_downloaded(auction_id, lot_number, event.image_urls)

            if event.is_final:
                logger.info("Lot %s signalled final bid", lot_number)
                break

        if final_amount is not None:
            logger.info("Final bid for lot %s: %s", lot_number, final_amount)
            self.database.update_final_price(lot_number, final_amount)
        else:
            logger.warning("No bid data captured for lot %s", lot_number)

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------
    def _metadata_from_event(self, event: BidEvent) -> AuctionMetadata:
        return AuctionMetadata(
            lot_number=event.lot_number or "unknown",
            vehicle_make=event.vehicle_make,
            vehicle_model=event.vehicle_model,
            vehicle_year=event.vehicle_year,
            vin=event.vin,
            final_price=event.amount if event.is_final else None,
            currency=event.currency,
            status="completed" if event.is_final else "active",
        )

    def _ensure_photos_downloaded(
        self, auction_id: int, lot_number: str, image_urls: Iterable[str]
    ) -> None:
        if lot_number in self._downloaded_lots:
            return
        try:
            saved_files = self.media_downloader.download_photos(lot_number, image_urls)
        except Exception as exc:  # pragma: no cover - defensive
            logger.exception("Failed to download images for lot %s: %s", lot_number, exc)
            return

        records = [
            PhotoRecord(
                auction_id=auction_id,
                url=item.url,
                file_path=str(item.file_path),
                downloaded_at=datetime.utcnow(),
            )
            for item in saved_files
        ]
        if records:
            self.database.insert_photos(records)
            self._downloaded_lots.add(lot_number)


async def record_single_lot(
    lot_number: str,
    client: CopartClient,
    database: Database,
    downloader: MediaDownloader,
    duration: Optional[float] = None,
) -> None:
    """Small helper for running the recorder within an event loop."""

    recorder = AuctionRecorder(client, database, downloader)
    await recorder.record_lot(lot_number, duration=duration)

