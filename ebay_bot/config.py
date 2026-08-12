"""Chargement de la configuration (variables d'environnement + config.yaml)."""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

import yaml
from dotenv import load_dotenv

load_dotenv()


@dataclass
class SearchConfig:
    name: str
    query: str
    max_price: float | None = None
    min_price: float | None = None
    reference_price: float | None = None


@dataclass
class Settings:
    ebay_client_id: str
    ebay_client_secret: str
    ebay_marketplace_id: str
    telegram_bot_token: str
    telegram_chat_id: str

    poll_interval_seconds: int
    category_ids: list[str]
    result_limit: int
    sort: str
    min_discount_pct: float
    searches: list[SearchConfig]
    include_keywords: list[str]
    exclude_keywords: list[str]


def _require_env(name: str) -> str:
    value = os.environ.get(name, "").strip()
    if not value:
        raise RuntimeError(
            f"Variable d'environnement manquante: {name}. "
            "Copiez .env.example vers .env et remplissez les valeurs."
        )
    return value


def load_settings(config_path: str | Path = "config.yaml") -> Settings:
    with open(config_path, "r", encoding="utf-8") as f:
        raw = yaml.safe_load(f)

    searches = [
        SearchConfig(
            name=s["name"],
            query=s["query"],
            max_price=s.get("max_price"),
            min_price=s.get("min_price"),
            reference_price=s.get("reference_price"),
        )
        for s in raw.get("searches", [])
    ]

    return Settings(
        ebay_client_id=_require_env("EBAY_CLIENT_ID"),
        ebay_client_secret=_require_env("EBAY_CLIENT_SECRET"),
        ebay_marketplace_id=os.environ.get("EBAY_MARKETPLACE_ID", "EBAY_FR").strip(),
        telegram_bot_token=_require_env("TELEGRAM_BOT_TOKEN"),
        telegram_chat_id=_require_env("TELEGRAM_CHAT_ID"),
        poll_interval_seconds=int(raw.get("poll_interval_seconds", 300)),
        category_ids=[str(c) for c in raw.get("category_ids", [])],
        result_limit=int(raw.get("result_limit", 50)),
        sort=str(raw.get("sort", "newlyListed")),
        min_discount_pct=float(raw.get("min_discount_pct", 30)),
        searches=searches,
        include_keywords=[k.lower() for k in raw.get("include_keywords", [])],
        exclude_keywords=[k.lower() for k in raw.get("exclude_keywords", [])],
    )
