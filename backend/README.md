# EventLink — Backend (FastAPI + MongoDB)

API du backend d'EventLink : centraliser les liens et opportunités partagés au sein de groupes.

## Stack

- **FastAPI** (async) + **Uvicorn**
- **MongoDB** via **Motor** (driver async)
- **JWT** (access + refresh) pour l'authentification
- **bcrypt** pour tout hashage de secret
- **Firebase Cloud Messaging** (optionnel — dégradation silencieuse si non configuré)

## Installation

```bash
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
mkdir -p ~/.config/eventlink
chmod 700 ~/.config/eventlink
cp .env.example ~/.config/eventlink/backend.env
chmod 600 ~/.config/eventlink/backend.env
# renseigner MONGODB_URI, JWT_SECRET_KEY, etc. dans ce fichier privé
```

## Lancement

```bash
bash scripts/run_local_api.sh
```

Documentation interactive : http://localhost:8000/docs

## Catalogue d'opportunités publiques

Le mobile EventLink ne contacte pas directement les fournisseurs. Il appelle le proxy
authentifié `GET /opportunities`, qui utilise la session JWT EventLink puis lit le
catalogue mis en cache par `eventlink-opportunity-agent`.

Variables de configuration côté backend :

- `OPPORTUNITY_AGENT_BASE_URL` : URL interne de l'API agent (par défaut
  `http://127.0.0.1:8100` lorsque les deux services tournent sur le même hôte).
- `OPPORTUNITY_AGENT_TIMEOUT_SECONDS` : délai maximal des appels au catalogue (8 s par défaut).
- `OPPORTUNITY_AGENT_SERVICE_TOKEN` : secret Bearer partagé avec `OPPORTUNITY_CATALOG_SERVICE_TOKEN` côté Agent. Lorsqu'il est vide, aucun en-tête Authorization n'est envoyé ; lorsqu'il est renseigné, il est transmis par le proxy et par Akin. Garder cette variable vide jusqu'à l'activation coordonnée des deux API.

Le service agent doit avoir l'approbation source explicite `REDISTRIBUTE_CONTENT`
avant que le proxy renvoie des données. Les réponses conservent les métadonnées
d'éligibilité fournies par la source, le lien vers l'annonce originale et l'avis HHS
de non-approbation. Chaque fiche inclut également une classification déterministe
versionnée : type de programme, public visé, indice étudiant indicatif, éligibilité
internationale séparée pour les personnes et les organisations, modalités de
financement et explications liées aux champs source. Les données calculées ne sont
pas persistées et ne remplacent pas l'annonce officielle. L'interface ne déduit
jamais l'éligibilité d'un pays à partir de la seule présence d'une annonce dans le
catalogue, ni le financement intégral à partir d'un montant publié.

## Tests

```bash
pip install -r requirements-dev.txt
pytest -v
```

Les tests utilisent `mongomock-motor` : aucune base MongoDB réelle n'est nécessaire pour les lancer.

## Architecture

```
app/
  config/     settings.py         → lecture des variables d'environnement
  database/   mongodb.py          → connexion Motor + création des index
  schemas/    *.py                → schémas Pydantic (requêtes/réponses)
  services/   *.py                → logique métier (indépendante de FastAPI)
  routes/     *.py                → endpoints HTTP
  utils/      security.py         → JWT, bcrypt, codes d'invitation
              dependencies.py     → get_current_user, require_group_member
              objectid.py         → PyObjectId (ObjectId <-> str pour Pydantic)
  main.py     → point d'entrée, montage des routers, CORS, gestion d'erreurs
tests/        → tests d'intégration (parcours complet)
```

## Modèle de données (collections MongoDB)

| Collection | Rôle |
|---|---|
| `users` | prénom, nom, photo, fcm_token |
| `groups` | nom, code_invitation (unique), owner_id |
| `group_members` | relation N↔N utilisateur/groupe + rôle (owner/admin/member) |
| `events` | lien, description, catégorie, auteur, groupe |
| `event_statuses` | statut **personnel** par (event, utilisateur) — jamais sur `events` |
| `comments` | commentaires d'un événement |
| `notifications` | notifications persistées (lues/non lues) + tentative FCM |
| `refresh_tokens` | refresh tokens hashés, expiration automatique (TTL index) |

Point clé : un utilisateur appartient à **plusieurs** groupes (`group_members`), jamais un seul `group_id` sur `users`.

## Sécurité

- Aucun secret en clair dans le code : tout passe par `.env` (voir `.env.example`).
- Mots de passe/refresh tokens hashés avec bcrypt.
- Chaque route liée à un groupe vérifie l'appartenance côté serveur (`group_members`), jamais confiance dans le frontend.
- Seul l'auteur (ou un owner/admin) peut modifier/supprimer un événement.

## Notifications

Si `FIREBASE_CREDENTIALS_PATH` n'est pas défini ou invalide, l'app démarre normalement et les notifications sont
simplement désactivées (loggées en warning) — jamais de crash.

## Routes principales

Voir la documentation interactive `/docs`, ou le détail dans le message de présentation de l'architecture.


La configuration locale et les secrets sont conservés sur le disque interne dans `~/.config/eventlink/backend.env` (permissions 600). Le fichier `backend/.env` du dépôt externe ne doit contenir aucun secret. Pour Akin, lance `python3 scripts/configure_akin_gemini.py` après vérification du Free Tier dans Google AI Studio. La clé est enregistrée séparément dans `~/.config/eventlink/gemini-api.key`.
