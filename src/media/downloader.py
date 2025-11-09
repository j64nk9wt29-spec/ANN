"""Download and persist vehicle photos."""
from __future__ import annotations

import hashlib
import logging
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable, List
from urllib.parse import urlparse
from urllib.request import Request, urlopen

logger = logging.getLogger(__name__)


@dataclass(slots=True)
class SavedPhoto:
    """Represents a downloaded photo on disk."""

    url: str
    file_path: Path


class MediaDownloader:
    """Handle downloading and storing auction imagery."""

    def __init__(self, media_root: Path) -> None:
        self.media_root = Path(media_root)
        self.media_root.mkdir(parents=True, exist_ok=True)

    def download_photos(self, lot_number: str, urls: Iterable[str]) -> List[SavedPhoto]:
        lot_dir = self.media_root / lot_number
        lot_dir.mkdir(parents=True, exist_ok=True)
        saved: List[SavedPhoto] = []
        for url in urls:
            try:
                path = self._download_single(lot_dir, url)
            except Exception as exc:  # pragma: no cover - network errors
                logger.warning("Failed to download %s: %s", url, exc)
                continue
            saved.append(SavedPhoto(url=url, file_path=path))
        return saved

    def _download_single(self, lot_dir: Path, url: str) -> Path:
        parsed = urlparse(url)
        extension = Path(parsed.path).suffix or ".jpg"
        file_name = hashlib.sha256(url.encode("utf-8")).hexdigest()[:16] + extension
        destination = lot_dir / file_name
        if destination.exists():
            logger.debug("Skipping download for %s (already exists)", url)
            return destination

        logger.info("Downloading %s -> %s", url, destination)
        request = Request(url, headers={"User-Agent": "ANN Copart Recorder/1.0"})
        with urlopen(request, timeout=30) as response:  # noqa: S310 - controlled URL
            data = response.read()
        destination.write_bytes(data)
        return destination
