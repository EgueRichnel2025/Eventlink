# Akin — recherche Web complémentaire

**État au 27 décembre 2026**

## Fonctionnement

Akin complète la lecture paginée du catalogue officiel par un appel live à l'endpoint privé de l'Opportunity Agent :

```text
Utilisateur EventLink
  → Akin /agent/messages
  → catalogue officiel Grants.gov (pagination existante)
  → recherche Web gouvernée (si une source est configurée)
  → fusion, déduplication et qualification
  → résultats Akin
```

Le backend EventLink appelle `POST /api/v1/search/web` avec le même client interne et le même Bearer service que le catalogue. L'endpoint vérifie l'autorisation de source `SEARCH_PROVIDER / DISCOVER / application/json / opportunity_discovery` avant de contacter le fournisseur.

Les résultats Web sont des pistes, pas des annonces officielles vérifiées. Akin leur applique toujours `match_level = POTENTIAL`, une éligibilité internationale `NOT_STATED`, un financement `NOT_SPECIFIED` et un avertissement demandant la vérification auprès de l'organisateur. Un score de pertinence du moteur peut aider au tri, mais ne peut jamais confirmer l'éligibilité ou produire une correspondance forte.

Les extraits fournis par le moteur sont utilisés uniquement pendant le classement en mémoire. La réponse destinée au client contient le titre, l'URL, la date publiée lorsqu'elle existe, l'attribution et les avertissements ; le texte brut des extraits n'est pas ajouté à l'historique Akin.

## Activation Tavily

Deux configurations doivent être renseignées après l'enregistrement et l'approbation de la source Tavily dans le registre de gouvernance.

### 1. Opportunity Agent

Ajouter au fichier d'environnement privé utilisé par le conteneur API :

```dotenv
SOURCE_SEARCH_TAVILY='{"source_id":"<TAVILY_SOURCE_UUID>","allow_keyless":true,"max_results":10}'
```

Le mode keyless ne requiert ni clé API ni carte bancaire, mais il est fortement limité. Une clé gratuite Tavily peut être ajoutée plus tard sous le champ `api_key`, en tant que secret d'environnement ; ne jamais la committer.

### 2. EventLink

Ajouter dans l'environnement privé du backend EventLink :

```dotenv
OPPORTUNITY_AGENT_WEB_SEARCH_SOURCE_ID=<TAVILY_SOURCE_UUID>
```

Ce paramètre reste vide par défaut ; dans ce cas, Akin continue d'utiliser normalement le catalogue officiel sans lancer de recherche Web.

### 3. Redémarrage

Recréer uniquement l'API Opportunity Agent après l'ajout de `SOURCE_SEARCH_TAVILY`, puis redémarrer le backend EventLink après l'ajout de `OPPORTUNITY_AGENT_WEB_SEARCH_SOURCE_ID`. Aucun redémarrage n'est nécessaire tant que la source n'a pas été enregistrée et approuvée.

L'authentification service-à-service utilise le contrat déjà documenté dans `docs/integration/eventlink-current-contract.md` : `OPPORTUNITY_CATALOG_SERVICE_TOKEN` côté Agent et `OPPORTUNITY_AGENT_SERVICE_TOKEN` côté EventLink. Le mode sans jeton n'est que le mode de compatibilité local ; les déploiements partagés doivent activer le même secret aléatoire des deux côtés.

## Limites et vérification

- Les résultats Tavily ne sont pas persistés dans le catalogue PostgreSQL de l'Opportunity Agent.
- Les réponses Akin incluent les résultats transformés dans l'historique conversationnel ; les extraits bruts ne sont pas conservés.
- Les résultats ne prouvent ni l'éligibilité, ni la date limite, ni le montant du financement.
- Akin ne doit pas considérer un résultat Web comme vérifié avant inspection de la page officielle par un flux autorisé.
- Toute autre source (Brave, moteurs additionnels, RSS ou API institutionnelles) exige son propre connecteur, sa propre configuration et une décision de gouvernance adaptée. L'approbation Brave actuelle est limitée à la découverte temporaire et n'active pas encore son connecteur.

Tests backend ciblés : `backend/tests/test_agent_service.py` couvre la transformation d'une piste Web, le refus de statut fort, la propagation du Bearer et le comportement désactivé lorsque l'identifiant de source est vide.
