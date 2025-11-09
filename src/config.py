"""Application configuration helpers."""
from __future__ import annotations

from dataclasses import dataclass
import os
from pathlib import Path
from typing import Optional


@dataclass(slots=True)
class Settings:
    """Runtime configuration values loaded from environment variables."""

    database_path: Path = Path(os.getenv("ANN_DATABASE_PATH", "data/ann.db"))
    media_root: Path = Path(os.getenv("ANN_MEDIA_ROOT", "media"))
    websocket_url: Optional[str] = os.getenv("ANN_COPART_WS_URL")
    api_base_url: Optional[str] = os.getenv("ANN_COPART_API_BASE")
    rate_limit_seconds: float = float(os.getenv("ANN_RATE_LIMIT_SECONDS", "0.5"))

    def prepare(self) -> "Settings":
        """Ensure directories referenced by the settings exist."""
        if self.database_path.parent != Path("."):
            self.database_path.parent.mkdir(parents=True, exist_ok=True)
        self.media_root.mkdir(parents=True, exist_ok=True)
        return self


def load_settings() -> Settings:
    """Return initialized settings for the current environment."""

    return Settings().prepare()
