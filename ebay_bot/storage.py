"""Persistance simple des annonces deja notifiees (evite les doublons)."""
from __future__ import annotations

import json
import time
from pathlib import Path

RETENTION_SECONDS = 30 * 24 * 3600  # 30 jours


class SeenStore:
    def __init__(self, path: str | Path = "data/seen_items.json"):
        self._path = Path(path)
        self._path.parent.mkdir(parents=True, exist_ok=True)
        self._seen: dict[str, float] = self._load()

    def _load(self) -> dict[str, float]:
        if not self._path.exists():
            return {}
        try:
            with open(self._path, "r", encoding="utf-8") as f:
                return json.load(f)
        except (json.JSONDecodeError, OSError):
            return {}

    def _save(self) -> None:
        with open(self._path, "w", encoding="utf-8") as f:
            json.dump(self._seen, f)

    def is_seen(self, item_id: str) -> bool:
        return item_id in self._seen

    def mark_seen(self, item_id: str) -> None:
        self._seen[item_id] = time.time()
        self._prune()
        self._save()

    def _prune(self) -> None:
        cutoff = time.time() - RETENTION_SECONDS
        self._seen = {k: v for k, v in self._seen.items() if v >= cutoff}
