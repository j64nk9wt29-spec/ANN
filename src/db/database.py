"""SQLite-backed persistence helpers."""
from __future__ import annotations

from datetime import datetime
import json
import sqlite3
from pathlib import Path
from typing import Iterable, List, Optional

from .models import AuctionMetadata, BidRecord, PhotoRecord


class Database:
    """Convenience wrapper around sqlite3 for the Copart recorder."""

    def __init__(self, database_path: Path):
        self.database_path = Path(database_path)
        if self.database_path.parent != Path("."):
            self.database_path.parent.mkdir(parents=True, exist_ok=True)
        self._connection = sqlite3.connect(self.database_path)
        self._connection.row_factory = sqlite3.Row
        self._init_schema()

    # ------------------------------------------------------------------
    # Context management
    # ------------------------------------------------------------------
    def __enter__(self) -> "Database":
        return self

    def __exit__(self, exc_type, exc, tb) -> None:
        if exc is None:
            self._connection.commit()
        else:
            self._connection.rollback()
        self.close()

    def close(self) -> None:
        """Close the underlying SQLite connection."""

        self._connection.close()

    # ------------------------------------------------------------------
    # Schema management
    # ------------------------------------------------------------------
    def _init_schema(self) -> None:
        cursor = self._connection.cursor()
        cursor.executescript(
            """
            PRAGMA foreign_keys = ON;

            CREATE TABLE IF NOT EXISTS auctions (
                id INTEGER PRIMARY KEY,
                lot_number TEXT NOT NULL UNIQUE,
                vehicle_make TEXT,
                vehicle_model TEXT,
                vehicle_year INTEGER,
                vin TEXT,
                final_price REAL,
                currency TEXT,
                status TEXT NOT NULL DEFAULT 'active',
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            );

            CREATE TABLE IF NOT EXISTS bids (
                id INTEGER PRIMARY KEY,
                auction_id INTEGER NOT NULL,
                amount REAL NOT NULL,
                currency TEXT NOT NULL,
                bidder_id TEXT,
                bid_timestamp TEXT NOT NULL,
                raw_payload TEXT,
                FOREIGN KEY (auction_id) REFERENCES auctions(id)
                    ON DELETE CASCADE
            );

            CREATE TABLE IF NOT EXISTS photos (
                id INTEGER PRIMARY KEY,
                auction_id INTEGER NOT NULL,
                url TEXT NOT NULL,
                file_path TEXT NOT NULL,
                downloaded_at TEXT NOT NULL,
                UNIQUE (auction_id, url),
                FOREIGN KEY (auction_id) REFERENCES auctions(id)
                    ON DELETE CASCADE
            );
            """
        )
        self._connection.commit()

    # ------------------------------------------------------------------
    # Auction helpers
    # ------------------------------------------------------------------
    def upsert_auction(self, metadata: AuctionMetadata) -> int:
        """Insert or update an auction record and return its primary key."""

        cursor = self._connection.cursor()
        cursor.execute(
            """
            INSERT INTO auctions (
                lot_number, vehicle_make, vehicle_model, vehicle_year, vin,
                final_price, currency, status, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(lot_number) DO UPDATE SET
                vehicle_make=excluded.vehicle_make,
                vehicle_model=excluded.vehicle_model,
                vehicle_year=excluded.vehicle_year,
                vin=excluded.vin,
                final_price=COALESCE(excluded.final_price, auctions.final_price),
                currency=excluded.currency,
                status=excluded.status,
                updated_at=excluded.updated_at
            ;
            """,
            (
                metadata.lot_number,
                metadata.vehicle_make,
                metadata.vehicle_model,
                metadata.vehicle_year,
                metadata.vin,
                metadata.final_price,
                metadata.currency,
                metadata.status,
                datetime.utcnow().isoformat(),
            ),
        )
        self._connection.commit()
        cursor.execute(
            "SELECT id FROM auctions WHERE lot_number = ?",
            (metadata.lot_number,),
        )
        row = cursor.fetchone()
        return int(row[0])

    def update_final_price(self, lot_number: str, final_price: float, status: str = "completed") -> None:
        """Persist the final price after an auction concludes."""

        cursor = self._connection.cursor()
        cursor.execute(
            """
            UPDATE auctions
            SET final_price = ?, status = ?, updated_at = ?
            WHERE lot_number = ?
            """,
            (final_price, status, datetime.utcnow().isoformat(), lot_number),
        )
        self._connection.commit()

    def list_auctions(self) -> List[sqlite3.Row]:
        cursor = self._connection.cursor()
        cursor.execute(
            """
            SELECT id, lot_number, vehicle_make, vehicle_model, vehicle_year,
                   final_price, currency, status, created_at, updated_at
            FROM auctions
            ORDER BY updated_at DESC
            """
        )
        return cursor.fetchall()

    def get_auction_by_lot(self, lot_number: str) -> Optional[sqlite3.Row]:
        cursor = self._connection.cursor()
        cursor.execute(
            "SELECT * FROM auctions WHERE lot_number = ?",
            (lot_number,),
        )
        return cursor.fetchone()

    # ------------------------------------------------------------------
    # Bid helpers
    # ------------------------------------------------------------------
    def insert_bid(self, record: BidRecord) -> int:
        cursor = self._connection.cursor()
        cursor.execute(
            """
            INSERT INTO bids (
                auction_id, amount, currency, bidder_id, bid_timestamp, raw_payload
            ) VALUES (?, ?, ?, ?, ?, ?)
            """,
            (
                record.auction_id,
                record.amount,
                record.currency,
                record.bidder_id,
                record.timestamp.isoformat(),
                json.dumps(record.raw_payload),
            ),
        )
        self._connection.commit()
        return cursor.lastrowid

    def list_bids_for_auction(self, auction_id: int) -> List[sqlite3.Row]:
        cursor = self._connection.cursor()
        cursor.execute(
            """
            SELECT amount, currency, bidder_id, bid_timestamp
            FROM bids
            WHERE auction_id = ?
            ORDER BY bid_timestamp ASC
            """,
            (auction_id,),
        )
        return cursor.fetchall()

    # ------------------------------------------------------------------
    # Photo helpers
    # ------------------------------------------------------------------
    def insert_photos(self, photos: Iterable[PhotoRecord]) -> None:
        cursor = self._connection.cursor()
        cursor.executemany(
            """
            INSERT OR IGNORE INTO photos (
                auction_id, url, file_path, downloaded_at
            ) VALUES (?, ?, ?, ?)
            """,
            (
                (
                    photo.auction_id,
                    photo.url,
                    photo.file_path,
                    photo.downloaded_at.isoformat(),
                )
                for photo in photos
            ),
        )
        self._connection.commit()

    def list_photos_for_auction(self, auction_id: int) -> List[sqlite3.Row]:
        cursor = self._connection.cursor()
        cursor.execute(
            """
            SELECT url, file_path, downloaded_at
            FROM photos
            WHERE auction_id = ?
            ORDER BY downloaded_at DESC
            """,
            (auction_id,),
        )
        return cursor.fetchall()
