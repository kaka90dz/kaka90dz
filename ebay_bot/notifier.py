"""Envoi des alertes sur Telegram."""
from __future__ import annotations

import html
import logging

import requests

from ebay_bot.filters import Match

logger = logging.getLogger(__name__)

API_BASE = "https://api.telegram.org"

CURRENCY_SYMBOLS = {"EUR": "€", "USD": "$", "GBP": "£"}


class TelegramNotifier:
    def __init__(self, bot_token: str, chat_id: str):
        self._bot_token = bot_token
        self._chat_id = chat_id

    def send_match(self, search_name: str, match: Match) -> None:
        listing = match.listing
        icon = "🛠️" if match.matched_keywords else "💰"
        currency = CURRENCY_SYMBOLS.get(listing.currency, listing.currency)

        lines = [
            f"{icon} <b>Pepite trouvee : {html.escape(search_name)}</b>",
            "",
            f"📱 {html.escape(listing.title)}",
            f"💶 Prix : <b>{listing.price:.2f} {currency}</b>",
        ]
        if match.discount_pct is not None:
            lines.append(f"📉 Decote estimee : <b>{match.discount_pct:.0f}%</b> vs prix de reference")
        if match.matched_keywords:
            lines.append(f"🔧 Mots-cles : {html.escape(', '.join(match.matched_keywords))}")
        if listing.condition:
            lines.append(f"🏷️ Etat annonce : {html.escape(listing.condition)}")
        lines.append("")
        lines.append(f'🔗 <a href="{html.escape(listing.url, quote=True)}">Voir l\'annonce sur eBay</a>')

        text = "\n".join(lines)

        if listing.image_url:
            self._send_photo(listing.image_url, text)
        else:
            self._send_text(text)

    def _send_text(self, text: str) -> None:
        self._post("sendMessage", {"chat_id": self._chat_id, "text": text, "parse_mode": "HTML"})

    def _send_photo(self, photo_url: str, caption: str) -> None:
        try:
            self._post(
                "sendPhoto",
                {
                    "chat_id": self._chat_id,
                    "photo": photo_url,
                    "caption": caption,
                    "parse_mode": "HTML",
                },
            )
        except RuntimeError:
            logger.warning("Echec envoi photo, repli sur message texte", exc_info=True)
            self._send_text(caption)

    def _post(self, method: str, payload: dict) -> None:
        url = f"{API_BASE}/bot{self._bot_token}/{method}"
        try:
            response = requests.post(url, data=payload, timeout=15)
            if not response.ok:
                logger.error("Erreur Telegram %s (statut %s): %s", method, response.status_code, response.text)
            response.raise_for_status()
        except requests.RequestException as exc:
            status = exc.response.status_code if exc.response is not None else "?"
            raise RuntimeError(f"Appel Telegram {method} echoue (statut {status})") from None
