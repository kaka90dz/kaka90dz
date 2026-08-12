"""Point d'entree du bot : boucle de veille eBay -> Telegram.

Usage:
    python -m ebay_bot.main              # boucle continue
    python -m ebay_bot.main --once        # un seul passage (pratique pour cron)
    python -m ebay_bot.main --dry-run     # affiche les resultats sans notifier
"""
from __future__ import annotations

import argparse
import logging
import time

from ebay_bot.config import Settings, load_settings
from ebay_bot.ebay_client import EbayClient
from ebay_bot.filters import evaluate
from ebay_bot.notifier import TelegramNotifier
from ebay_bot.storage import SeenStore

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
logger = logging.getLogger(__name__)


def run_once(
    settings: Settings,
    client: EbayClient,
    store: SeenStore,
    notifier: TelegramNotifier | None,
) -> int:
    total_matches = 0
    for search in settings.searches:
        try:
            listings = client.search(
                query=search.query,
                category_ids=settings.category_ids,
                max_price=search.max_price,
                min_price=search.min_price,
                limit=settings.result_limit,
                sort=settings.sort,
            )
        except Exception:
            logger.exception("Recherche eBay echouee pour %s", search.name)
            continue

        for listing in listings:
            if store.is_seen(listing.item_id):
                continue

            match = evaluate(
                listing=listing,
                include_keywords=settings.include_keywords,
                exclude_keywords=settings.exclude_keywords,
                reference_price=search.reference_price,
                min_discount_pct=settings.min_discount_pct,
            )

            store.mark_seen(listing.item_id)

            if match is None:
                continue

            total_matches += 1
            logger.info("Pepite: [%s] %s (%.2f %s)", search.name, listing.title, listing.price, listing.currency)
            if notifier is not None:
                try:
                    notifier.send_match(search.name, match)
                except Exception:
                    logger.exception("Envoi Telegram echoue pour %s", listing.item_id)

    return total_matches


def main() -> None:
    parser = argparse.ArgumentParser(description="Bot de veille iPhone eBay -> Telegram")
    parser.add_argument("--config", default="config.yaml", help="Chemin du fichier de configuration")
    parser.add_argument("--once", action="store_true", help="Un seul passage puis quitte")
    parser.add_argument("--dry-run", action="store_true", help="N'envoie aucune notification Telegram")
    args = parser.parse_args()

    settings = load_settings(args.config)
    client = EbayClient(settings.ebay_client_id, settings.ebay_client_secret, settings.ebay_marketplace_id)
    store = SeenStore()
    notifier = None if args.dry_run else TelegramNotifier(settings.telegram_bot_token, settings.telegram_chat_id)

    if args.once:
        found = run_once(settings, client, store, notifier)
        logger.info("Termine : %d pepite(s) trouvee(s)", found)
        return

    logger.info("Demarrage de la boucle de veille (intervalle: %ds)", settings.poll_interval_seconds)
    while True:
        try:
            run_once(settings, client, store, notifier)
        except Exception:
            logger.exception("Erreur inattendue dans la boucle principale")
        time.sleep(settings.poll_interval_seconds)


if __name__ == "__main__":
    main()
