from __future__ import annotations

import sqlite3
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator

from app.config import Settings, settings
from app.services.profile_store import ProfileMode


class DatabaseManager:
    """Manages isolated SQLite connections for Private Mode and Demo Mode."""

    def __init__(self, cfg: Settings = settings) -> None:
        self.cfg = cfg

    def db_path(self, mode: ProfileMode) -> Path:
        self.cfg.private_dir.mkdir(parents=True, exist_ok=True)
        return self.cfg.private_db_path if mode == "private" else self.cfg.demo_db_path

    @contextmanager
    def connect(self, mode: ProfileMode) -> Iterator[sqlite3.Connection]:
        path = self.db_path(mode)
        conn = sqlite3.connect(str(path), timeout=15.0)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA journal_mode=WAL;")
        conn.execute("PRAGMA foreign_keys=ON;")
        try:
            yield conn
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()
