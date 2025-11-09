"""Command line interface for the Copart auction recorder."""
from __future__ import annotations

import argparse
import asyncio
import logging
from typing import Optional

from .config import load_settings
from .db.database import Database
from .ingestion.copart_client import CopartClient
from .ingestion.recorder import AuctionRecorder
from .media.downloader import MediaDownloader

logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
logger = logging.getLogger(__name__)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    subparsers = parser.add_subparsers(dest="command", required=True)

    record_parser = subparsers.add_parser(
        "record",
        help="Record bid activity for a specific lot",
    )
    record_parser.add_argument("lot_number", help="Copart lot number to monitor")
    record_parser.add_argument(
        "--duration",
        type=float,
        default=None,
        help="Optional duration (in seconds) to record before stopping",
    )

    review_parser = subparsers.add_parser(
        "review",
        help="List recorded auctions or inspect a single lot",
    )
    review_parser.add_argument(
        "--lot",
        dest="lot_number",
        default=None,
        help="If provided, print bids associated with the lot",
    )

    return parser


def cmd_record(lot_number: str, duration: Optional[float]) -> None:
    settings = load_settings()
    client = CopartClient(
        websocket_url=settings.websocket_url,
        api_base_url=settings.api_base_url,
        rate_limit_seconds=settings.rate_limit_seconds,
    )
    downloader = MediaDownloader(settings.media_root)
    with Database(settings.database_path) as database:
        recorder = AuctionRecorder(client, database, downloader)
        asyncio.run(recorder.record_lot(lot_number, duration=duration))


def cmd_review(lot_number: Optional[str]) -> None:
    settings = load_settings()
    with Database(settings.database_path) as database:
        if lot_number:
            auction = database.get_auction_by_lot(lot_number)
            if not auction:
                logger.error("No auction found for lot %s", lot_number)
                return
            print(
                f"Lot {auction['lot_number']}: {auction['vehicle_year'] or ''} "
                f"{auction['vehicle_make'] or ''} {auction['vehicle_model'] or ''}".strip()
            )
            if auction["final_price"]:
                print(f"Final price: {auction['final_price']} {auction['currency'] or ''}")
            bids = database.list_bids_for_auction(auction["id"])
            if not bids:
                print("No bids recorded yet.")
            else:
                for bid in bids:
                    print(
                        f"- {bid['bid_timestamp']}: {bid['amount']} {bid['currency']}"
                        + (f" (bidder: {bid['bidder_id']})" if bid["bidder_id"] else "")
                    )
            photos = database.list_photos_for_auction(auction["id"])
            if photos:
                print("Photos:")
                for photo in photos:
                    print(f"  - {photo['file_path']} (source: {photo['url']})")
        else:
            for row in database.list_auctions():
                descriptor = " ".join(
                    str(part)
                    for part in [row["vehicle_year"], row["vehicle_make"], row["vehicle_model"]]
                    if part
                ).strip()
                final_price = (
                    f"Final: {row['final_price']} {row['currency']}" if row["final_price"] else ""
                )
                print(
                    f"Lot {row['lot_number']:<10} {descriptor:<30} "
                    f"Status: {row['status']:<10} {final_price}"
                )


def main(argv: Optional[list[str]] = None) -> None:
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.command == "record":
        cmd_record(args.lot_number, args.duration)
    elif args.command == "review":
        cmd_review(args.lot_number)
    else:  # pragma: no cover - argparse ensures this doesn't happen
        parser.error(f"Unknown command: {args.command}")


if __name__ == "__main__":  # pragma: no cover
    main()
