"""Client pour l'API officielle eBay Browse (recherche d'annonces actives).

Utilise le flux OAuth2 "client credentials" (acces application, pas de
scraping HTML) : https://developer.ebay.com/api-docs/buy/browse/overview.html
"""
from __future__ import annotations

import base64
import logging
import time
from dataclasses import dataclass

import requests

logger = logging.getLogger(__name__)

OAUTH_URL = "https://api.ebay.com/identity/v1/oauth2/token"
SEARCH_URL = "https://api.ebay.com/buy/browse/v1/item_summary/search"
SCOPE = "https://api.ebay.com/oauth/api_scope"


@dataclass
class Listing:
    item_id: str
    title: str
    price: float
    currency: str
    condition: str
    url: str
    image_url: str | None
    short_description: str


class EbayClient:
    def __init__(self, client_id: str, client_secret: str, marketplace_id: str):
        self._client_id = client_id
        self._client_secret = client_secret
        self._marketplace_id = marketplace_id
        self._token: str | None = None
        self._token_expiry: float = 0.0

    def _get_token(self) -> str:
        if self._token and time.time() < self._token_expiry - 60:
            return self._token

        credentials = base64.b64encode(
            f"{self._client_id}:{self._client_secret}".encode()
        ).decode()
        response = requests.post(
            OAUTH_URL,
            headers={
                "Content-Type": "application/x-www-form-urlencoded",
                "Authorization": f"Basic {credentials}",
            },
            data={"grant_type": "client_credentials", "scope": SCOPE},
            timeout=15,
        )
        if not response.ok:
            logger.error(
                "Echec authentification eBay OAuth (statut %s): %s",
                response.status_code,
                response.text,
            )
        response.raise_for_status()
        payload = response.json()
        self._token = payload["access_token"]
        self._token_expiry = time.time() + payload.get("expires_in", 7200)
        return self._token

    def search(
        self,
        query: str,
        category_ids: list[str],
        max_price: float | None,
        min_price: float | None,
        limit: int,
        sort: str,
    ) -> list[Listing]:
        filters = []
        if category_ids:
            filters.append(f"categoryIds:{{{','.join(category_ids)}}}")
        if max_price or min_price:
            filters.append(f"price:[{min_price or ''}..{max_price or ''}]")
            filters.append("priceCurrency:EUR")

        params = {
            "q": query,
            "limit": str(limit),
            "sort": sort,
            "fieldgroups": "EXTENDED",
        }
        if filters:
            params["filter"] = ",".join(filters)

        headers = {
            "Authorization": f"Bearer {self._get_token()}",
            "X-EBAY-C-MARKETPLACE-ID": self._marketplace_id,
            "Content-Type": "application/json",
        }

        response = requests.get(SEARCH_URL, headers=headers, params=params, timeout=20)
        response.raise_for_status()
        data = response.json()

        listings = []
        for item in data.get("itemSummaries", []):
            price_info = item.get("price", {})
            image = item.get("image", {}).get("imageUrl")
            listings.append(
                Listing(
                    item_id=item["itemId"],
                    title=item.get("title", ""),
                    price=float(price_info.get("value", 0)),
                    currency=price_info.get("currency", "EUR"),
                    condition=item.get("condition", ""),
                    url=item.get("itemWebUrl", ""),
                    image_url=image,
                    short_description=item.get("shortDescription", ""),
                )
            )
        return listings
