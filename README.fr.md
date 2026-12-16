# running-coach

🇬🇧 [English](README.md) · 🇫🇷 Français

Analyste de course à pied **local** et open source : il importe tes sorties depuis Garmin Connect, les stocke sur ta machine et répond à une question : **mon endurance aérobie progresse-t-elle ?** Deux mesures y répondent (le facteur d'efficacité et l'allure par plage de fréquence cardiaque), et chaque chiffre a une définition écrite dans [`science.md`](science.md) (en anglais). Un coach, Aero, explique les résultats en s'appuyant sur tes sorties.

> Ce fichier est le guide détaillé, en français. La présentation du projet est dans le [README en anglais](README.md).

**Où vont tes données.** Tes sorties restent sur ta machine. Le réseau n'est utilisé que pour l'import depuis Garmin, et, si tu actives Aero avec un modèle distant, pour lui envoyer les **résultats d'analyse** de tes sorties (jamais les fichiers FIT ni le tracé GPS). Aero est désactivé tant que `AERO_API_KEY` est vide : tout le reste fonctionne sans.

Deux façons de lancer l'application :
- **avec Docker** (recommandé pour l'utiliser) : une seule commande, sans installer Python ni Node. Voir ci-dessous ;
- **sans Docker** (pour développer) : sections 1 à 6.

---

## Lancer avec Docker

### Prérequis

- **Docker** avec Compose : [Docker Desktop](https://www.docker.com/products/docker-desktop/) sur macOS et Windows, Docker Engine et le plugin Compose sous Linux. Vérifie avec `docker compose version`.
- **Un compte Garmin Connect** et **Git**.

### La première fois

Depuis la racine du repo :

```bash
git clone https://github.com/ismailmarcil/running-coach
cd running-coach
cp .env.example .env          # puis ouvre .env et règle TZ (ton fuseau, ex. Europe/Paris)
```

Sous Linux seulement, mets aussi dans `.env` tes identifiants (`id -u` pour `UID`, `id -g` pour `GID`), et crée le dossier des tokens, sinon Docker le crée au nom de `root` :

```bash
mkdir -p ~/.garminconnect
```

Puis connecte-toi à Garmin (même questions que `coach login`, voir section 4) et lance l'application :

```bash
docker compose run --rm api coach login
docker compose up --build
```

Ouvre <http://localhost:3000>. Le premier lancement est plus long : Docker construit les images, puis la synchro importe les 365 derniers jours avant que l'API démarre.

### Ce que fait `docker compose up`

1. **Synchro** (`coach sync`) : récupère les sorties qui manquent. Si elle échoue (pas de tokens, pas de réseau, limite de Garmin), le message est dans les logs et la suite démarre quand même, avec les données déjà présentes.
2. **Traitement** (`coach process`) : range les nouveaux fichiers dans la base.
3. **API** (`coach serve`), puis le **dashboard** sur <http://localhost:3000>.

Une sortie arrivée sur Garmin Connect apparaît donc dans le dashboard au prochain `docker compose up`, sans autre commande.

### Commandes utiles

| Commande | Usage |
|---|---|
| `docker compose up --build` | Tout lancer (et reconstruire les images après une mise à jour du code). **Ctrl+C** pour arrêter |
| `docker compose up -d` | Lancer en arrière-plan |
| `docker compose down` | Arrêter et supprimer les conteneurs (tes données sont conservées) |
| `docker compose run --rm api coach login` | Se reconnecter à Garmin (tokens expirés) |
| `docker compose exec api coach sync` | Synchroniser pendant que l'application tourne |
| `docker compose exec api coach process` | Traiter les nouveaux fichiers et voir le bilan |
| `docker compose logs api` | Revoir les logs, dont les bilans de la synchro et du traitement au démarrage |

### Où sont les données ?

Au même endroit que sans Docker : `data/` à la racine du repo, et les tokens dans `~/.garminconnect`. Ces deux dossiers de ta machine sont **montés** dans le conteneur de l'API : il les lit et les écrit directement, ce n'est pas une copie. Les images Docker ne contiennent que le code : supprimer les conteneurs ou les images ne supprime aucune donnée.

### Sécurité

Seul le dashboard est accessible, et seulement depuis ta machine (`127.0.0.1:3000`). L'API n'est joignable que par le dashboard, à l'intérieur de Docker : aucun autre appareil du réseau ne peut lire tes sorties.

### À savoir

- Ne lance pas en même temps `docker compose up` et `uv run coach serve` : ils utiliseraient la même base.
- Le port 3000 doit être libre : arrête `npm run dev` avant `docker compose up`.
- Sans `TZ` dans `.env`, Docker refuse de démarrer (`required variable TZ is missing a value`) : sans fuseau, la semaine en cours serait fausse.

---

## 1. Prérequis

- **Python 3.12** ou plus récent.
- **[uv](https://docs.astral.sh/uv/)**, le gestionnaire de projet Python. Pour l'installer :
  ```bash
  curl -LsSf https://astral.sh/uv/install.sh | sh
  ```
  Puis ferme et rouvre ton terminal, et vérifie avec `uv --version`.
- **Un compte Garmin Connect** avec des activités de course.
- **Git**, pour récupérer le code.

## 2. Installation

```bash
git clone https://github.com/ismailmarcil/running-coach
cd running-coach/backend
uv sync
```

`uv sync` crée un environnement Python isolé (le dossier `.venv/`) et y installe toutes les dépendances. Tu n'as rien à installer d'autre.

Pour vérifier que tout fonctionne :

```bash
uv run coach --help
```

> **Toutes les commandes de ce README se lancent depuis le dossier `backend/`.** Le préfixe `uv run` exécute la commande dans l'environnement du projet.

## 3. Configuration (facultative)

L'application fonctionne sans configuration : chaque réglage a une valeur par défaut. Pour en changer, copie le fichier d'exemple et modifie-le :

```bash
cp .env.example .env
```

| Variable | Défaut | Rôle |
|---|---|---|
| `COACH_DATA_DIR` | `../data` | Dossier où sont stockées tes données |
| `COACH_SYNC_DEFAULT_DAYS` | `365` | Nombre de jours relus par `coach sync` sans `--since` |
| `COACH_SYNC_DELAY_S` | `1` | Pause (en secondes) entre deux téléchargements |
| `GARMINTOKENS` | `~/.garminconnect` | Dossier où sont enregistrés tes tokens Garmin |

Le fichier `.env` n'est jamais commité.

## 4. Utilisation

### `coach login` : se connecter à Garmin

```bash
uv run coach login
```

La commande te demande :
1. ton **email** Garmin ;
2. ton **mot de passe**, en saisie masquée (rien ne s'affiche quand tu tapes, c'est normal) ;
3. un **code MFA**, seulement si la double authentification est activée sur ton compte.

Si la connexion réussit, des **tokens** (des jetons d'accès) sont enregistrés dans `~/.garminconnect`. Ton mot de passe, lui, n'est **jamais** enregistré. Tu n'as besoin de te connecter qu'une fois : les commandes suivantes réutilisent les tokens.

### `coach sync` : importer tes sorties

```bash
uv run coach sync                     # les 365 derniers jours
uv run coach sync --since 2026-01-01  # depuis une date précise (format AAAA-MM-JJ)
```

La commande :
- liste tes activités de **course** sur Garmin Connect depuis la date de départ ;
- ignore celles déjà téléchargées, sans les retélécharger ;
- télécharge les autres, de la plus ancienne à la plus récente, avec une courte pause entre chacune ;
- affiche un bilan :
  ```
  Imported: 12
  Already present: 40
  Failed: 0
  ```

Tu peux la relancer autant de fois que tu veux : seules les nouvelles sorties sont téléchargées. Si elle est interrompue (Ctrl+C, coupure réseau, limite de Garmin), relance-la simplement : elle reprend là où elle s'était arrêtée, sans doublon.

**Codes de sortie** : `0` si tout s'est bien passé, `1` sinon (session absente ou expirée, limite de Garmin atteinte, activité en erreur).

### `coach process` : ranger tes sorties dans la base

```bash
uv run coach process
```

La commande lit tous les fichiers FIT téléchargés (`data/raw/`) et enregistre chaque sortie, avec ses tours, dans une base SQLite (`data/coach.db`). C'est cette base que les analyses utiliseront.

- La base est créée au premier lancement, et mise à jour automatiquement si l'application évolue : aucune autre commande à lancer.
- Seuls les fichiers pas encore traités sont lus : tu peux la relancer après chaque `coach sync`.
- Une même sortie arrivée deux fois (par exemple par deux sources) n'est enregistrée qu'une fois.
- Un fichier illisible, ou qui n'est pas une course, est signalé dans le bilan sans bloquer les autres.

```
Processed: 3
Already present: 25
Duplicates: 0
Failed: 0
```

**La base est reconstructible** : tu peux supprimer `data/coach.db` à tout moment, puis relancer `coach process` pour la recréer à l'identique à partir des fichiers bruts.

**Codes de sortie** : `0` si tout s'est bien passé, `1` si au moins un fichier est en erreur.

### `coach serve` : lancer l'API locale

```bash
uv run coach serve              # http://127.0.0.1:8000
uv run coach serve --port 8001  # si le port 8000 est déjà pris
```

La commande démarre l'API qu'utilisera le dashboard. Elle reste au premier plan : **Ctrl+C** pour l'arrêter. Lance `coach process` avant, sinon la base est vide (l'API répond quand même, avec des listes vides).

L'API n'écoute que sur ta machine (`127.0.0.1`) : aucun autre appareil du réseau ne peut lire tes sorties.

**Pour l'essayer**, ouvre <http://127.0.0.1:8000/docs> dans ton navigateur : c'est une documentation interactive (bouton *Try it out*) générée automatiquement.

| Route | Réponse |
|---|---|
| `GET /api/activities?from=2026-01-01&to=2026-12-31` | Les cartes des sorties de la période (bornes incluses, dates locales), de la plus récente à la plus ancienne |
| `GET /api/activities/{id}` | Une sortie et le détail de chacun de ses tours ; `404` si l'id est inconnu |
| `GET /api/weeks?from=…&to=…` | Le bilan par semaine (lundi → dimanche) : distance, durée, nombre de sorties et leurs cartes, de la semaine la plus récente à la plus ancienne |

Les dates sont au format `AAAA-MM-JJ` (`422` sinon, ou si `from` est après `to`). Elles sont obligatoires pour `/api/activities`.

Pour `/api/weeks`, elles sont facultatives :
- sans dates : les **12 dernières semaines**, semaine en cours comprise ;
- avec seulement `to` : les 12 semaines qui finissent à cette date ;
- une période qui commence ou finit en milieu de semaine compte la semaine entière ;
- les semaines sans sortie apparaissent, avec des valeurs à 0 ;
- la semaine en cours est marquée `"is_complete": false`. Les valeurs sont en unités internes : mètres, secondes, allure en **secondes par kilomètre** (330 = 5:30 /km), bpm. Les heures sont celles du lieu de la sortie.

Exemple de carte :

```json
{
  "id": 2,
  "title": "Course du 25/05/2026",
  "start_time_local": "2026-05-25T22:10:27",
  "distance_m": 4999.09,
  "duration_s": 1933.26,
  "avg_pace_s_per_km": 386.7,
  "avg_hr": 174
}
```

Le titre est le nom de l'activité sur Garmin Connect, sinon « Course du <date> ». L'`id` peut changer si la base est reconstruite.

### Dashboard : voir tes sorties dans le navigateur

Prérequis : **Node.js 20.9 ou plus récent** (avec npm). Vérifie avec `node -v`.

Dans un premier terminal, lance l'API (depuis `backend/`) :

```bash
uv run coach serve
```

Dans un second terminal, lance le dashboard (depuis `frontend/`) :

```bash
cd ../frontend
npm install      # la première fois seulement
npm run dev
```

Puis ouvre <http://localhost:3000>. La page **Overview** montre :
- un sélecteur de période : `4W`, `12W` (par défaut), `6M`, `1Y` (des semaines complètes jusqu'à la semaine en cours) ou `Custom` (deux dates). La période est gardée dans l'adresse de la page : tu peux la mettre en favori ;
- le graphique de tes totaux par semaine (distance, temps ou nombre de sorties ; survole un point pour le détail) ;
- tes sorties de la période, deux par ligne.

Le thème clair ou sombre suit le réglage de ton système. Si l'API n'est pas lancée, la page te le dit. Le navigateur ne parle qu'au dashboard, qui interroge l'API sur ta machine : rien ne sort de chez toi.

Si l'API tourne sur un autre port (`coach serve --port 8001`), crée `frontend/.env.local` avec `API_URL=http://127.0.0.1:8001`.

### `coach inspect` : voir ce qui est extrait d'un fichier FIT

```bash
uv run coach inspect ../data/raw/garmin/fit/<activityId>.fit
```

La commande lit un fichier FIT et affiche ce que l'application en extrait, **sans rien enregistrer** :
- le résumé de la sortie : date et heure (UTC et locale), distance, temps, vitesse moyenne, FC moyenne et maximale, semaine ISO ;
- le détail de chaque tour (*lap*), sous forme de tableau.

Les valeurs sont affichées brutes, dans les unités internes : mètres, secondes, m/s, bpm. Utile pour comparer avec Garmin Connect, ou pour savoir quelles données sont disponibles pour les analyses.

Un fichier illisible, ou qui n'est pas une sortie de course, affiche `Cannot parse …` et renvoie le code de sortie `1`.

### Messages d'erreur fréquents

| Message | Cause | Solution |
|---|---|---|
| `No valid Garmin session, run coach login` | Tokens absents ou expirés | Lancer `uv run coach login` |
| `Garmin rejected the credentials or MFA code` | Email, mot de passe ou code MFA incorrect | Relancer `coach login` |
| `Stopped by Garmin rate limit` | Trop de requêtes envoyées à Garmin | Attendre un peu, puis relancer `coach sync` |
| `Cannot parse … Not a run` | Le fichier FIT n'est pas une sortie de course | Normal : seules les courses sont exploitées |
| `Cannot parse … Missing field: local_timestamp` | Le FIT ne donne pas l'heure locale (appareil non Garmin) | Pas encore pris en charge |

## 5. Où sont mes données ?

```
data/
├── raw/                             # source de vérité : ce que coach sync a téléchargé
│   └── garmin/
│       ├── fit/<activityId>.fit     # le fichier original de la montre, jamais modifié
│       └── json/<activityId>.json   # le résumé de l'activité fourni par Garmin
└── coach.db                         # base SQLite créée par coach process (reconstructible)
```

Le dossier `data/` est ignoré par Git : tes données ne sont jamais publiées. Les fichiers `coach.db-wal` et `coach.db-shm` qui peuvent apparaître à côté de la base sont normaux (journal de SQLite).

### Explorer la base

La base contient deux tables : `activities` (une ligne par sortie) et `laps` (une ligne par tour, reliée à sa sortie par `activity_id`). La lire ne présente aucun risque ; et même en cas de modification, `coach process` la reconstruit.

**En ligne de commande**, avec `sqlite3`, déjà installé sur macOS :

```bash
sqlite3 ../data/coach.db      # depuis backend/
```

```sql
.tables                       -- liste des tables
.schema activities            -- structure d'une table
.headers on
.mode column                  -- affichage en colonnes alignées
SELECT id, external_id, name, local_date, distance_m, avg_hr FROM activities;
SELECT lap_index, distance_m, timer_time_s, avg_hr, "trigger" FROM laps WHERE activity_id = 1;
SELECT iso_year, iso_week, count(*) AS runs, sum(distance_m) / 1000 AS km
  FROM activities GROUP BY iso_year, iso_week;    -- volume par semaine
.quit
```

Les valeurs sont en unités internes : mètres, secondes, m/s, bpm. Les dates `*_utc` sont en UTC, `start_time_local` est l'heure locale du lieu de la sortie.

**Avec une interface graphique**, au choix :
- **VS Code** : installer l'extension **SQLite Viewer** (panneau Extensions, `Cmd+Shift+X`, rechercher « SQLite Viewer »), puis cliquer sur `data/coach.db` dans l'explorateur de fichiers. Les tables s'affichent comme un tableur, avec tri et filtres.
- **DB Browser for SQLite**, application gratuite : `brew install --cask db-browser-for-sqlite`, puis ouvrir `data/coach.db`.

**Pour tout effacer** :
1. supprimer le dossier `data/` ;
2. supprimer le dossier des tokens (`~/.garminconnect`) ;
3. révoquer l'accès dans les paramètres de sécurité de ton compte Garmin. Supprimer les tokens en local ne les révoque pas chez Garmin.

## 6. Pour les développeurs

**Dashboard** (depuis `frontend/`) :

```bash
npm run lint                  # lint
npm test                      # tests (Vitest, fonctions pures)
npm run build                 # build de production
npm run gen:api               # régénère les types de l'API (src/lib/api/schema.ts), API lancée
```

**Backend** (depuis `backend/`) :

```bash
uv run pytest                 # tous les tests (sans réseau, avec une fausse source Garmin)
uv run pytest tests/unit/test_sync.py               # un fichier de tests
uv run pytest tests/unit/test_sync.py::test_second_sync_downloads_nothing  # un seul test
uv run ruff check .           # lint
uv run ruff format .          # formatage
```

**Modifier le schéma de la base** (migrations Alembic) :

1. modifier les tables dans `src/coach/db/tables.py` ;
2. générer la migration : `uv run alembic revision --autogenerate -m "description"` ;
3. **relire et corriger** le fichier créé dans `migrations/versions/` (Alembic produit un brouillon ; une migration n'importe jamais le code de l'application) ;
4. vérifier : `uv run alembic check` doit répondre « No new upgrade operations detected », et `uv run pytest` doit passer.

Les utilisateurs n'ont rien à faire : `coach process` applique les migrations manquantes à chaque lancement.
