"""
sources/easycash.py

Scrape les prix de RACHAT GARANTI d'EasyCash (prix.easycash.fr) pour
tous les iPhone, aux 3 états proposés (A = parfait, B = bon, C = correct).
EasyCash n'achète que des téléphones fonctionnels — pas d'écran cassé,
pas de "pour pièces". Ces prix servent donc de référence pour la
revente APRÈS réparation, pas pour l'état brut d'une annonce Vinted.

Structure réelle du site (vérifiée en conditions réelles) :
    /vendez/Smartphones/APPLE/{modele}
        -> liste de couleurs, chacune avec un <a data-cy-btn="step_action">
           dans un conteneur div.js-layout-simple-list-item. Le href est
           déjà correctement formé par le site (parfois avec un
           double-encodage sur les accents, ex "Lumi%25C3%25A8re") : on
           le réutilise tel quel plutôt que de le reconstruire nous-mêmes.
    {href couleur}
        -> liste de stockages ("128 Go", etc.), chacun avec un
           <a data-cy-btn="step_action"> dans div.liste > div.item.
           Pas d'id produit à ce stade.
    {href stockage}
        -> redirige (avec follow_redirects) vers une page de sélection
           d'état /vendez/grade/... qui contient 3 (parfois 4, dont un
           lien externe "état non fonctionnel" à ignorer) liens
           <a data-cy-grade="A|B|C" href=".../fiche-produit/...?id=X&grade=Y">.
           C'est cette page qui révèle l'id produit — inutile de le
           deviner.
    {href fiche-produit}
        -> page finale. Le prix est affiché dans
           <span class="sell-price--price">212,00<svg .../></span> —
           attention, le symbole "€" n'existe PAS comme caractère dans le
           HTML (c'est une icône SVG), donc chercher un "€" dans le texte
           ne fonctionne jamais.

ATTENTION ANTI-BOT : EasyCash a une protection plus stricte que Vinted.
Ce module doit être exécuté LENTEMENT (délai entre chaque requête) et
MANUELLEMENT/PÉRIODIQUEMENT (pas à chaque cycle de scan), via la
commande /refresheasycash. Testé en conditions réelles : aucun blocage
observé (uniquement des 200 OK) avec les headers ci-dessous et un délai
de quelques secondes entre requêtes, mais rester prudent sur un run
complet (~30 modèles x ~6 couleurs x ~3 stockages x 3 grades).
"""

import re
import time
import logging
from typing import Optional
from urllib.parse import urljoin

import httpx
from bs4 import BeautifulSoup

logger = logging.getLogger(__name__)

BASE_URL = "https://prix.easycash.fr"

# Délai entre chaque requête, en secondes — volontairement prudent
# vu la protection anti-bot plus stricte que Vinted. À ajuster selon
# les résultats réels (augmenter si blocages, on n'est pas pressés
# puisqu'on ne rafraîchit que tous les ~2 mois).
REQUEST_DELAY_SECONDS = 3.0

GRADES = ["A", "B", "C"]
GRADE_LABELS = {"A": "Parfait état", "B": "Bon état", "C": "État correct"}

# Liste de départ — à ajuster si un modèle ne se charge pas. Les
# modèles "mini" sont gérés automatiquement pour la casse (voir
# _model_slug_variants) : pas besoin d'écrire "Mini" ici. Vérifier
# /vendez/Smartphones/APPLE/{modele} manuellement si un modèle échoue
# systématiquement pour une autre raison.
IPHONE_MODELS = [
    "iPhone SE",
    "iPhone SE (2020)",
    "iPhone SE (2022)",
    "iPhone X",
    "iPhone XR",
    "iPhone XS",
    "iPhone XS Max",
    "iPhone 11",
    "iPhone 11 Pro",
    "iPhone 11 Pro Max",
    "iPhone 12",
    "iPhone 12 mini",
    "iPhone 12 Pro",
    "iPhone 12 Pro Max",
    "iPhone 13",
    "iPhone 13 mini",
    "iPhone 13 Pro",
    "iPhone 13 Pro Max",
    "iPhone 14",
    "iPhone 14 Plus",
    "iPhone 14 Pro",
    "iPhone 14 Pro Max",
    "iPhone 15",
    "iPhone 15 Plus",
    "iPhone 15 Pro",
    "iPhone 15 Pro Max",
    "iPhone 16",
    "iPhone 16 Plus",
    "iPhone 16 Pro",
    "iPhone 16 Pro Max",
]

_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
    ),
    "Accept-Language": "fr-FR,fr;q=0.9",
}

_STORAGE_RE = re.compile(r"(\d+)\s*Go")


def _slugify_model(model: str) -> str:
    """Convertit 'iPhone 13 Pro Max' en 'iPhone+13+Pro+Max' pour l'URL."""
    return model.replace(" ", "+")


def _get(client: httpx.Client, url: str) -> Optional[BeautifulSoup]:
    try:
        response = client.get(url, headers=_HEADERS, timeout=15, follow_redirects=True)
    except httpx.HTTPError:
        logger.exception("Échec requête EasyCash: %s", url)
        return None
    if response.status_code != 200:
        logger.warning("EasyCash a répondu %s pour %s", response.status_code, url)
        return None
    time.sleep(REQUEST_DELAY_SECONDS)
    return BeautifulSoup(response.text, "html.parser")


def _extract_colors(soup: BeautifulSoup) -> list[dict]:
    """Extrait (nom couleur, href) depuis la page de sélection couleur.
    Les liens sont scopés à div.js-layout-simple-list-item pour éviter
    d'attraper les liens de navigation/breadcrumb qui pointent aussi
    vers des URLs contenant '/Smartphones/APPLE/'."""
    colors = []
    seen = set()
    for item in soup.select("div.js-layout-simple-list-item a[data-cy-btn='step_action']"):
        name = item.get_text(strip=True)
        href = item.get("href")
        if not name or not href or name in seen:
            continue
        seen.add(name)
        colors.append({"name": name, "href": href})
    return colors


def _extract_storage_options(soup: BeautifulSoup) -> list[dict]:
    """Extrait (stockage_Go, href) depuis la page couleur. Pas d'id
    produit à ce stade — il n'apparaît que sur la page de grade.

    Le stockage 1 To est affiché "1 000 Go" avec un espace fine
    insécable (U+202F) comme séparateur de milliers. Sans le retirer,
    la regex matche uniquement "000 Go" et renvoie 0 au lieu de 1000 —
    on retire donc tous les espaces (y compris \\u202f/\\u00a0) avant
    d'appliquer la regex."""
    options = []
    for item in soup.select("div.liste div.item a[data-cy-btn='step_action']"):
        href = item.get("href")
        text = re.sub(r"\s+", "", item.get_text(strip=True))
        match = _STORAGE_RE.search(text)
        if not href or not match:
            continue
        options.append({"storage_gb": int(match.group(1)), "href": href})
    return options


def _extract_grade_links(soup: BeautifulSoup) -> list[dict]:
    """Extrait les 3 liens fiche-produit (A/B/C) depuis la page de grade.
    Un 4e lien ("état non fonctionnel") pointe vers un site externe
    (ecologic-france.com) et doit être ignoré."""
    links = []
    for item in soup.select("a[data-cy-grade]"):
        grade = item.get("data-cy-grade")
        href = item.get("href")
        if grade not in GRADES or not href or "fiche-produit" not in href:
            continue
        links.append({"grade": grade, "href": href})
    return links


def _extract_price(soup: BeautifulSoup) -> Optional[float]:
    """Extrait le prix affiché sur la page fiche-produit. Le symbole '€'
    est une icône SVG, pas un caractère du texte — on lit donc juste le
    nombre dans span.sell-price--price."""
    el = soup.select_one("span.sell-price--price")
    if el is None:
        return None
    text = el.get_text(strip=True)
    match = re.search(r"(\d+(?:[.,]\d{1,2})?)", text)
    if not match:
        return None
    return float(match.group(1).replace(",", "."))


def _model_slug_variants(model: str) -> list[str]:
    """Renvoie les variantes de slug à essayer pour un modèle.

    EasyCash est sensible à la casse sur "mini"/"Mini" et — pire —
    les deux casses renvoient chacune une page 200 avec un
    sous-ensemble DIFFÉRENT et non-redondant des couleurs réelles
    (vérifié manuellement : "iPhone 13 mini" et "iPhone 13 Mini"
    renvoient des couleurs presque totalement disjointes qui, une
    fois réunies, couvrent l'ensemble des couleurs officielles du
    modèle). Il faut donc interroger les deux casses et fusionner."""
    if "mini" in model.lower():
        base = re.sub(r"(?i)mini", "", model).rstrip()
        return [f"{base} mini", f"{base} Mini"]
    return [model]


def crawl_model(client: httpx.Client, model: str) -> list[dict]:
    """Parcourt un modèle : toutes ses couleurs, tous ses stockages,
    les 3 grades. Retourne une liste de résultats prêts pour la BDD."""
    results = []

    colors = []
    seen_color_names = set()
    for variant in _model_slug_variants(model):
        variant_slug = _slugify_model(variant)
        color_page_url = f"{BASE_URL}/vendez/Smartphones/APPLE/{variant_slug}"
        soup = _get(client, color_page_url)
        if soup is None:
            continue
        for color in _extract_colors(soup):
            if color["name"] in seen_color_names:
                continue
            seen_color_names.add(color["name"])
            colors.append(color)

    if not colors:
        logger.warning("Aucune couleur trouvée pour %s — slug probablement incorrect", model)
        return results

    for color in colors:
        storage_page_url = urljoin(BASE_URL, color["href"])
        storage_soup = _get(client, storage_page_url)
        if storage_soup is None:
            continue

        storage_options = _extract_storage_options(storage_soup)
        if not storage_options:
            logger.warning("Aucun stockage trouvé pour %s / %s", model, color["name"])
            continue

        for option in storage_options:
            grade_page_url = urljoin(BASE_URL, option["href"])
            grade_soup = _get(client, grade_page_url)
            if grade_soup is None:
                continue

            grade_links = _extract_grade_links(grade_soup)
            if not grade_links:
                logger.warning(
                    "Aucun grade trouvé pour %s / %s / %dGo",
                    model, color["name"], option["storage_gb"],
                )
                continue

            for grade_link in grade_links:
                fiche_url = urljoin(BASE_URL, grade_link["href"])
                fiche_soup = _get(client, fiche_url)
                if fiche_soup is None:
                    continue
                price = _extract_price(fiche_soup)
                if price is None:
                    logger.warning("Prix introuvable: %s", fiche_url)
                    continue
                results.append({
                    "model": model,
                    "color": color["name"],
                    "storage_gb": option["storage_gb"],
                    "grade": grade_link["grade"],
                    "price_eur": price,
                })
                logger.info(
                    "EasyCash %s %s %dGo [%s]: %.2f€",
                    model, color["name"], option["storage_gb"], grade_link["grade"], price,
                )

    return results


def crawl_all() -> list[dict]:
    """Parcourt tous les modèles de IPHONE_MODELS. Peut prendre plusieurs
    dizaines de minutes vu le délai volontaire entre requêtes — à lancer
    manuellement, pas dans le cycle de scan automatique."""
    all_results = []
    with httpx.Client() as client:
        for model in IPHONE_MODELS:
            logger.info("Scan EasyCash — modèle: %s", model)
            all_results.extend(crawl_model(client, model))
    return all_results
