# garmin-coach

Coach de course à pied **local** et open source : il récupère tes sorties depuis Garmin Connect, les stocke sur ta machine et, à terme, les analyse (dashboard et coach conversationnel).

> **État actuel** : seul l'import depuis Garmin Connect (`coach login` et `coach sync`) est disponible. Le traitement des fichiers, les analyses, le dashboard et le coach arrivent dans les prochaines étapes.

Tes données restent sur ta machine. Le seul appel réseau est vers Garmin, pour l'import.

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
git clone <url-du-repo> garmin-coach
cd garmin-coach/backend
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

### Messages d'erreur fréquents

| Message | Cause | Solution |
|---|---|---|
| `No valid Garmin session, run coach login` | Tokens absents ou expirés | Lancer `uv run coach login` |
| `Garmin rejected the credentials or MFA code` | Email, mot de passe ou code MFA incorrect | Relancer `coach login` |
| `Stopped by Garmin rate limit` | Trop de requêtes envoyées à Garmin | Attendre un peu, puis relancer `coach sync` |

## 5. Où sont mes données ?

```
data/
└── raw/
    └── garmin/
        ├── fit/<activityId>.fit     # le fichier original de la montre, jamais modifié
        └── json/<activityId>.json   # le résumé de l'activité fourni par Garmin
```

Le dossier `data/` est ignoré par Git : tes données ne sont jamais publiées.

**Pour tout effacer** :
1. supprimer le dossier `data/` ;
2. supprimer le dossier des tokens (`~/.garminconnect`) ;
3. révoquer l'accès dans les paramètres de sécurité de ton compte Garmin. Supprimer les tokens en local ne les révoque pas chez Garmin.

## 6. Pour les développeurs

```bash
uv run pytest                 # tous les tests (sans réseau, avec une fausse source Garmin)
uv run pytest tests/unit/test_sync.py               # un fichier de tests
uv run pytest tests/unit/test_sync.py::test_second_sync_downloads_nothing  # un seul test
uv run ruff check .           # lint
uv run ruff format .          # formatage
```
