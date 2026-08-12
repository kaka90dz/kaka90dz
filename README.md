# eBay iPhone Bot

Bot de veille qui surveille les annonces eBay (via l'**API officielle eBay
Browse**, pas de scraping HTML) a la recherche d'iPhone decotes ou
endommages (ecran casse, batterie a changer, panne...) a reparer et
revendre, et envoie une alerte **Telegram** des qu'une bonne affaire apparait.
Les annonces avec blocage iCloud / Find My iPhone / verrouillage sont
exclues automatiquement.

Le bot ne fait qu'alerter : c'est vous qui decidez d'acheter ou non en
cliquant sur le lien de l'annonce.

## 1. Prerequis

### Compte developpeur eBay
1. Creez un compte sur https://developer.ebay.com et generez des cles
   **Production** (My Account > Application Keys). Vous avez besoin du
   `Client ID` et du `Client Secret`.
2. L'API utilisee est **Browse API** (`buy/browse/v1/item_summary/search`),
   incluse dans l'acces standard "Buy APIs".

### Bot Telegram
1. Parlez a [@BotFather](https://t.me/BotFather), faites `/newbot`, notez le
   token fourni.
2. Recuperez votre `chat_id` : envoyez un message a votre bot puis appelez
   `https://api.telegram.org/bot<TOKEN>/getUpdates` pour lire le champ
   `chat.id` (ou utilisez [@userinfobot](https://t.me/userinfobot) pour votre
   propre id si vous voulez recevoir les alertes en prive).

## 2. Configuration

```bash
cp .env.example .env
# puis remplissez EBAY_CLIENT_ID, EBAY_CLIENT_SECRET, TELEGRAM_BOT_TOKEN, TELEGRAM_CHAT_ID
```

Editez `config.yaml` :
- `searches` : la liste des modeles iPhone a suivre, avec `min_price`
  (en dessous, ce sont quasi toujours des accessoires/pieces detachees,
  pas des telephones), `max_price` (budget max) et `reference_price`
  (prix de revente habituel en bon etat, utilise pour calculer la decote).
- `include_keywords` / `exclude_keywords` : mots-cles qui font qu'une
  annonce est consideree comme une pepite (casse, batterie...) ou au
  contraire ignoree (iCloud, verrouille...).
- `min_discount_pct` : decote minimale (%) pour declencher une alerte meme
  sans mot-cle explicite.
- `poll_interval_seconds` : frequence de verification.

## 3. Lancement

### En local
```bash
pip install -r requirements.txt
python -m ebay_bot.main --once --dry-run   # test rapide sans notifier
python -m ebay_bot.main                     # boucle continue
```

### Avec Docker
```bash
docker compose up -d --build
docker compose logs -f
```

### Sur Railway

Le depot contient un `railway.toml` : Railway detecte automatiquement le
`Dockerfile` et lance le bot en service de fond (pas de port HTTP a
exposer, c'est normal pour ce type de worker).

1. Sur [railway.app](https://railway.app) : **New Project > Deploy from
   GitHub repo**, choisissez `kaka90dz/kaka90dz` et la branche a deployer.
2. Dans **Settings > Variables** du service, ajoutez ces variables
   (jamais dans le code ni dans un chat, uniquement ici) :
   `EBAY_CLIENT_ID`, `EBAY_CLIENT_SECRET`, `EBAY_MARKETPLACE_ID`,
   `TELEGRAM_BOT_TOKEN`, `TELEGRAM_CHAT_ID`.
3. Dans **Settings > Volumes**, ajoutez un volume monte sur `/app/data`
   pour conserver `seen_items.json` (l'historique anti-doublons) entre les
   redeploiements.
4. Railway build et lance automatiquement `python -m ebay_bot.main` a
   chaque push sur la branche connectee. Suivez les logs dans l'onglet
   **Deployments**.

## 4. Bon a savoir / limites

- L'API Browse ne donne acces qu'aux annonces **actives**, pas a
  l'historique des ventes conclues : le "prix de marche" est donc defini
  manuellement via `reference_price` dans `config.yaml` (a ajuster selon vos
  observations du marche).
- Respectez les CGU et les limites de taux de l'API eBay (pas de scraping,
  pas de sur-sollicitation). L'intervalle par defaut (5 min) est raisonnable
  pour un usage personnel.
- Ce bot **n'achete jamais automatiquement** : il notifie seulement.
  L'achat, l'evaluation de l'etat reel du produit et la revente restent de
  votre responsabilite (garantie, declaration honnete de l'etat, respect du
  statut professionnel/TVA applicable a votre activite de revente).
- Le fichier `data/seen_items.json` garde la trace des annonces deja vues
  pour eviter les doublons de notification (conserve 30 jours).
