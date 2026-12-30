# Akin — recherche Web complémentaire

**État au 30 décembre 2026**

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

## Répertoire des sites ciblés

Akin cible maintenant des portails identifiables au lieu de dépendre uniquement d'une requête Web générale. Le répertoire détaillé et les règles propres à chaque source sont maintenus dans le dépôt Opportunity Agent, fichier docs/source-governance/2026-12-30-priority-opportunity-sites.md.

Les groupes de recherche actuels couvrent :
- l'AUF, l'Union africaine, la CEDEAO, la BAD, AIMS, TWAS, la BID et Mastercard Foundation ;
- les universités, laboratoires et EURAXESS ;
- la DBAU, l'Ambassade du Japon au Bénin, Erasmus Mundus, DAAD, Campus France, ICCR, UN Careers et UNV ;
- UNESCO et la recherche Web générale.

Les cinq groupes restent bornés à cinq appels Tavily au maximum. La recherche retourne uniquement des cartes de lien non vérifiées : Akin ne récupère pas le texte des pages, ne crée pas de résumé du contenu externe et conserve search_excerpt=null. Les sites dont les droits d'accès automatisé, d'analyse, de stockage ou d'affichage ne sont pas établis ne sont pas aspirés directement. Les flux DBAU et les agrégateurs tiers restent désactivés ; le répertoire n'accorde aucun droit supplémentaire.

## Planification bilingue côté Opportunity Agent

Depuis le 30 décembre 2026, lorsqu'une source Web est déjà configurée et que le plan Akin contient une catégorie prise en charge, EventLink demande d'abord un plan au nouvel endpoint interne :

    POST /api/v1/search/plan
    Authorization: Bearer <service-token>

Le corps est construit à partir des catégories et critères déjà extraits par Akin. Il contient les thèmes FR/EN, les termes géographiques séparés des conditions d'éligibilité, les contraintes strictes, les préférences souples et un plafond de cinq requêtes. L'endpoint Agent ne contacte aucun fournisseur ; il retourne un plan déterministe et traçable.

Akin applique ensuite les cinq familles de recherche déjà existantes aux requêtes planifiées :

1. recherche Web générale ;
2. liens officiels UNESCO ;
3. institutions scientifiques africaines ;
4. universités et laboratoires ;
5. portails officiels de programmes.

Le plafond de cinq appels Tavily n'a pas été augmenté. Les pistes sont toujours dédupliquées par URL et conservent dans leurs métadonnées la version du plan, l'identifiant de requête, la langue, la catégorie, la justification et les références des critères. L'interface affiche les familles institutionnelles avec des libellés lisibles, toujours marqués « non vérifiée ».

Si l'endpoint de planification n'existe pas encore (HTTP 404), Akin reprend l'ancien générateur de requêtes. Une erreur d'authentification, une réponse invalide ou une erreur de service ne déclenche pas silencieusement l'ancien parcours : Akin signale un avertissement et n'engage pas de recherches Web supplémentaires. Si aucune catégorie normalisée n'est détectée, le parcours de recherche existant reste utilisé.

Ce raccordement ne change aucune permission fournisseur : Tavily reste limité à la découverte (DISCOVER) ; les pistes ne deviennent pas des opportunités vérifiées ; les contenus EU sans REDISTRIBUTE_CONTENT ne sont pas diffusés ; Brave et X restent inactifs. L'API du planificateur ne réalise pas de recherche réseau et son appel ne consomme pas de crédit fournisseur.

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

Tests backend ciblés : le module test_agent_service.py couvre la transformation d'une piste Web, le refus de statut fort, la propagation du Bearer, l'absence d'appel fournisseur du planificateur, le repli 404 et le respect du plafond de cinq recherches. Au 30 décembre 2026, les 68 tests de ce module passent dans l'environnement isolé de tests. Les tests Flutter de l'application passent également ; l'analyse statique Flutter signale des informations préexistantes de dépréciation et de style, sans erreur de compilation.

Le raccordement est développé localement sur la branche feat/akin-agent-search-planner-2026-12-30. Il n'est ni poussé ni déployé ; l'instance de production n'a pas été redémarrée. Aucun appel Tavily live n'a été lancé dans le cadre de ce travail.
