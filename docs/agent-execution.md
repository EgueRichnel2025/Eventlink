# Akin — moteur de conversation et d’exécution (v1)

## Objectif

Donner à l’espace Agent d’EventLink une première boucle d’exécution réelle :

1. recevoir une instruction utilisateur ;
2. détecter l’intention et les critères ;
3. appeler un outil interne ;
4. filtrer les résultats à partir des informations publiées ;
5. retourner un compte rendu, les étapes exécutées et les références sources ;
6. conserver la conversation dans MongoDB.

La planification utilise les règles locales par défaut (`AKIN_LLM_PROVIDER=none`). Un fournisseur Gemini peut être activé explicitement pour interpréter les demandes en filtres structurés ; il ne déclenche jamais directement d’action et ne rédige pas les annonces. L’exécution des outils, la lecture du catalogue et les contrôles d’éligibilité restent déterministes et sourcés. L’adaptateur est isolé dans `app/services/llm_provider.py`, séparément des outils et des contrats API.

## Architecture

```text
Flutter — AkinAgentScreen
        |
        | JWT EventLink
        v
POST /agent/messages
        |
        v
agent_routes.py
        |
        +---- MongoDB: agent_conversations
        |
        v
agent_service.execute_instruction()
        |
        +---- plan_instruction()
        |
        +---- opportunity_catalog.list
        |
        +---- opportunity_catalog.filter
        |
        v
Opportunity Agent — GET /api/v1/opportunities
        |
        v
Grants.gov cache + classification + evidence
```

## Planification et confidentialité

Sans clé Gemini, Akin utilise le planificateur local. Pour activer Gemini, configure le fournisseur dans le fichier privé `~/.config/eventlink/backend.env` et stocke la clé séparément dans `~/.config/eventlink/gemini-api.key` (permissions 600). Le script `backend/scripts/configure_akin_gemini.py` effectue cette configuration avec une saisie masquée. Vérifie les conditions d’utilisation et de conservation des données du fournisseur avant d’y envoyer des messages.

Le modèle ne reçoit pas de droit d’exécuter des outils : sa sortie est validée et réduite à une liste de filtres autorisés. Les appels au catalogue et les règles d’éligibilité restent gérés par le backend.

## Routes disponibles

- `GET /agent/conversations?limit=20` : conversations de l’utilisateur courant.
- `GET /agent/conversations/{conversation_id}` : messages et exécutions d’une conversation appartenant à l’utilisateur courant.
- `POST /agent/messages` : exécute une instruction et la rattache à une conversation nouvelle ou existante.

Toutes les routes exigent un JWT d’accès EventLink. Les recherches et lectures MongoDB incluent systématiquement `user_id` afin qu’un utilisateur ne puisse pas consulter la conversation d’un autre.

### Exemple de requête

```json
{
  "message": "Trouve les bourses pour les étudiants",
  "conversation_id": null
}
```

La réponse contient :
- l’identifiant de conversation ;
- le message d’Akin ;
- l’état d’animation à afficher ;
- l’intention retenue ;
- la liste des étapes d’exécution ;
- les outils utilisés ;
- les résultats sourcés et leurs éléments d’éligibilité ;
- un résumé des filtres appliqués.

## Outils v1

### `opportunity_catalog.list`

Lit jusqu’à 50 annonces depuis le service interne Opportunity Agent.

### Authentification du service catalogue

Les appels d'Akin vers Opportunity Agent réutilisent le helper backend
`app/services/opportunity_agent_client.py`. Il transmet toujours
`Accept: application/json` et ajoute `Authorization: Bearer <secret>` lorsque
`OPPORTUNITY_AGENT_SERVICE_TOKEN` est renseigné. Le proxy `GET /opportunities`
utilise le même helper : les deux consommateurs partagent donc une seule
configuration d'identité technique.

La variable reste vide dans l'environnement local tant que l'activation
coordonnée n'a pas été décidée. Elle doit alors contenir exactement la même
valeur que `OPPORTUNITY_CATALOG_SERVICE_TOKEN` côté Opportunity Agent. Ne jamais
commiter le secret ni l'exposer dans Flutter, les journaux ou les réponses d'Akin.
Voir `backend/README.md` et le contrat d'intégration côté Agent.

### `opportunity_catalog.filter`

Applique les filtres détectés :
- catégorie de programme (bourse, fellowship, stage, formation) ;
- public individuel ou organisationnel ;
- éligibilité internationale explicitement autorisée ;
- mots-clés présents dans les champs de la source ;
- disponibilité d’informations de financement publiées.

Un statut international `NOT_STATED` ne devient jamais une autorisation. Seule la valeur du classificateur `EXPLICITLY_ALLOWED` est retenue par le filtre international. Les valeurs `EXPLICITLY_RESTRICTED`, `CONFLICTING_SIGNALS` et `NOT_STATED` ne sont pas considérées comme une preuve d’ouverture.

Les programmes dont le candidat est une université ou une organisation ne sont pas requalifiés en bourses directement accessibles à un étudiant. La cible et les éléments de preuve sont restitués à l’interface.

## Persistance

La collection MongoDB `agent_conversations` conserve :
- `user_id` propriétaire ;
- titre, dates de création et de mise à jour ;
- les 100 derniers messages ;
- les 50 dernières traces d’exécution, avec les résultats et les résumés.

Un index composé `(user_id, updated_at)` est créé au démarrage.

## Interface Flutter

- `lib/models/agent_model.dart` : contrats de conversation, exécution et résultat.
- `lib/services/agent_service.dart` : client API authentifié.
- `lib/screens/agent/akin_agent_screen.dart` : personnage 3D, conversation, étapes et espace résultats.

Les états 3D sont liés au cycle de la requête :
- réception : `Akin_Listening` ;
- requête en cours : `Akin_Thinking` ;
- réponse : `Akin_Speaking` ;
- résultats obtenus : `Akin_Success` ;
- attente : `Akin_Idle`.

## Limites connues de la v1

- La planification d’instruction utilise des règles et synonymes français/anglais ; elle ne remplace pas un LLM.
- Le seul domaine métier branché est, pour l’instant, le catalogue d’opportunités.
- Les étapes d’exécution sont renvoyées dans la réponse ; il n’y a pas encore de flux SSE/WebSocket d’événements temps réel.
- La saisie est textuelle. La voix, la transcription et la synchronisation phonème-visème ne sont pas encore branchées.
- Les actions externes (envoyer une candidature, modifier un compte, etc.) ne sont pas disponibles et devront exiger une confirmation explicite.

## Tests

- `backend/tests/test_agent_service.py` : planification, filtres, refus de déduire l’éligibilité internationale et résultats sourcés.
- `backend/tests/test_agent_routes.py` : authentification, persistance et isolation des conversations.
- `test/agent_model_test.dart` : décodage des réponses et restauration d’une conversation.


## Couche de raisonnement configurable (Akin)

Le backend EventLink possède maintenant un adaptateur de planification Gemini facultatif (`app/services/llm_provider.py`). Le modèle sert uniquement à interpréter le langage naturel et à produire un plan JSON borné. Il ne reçoit jamais l'autorisation d'exécuter directement du code ou d'appeler des outils arbitraires. Le plan est validé par une liste blanche, puis transmis aux outils déterministes existants (catalogue, filtres et preuves).

Configuration conservée sur le disque interne dans `~/.config/eventlink/backend.env` (permissions `600`) :

```dotenv
AKIN_LLM_PROVIDER=gemini
AKIN_LLM_MODEL=gemini-3.5-flash-lite
GEMINI_API_KEY_FILE=~/.config/eventlink/gemini-api.key
AKIN_LLM_TIMEOUT_SECONDS=20
```

Sans ces paramètres, `AKIN_LLM_PROVIDER=none` conserve le planificateur par règles existant. Aucun appel à un fournisseur externe n'est effectué dans ce mode. Une demande réellement ambiguë peut être renvoyée à l'utilisateur pour clarification avant tout appel d'outil. Les clés restent exclusivement côté backend et ne doivent jamais être exposées à Flutter.


### Choix du modèle et précautions de coût

Le modèle préparé par défaut est `gemini-3.5-flash-lite`, présenté dans la documentation Google comme un modèle économique destiné notamment aux tâches agentiques légères. La page tarifaire indique actuellement un tarif Free Tier de 0 USD pour les jetons d'entrée et de sortie. L'accès gratuit reste toutefois soumis à l'éligibilité du projet et à ses quotas propres : il faut vérifier l'état Free Tier dans AI Studio avant d'activer le fournisseur. Ne pas activer la facturation pour ce projet sans décision explicite.

Attention à la confidentialité : Google indique que les données traitées sur le niveau gratuit peuvent être utilisées pour améliorer ses produits. Ne pas envoyer de données personnelles, confidentielles ou sensibles dans les prompts tant que le projet reste sur ce niveau.

### Installation locale de la clé sans l'exposer

Après avoir créé une clé dans [Google AI Studio](https://aistudio.google.com/apikey) et vérifié que le projet est éligible au Free Tier sans facturation activée, exécuter depuis le dossier du dépôt :

```bash
python3 backend/scripts/configure_akin_gemini.py
```

Le script demande une confirmation, saisit la clé sans l'afficher et la stocke dans `~/.config/eventlink/gemini-api.key` avec les permissions `600`. La configuration est conservée dans `~/.config/eventlink/backend.env`, également protégée. Le backend refuse de charger une clé depuis un fichier dont les permissions sont trop ouvertes. Ne jamais coller la clé dans le chat, dans Flutter ou dans un fichier suivi par Git. Redémarrer ensuite l'API avec `bash backend/scripts/run_local_api.sh`. Le fichier `backend/.env` sur le disque externe ne contient plus de secrets.

## Moteur de raisonnement — première étape (v1)

Le module `backend/app/services/reasoning_engine.py` introduit un premier graphe de
tâches borné (`akin-reasoning-plan-v1`). Il construit un plan explicite à partir de
l'intention et des catégories déjà validées, ainsi que des capacités réellement
activées dans la configuration : catalogue, recherche Web, recherche X, catalogue
edX et inspection de pages officielles.

Chaque tâche possède un identifiant, un objectif, un outil éventuel et ses
dépendances. Le graphe est ordonné topologiquement ; un cycle ou une dépendance
inconnue est rejeté. Les outils sont issus d'une liste blanche en lecture seule.
Le plan est renvoyé dans `reasoning_plan` avec la trace d'exécution et sert désormais
à sélectionner les outils optionnels réellement invoqués. Le modèle ne peut ni
ajouter un outil, ni appeler directement un outil, ni contourner les contrôles
métier ou les règles de provenance.

Cette première livraison ne prétend pas encore faire du raisonnement autonome :
la génération du graphe est déterministe et le parcours de recherche reste limité
aux capacités actuellement implémentées. Les prochaines étapes sont la proposition
de plans multi-objectifs par le LLM avec validation stricte, puis la réévaluation
et la replanification à partir des résultats intermédiaires. Toute action externe
avec effet de bord restera exclue de l'autonomie et soumise à confirmation explicite.


## Planification multi-objectifs par le modèle — v2.1

Le planificateur Gemini version `2.1.0` peut désormais proposer une sélection de
`reasoning_task_ids` parmi une liste fermée : découverte catalogue/Web/X/edX,
qualification, vérification officielle, analyse d'éligibilité, analyse du
financement, comparaison et synthèse. Cette sélection est intégrée au graphe
`akin-reasoning-plan-v2`.

Le modèle ne fournit jamais de code, d'URL d'outil ou de paramètres d'exécution.
Le backend filtre les identifiants inconnus, impose les tâches fondamentales,
respecte les capacités réellement activées et les catégories déterminées à partir
du message utilisateur, puis reconstruit les dépendances et l'ordre topologique.
Une sélection du modèle ne peut donc pas activer une source désactivée. Les demandes
de comparaison, de confirmation d'éligibilité et de financement sont conservées
comme tâches d'analyse distinctes avant la synthèse.

En mode règles ou lorsque Gemini est indisponible, le graphe déterministe précédent
reste le repli. Les tâches analytiques sont pour l'instant des étapes de planification
et de synthèse dans le graphe ; elles ne prétendent pas constituer des outils
indépendants ni effectuer des vérifications supplémentaires au-delà des preuves
réellement présentes dans les résultats.

## Évaluation et replanification fondées sur l'exécution — v1

Le module `app/services/adaptive_replanning.py` transforme les statuts réellement
renvoyés par l'orchestrateur en observations structurées : succès, résultat partiel,
échec, tâche ignorée ou preuves insuffisantes. Chaque observation conserve
l'identifiant de tâche et le détail issu de la trace. Les tâches analytiques qui
n'ont pas encore de routine d'exécution indépendante sont explicitement marquées
comme ignorées, et non comme réussies.

`execution_evaluation` est ajouté à la réponse d'exécution. Il expose les observations,
les décisions proposées et un résumé. Une tâche partielle ou insuffisamment étayée
requiert une revue ; un échec peut devenir un candidat de reprise seulement si la
politique l'autorise et si le budget (au maximum une reprise) n'est pas épuisé.
Cette décision reste consultative : le module d'évaluation ne lance jamais lui-même
de reprise et n'invoque aucun outil. À part, l'orchestrateur autorise une seule reprise
du GET idempotent du catalogue lorsqu'une erreur de transport (connexion ou délai)
est détectée ; il ne réessaie pas après un refus d'accès, une erreur de configuration
ou une réponse HTTP métier. Le nombre réel de reprises est exposé dans l'observation
et dans `automatic_retries_executed`. Aucune action externe n'est autorisée. Les tâches
ignorées ne sont jamais assimilées à des échecs ou à des résultats négatifs.

Cette livraison ajoute donc une boucle d'évaluation explicite, mais pas encore une
reprise dynamique effective du parcours réseau. L'orchestrateur devra, dans une
étape ultérieure, consommer les décisions candidates en appliquant à nouveau les
capacités activées, les dépendances, le budget, la provenance et les limites de
sécurité avant toute nouvelle exécution.

### Repli entre fournisseurs après indisponibilité du catalogue

Si la lecture du catalogue échoue avant de fournir des données, Akin ne coupe plus
l'exécution entière. Il conserve l'échec explicite du catalogue dans la trace et
continue uniquement avec les fournisseurs secondaires déjà activés et autorisés
(Web, X ou edX selon le plan et la configuration). La réponse reste `partial`,
expose `catalog_warning` et indique que le catalogue n'a pas répondu. Les pistes
secondaires gardent leur statut de liens non vérifiés et leurs règles de provenance.
Une indisponibilité du catalogue est observée comme un échec, tandis qu'un parcours
paginé incomplet reste un résultat partiel. Une seule reprise du GET catalogue est
autorisée pour les erreurs réseau transitoires ; si elle échoue, le repli secondaire
continue. Aucun fournisseur désactivé n'est activé pour compenser une panne.

Lorsque le catalogue échoue mais qu'une source secondaire autorisée renvoie réellement
des éléments, l'évaluation marque la tâche principale `continue_with_fallback`.
Cette décision exige un nombre d'éléments observés strictement positif ; une simple
tentative de recherche ou une source qui n'a rien renvoyé ne suffit pas. Elle ne
requalifie jamais les liens Web en opportunités vérifiées et n'exécute pas de nouvel
appel : elle décrit le repli qui a effectivement eu lieu pendant le parcours courant.

### Adaptation bornée des requêtes Web

- Après une réponse de recherche réussie mais vide, Akin peut reformuler les requêtes restantes en retirant des préférences souples (par exemple la préférence étudiant ou financement). Les contraintes strictes encodées par le plan (nationalité/éligibilité, candidature individuelle, etc.) sont réinjectées et ne sont jamais supprimées par cette adaptation.
- Cette adaptation réutilise le budget initial de cinq requêtes Web : elle n'ajoute aucun appel. Les requêtes sont dédupliquées par empreinte, et une erreur fournisseur/quota/authentification ne déclenche pas de reformulation. La provenance des résultats conserve l'indication `query_adaptation` lorsqu'une variante élargie a été utilisée.
- Chaque piste Web reçoit aussi un signal interne de pertinence thématique (`RELEVANT`, `WEAK`, `IRRELEVANT` ou `UNASSESSED`) calculé à partir des thèmes du plan, sans utiliser le score du moteur comme preuve. Si un lot ne contient aucune correspondance forte, Akin peut adapter les requêtes restantes même si le fournisseur a renvoyé des pistes faibles. Les pistes restent non vérifiées et passent toujours par le classement/filtrage conservateur existant.

### Replanification des familles de sources selon les lacunes — v1

Lorsque la première recherche ne produit aucun résultat ou seulement des pistes
sans pertinence thématique forte, Akin réordonne les familles de sources restantes
selon l'intention et les catégories du plan : portails régionaux pour les besoins
liés au Bénin et certaines catégories, organisations internationales pour les
bourses/financements/stages, et réseaux universitaires pour les bourses, formations
et la recherche. Les familles déjà tentées sont écartées de la sélection suivante.

Cette replanification ne crée aucune capacité et n'active aucun fournisseur : elle
réordonne uniquement les requêtes déjà construites à partir des familles configurées.
Le plafond reste de cinq appels Web, les requêtes restent dédupliquées, et les
contraintes strictes sont conservées lors de l'élargissement des termes souples.
Chaque piste conserve son numéro d'itération et la raison de sélection afin de rendre
le parcours auditable. Les signaux de pertinence orientent l'ordre des recherches,
mais ne constituent jamais une preuve d'éligibilité ni une vérification officielle.

### Allocation adaptative du budget de vérification officielle — v1

Le budget d'inspection des pages officielles reste plafonné à trois pages par
exécution. Au lieu de prendre mécaniquement les trois premières pistes classées,
Akin sélectionne désormais les pistes Web Tavily selon leur pertinence thématique
et les informations officielles encore manquantes. Une demande liée au Bénin
augmente la priorité des pistes dont l'éligibilité géographique n'a pas encore été
établie ; une demande de financement peut favoriser la recherche d'une date limite
absente. Les correspondances fortes passent avant les pistes faibles, tandis que
les pistes sans pertinence thématique sont dépriorisées.

La sélection ignore les pages déjà inspectées, les autres fournisseurs et les URL
dupliquées. Le score de classement initial ne sert que de signal secondaire borné,
afin qu'il ne masque pas les lacunes de preuve. La priorité et ses motifs sont
conservés dans les métadonnées internes pour audit. Cette politique ne modifie pas
les règles de permission, la liste blanche des champs publiables, le traitement des
valeurs contradictoires ni le statut non vérifié des pistes qui n'ont pas été
inspectées avec succès.

### Arbitrage des preuves officielles et du catalogue

L'inspection officielle conserve séparément le statut fourni par l'inspecteur et
un `evidence_status` normalisé : `CONFIRMED`, `MISSING`, `CONTRADICTORY`,
`STALE` ou `UNVERIFIED`. Une valeur officielle n'écrase pas une valeur catalogue
existante lorsqu'elles diffèrent : les deux valeurs et l'URL officielle sont
exposées dans `official_page_source_conflicts`, et le champ reste contradictoire.
Les dates limites officielles déjà passées sont conservées comme preuves
`STALE`, mais ne sont pas promues en date limite active. Un champ absent reste
`MISSING` ; il ne devient jamais une preuve négative ou positive. Les faits
restent limités à la liste des champs autorisés et à la permission de restitution
retournée par le service d'inspection.


### Arbitrage de l'éligibilité et du financement

Les réponses distinguent désormais la valeur métier de son état de preuve :
`international_eligibility_evidence_status`, `benin_eligibility_evidence_status`,
`individual_application_evidence_status`, `student_target_evidence_status` et
`funding_evidence_status` exposent `CONFIRMED`, `MISSING`, `CONTRADICTORY` ou
`UNVERIFIED` selon le champ disponible. Ces indicateurs ne remplacent pas les
valeurs détaillées d'éligibilité ou de couverture financière.

Une liste officielle des pays admissibles qui contient le Bénin confirme le
périmètre béninois, à condition que la preuve ne soit pas contradictoire. Une
liste qui ne mentionne pas le Bénin ne suffit pas à conclure à une exclusion.
Une telle liste ne prouve pas non plus, à elle seule, l'éligibilité de toutes
les nationalités, la possibilité de candidater individuellement ou le ciblage
direct des étudiants : ces dimensions restent séparées.

Le financement est actuellement qualifié à partir de la classification du
catalogue. Un montant publié confirme seulement qu'un montant est annoncé ; il
ne signifie pas que le programme est entièrement financé. La mention
`NO_COST_SHARING_REPORTED` reste `UNVERIFIED`, puisqu'une absence de cofinancement
signalé ne décrit pas les dépenses réellement couvertes. Une demande de
financement intégral exige toujours `FULLY_FUNDED_EXPLICIT` et une preuve
`CONFIRMED`. L'inspection officielle Akin actuelle ne restitue pas le champ
`funding.description` ; aucune valeur de financement n'est donc déduite de la
simple consultation d'une page. L'absence de ce champ sur une page ne supprime
pas non plus une preuve explicite déjà fournie par la classification du
catalogue. Cette capacité nécessitera une évolution
coordonnée et autorisée du contrat d'inspection amont avant toute promotion de
faits financiers officiels.


### Faits financiers compacts issus des pages officielles

L'inspection officielle autorisée peut maintenant renvoyer `funding.description`
uniquement sous forme de signaux financiers compacts (montant et devise explicites,
périodicité, financement total/partiel explicitement nommé ou avantages financiers
reconnus tels que frais de scolarité, allocation, voyage, hébergement ou assurance).
Le contrat amont retire les phrases et citations de la source ; les valeurs non
reconnues ne sont pas restituées. Sans permission `REDISTRIBUTE_CONTENT`, aucun
fait financier n'est transmis.

Akin conserve ces observations dans `official_page_facts` et indique leur niveau
de preuve dans `funding_evidence_status`. Elles ne remplacent jamais
`funding_coverage` : un montant, une allocation ou la mention de frais de scolarité
ne suffit pas à affirmer que tous les coûts sont couverts. Une demande de
financement intégral continue d'exiger la classification explicite
`FULLY_FUNDED_EXPLICIT`. Lorsqu'une page ne fournit aucun fait compact, Akin garde
le financement comme non vérifié et affiche un avertissement explicite.


### Contrat HTTP strict de l'inspection officielle

Le client EventLink vérifie désormais l'enveloppe de réponse de l'Agent avant de
retenir un fait : l'identifiant de source fournisseur doit être un UUID,
`page_url` doit désigner exactement la même page HTTPS que celle demandée (hôte,
port, chemin et requête, sans tenir compte du fragment), et `fetched_at` doit être
un horodatage avec fuseau. Les statuts de champ acceptés sont uniquement
`EXPLICIT`, `MISSING` et `CONFLICTING`, sans doublon de champ. Une valeur n'est
retenue que si elle est explicitement déclarée, si son URL source correspond à
la page inspectée et si son horodatage et son localisateur sont valides. Les faits
attachés à un champ `MISSING` ou `CONFLICTING` ne sont jamais promus. Une réponse
malformée devient `INVALID_RESPONSE` et laisse la piste non vérifiée.

Les tests de contrat utilisent un `httpx.AsyncClient` réel avec
`MockTransport` : le corps JSON, le Bearer, l'URL et la réponse JSON passent par
la sérialisation et le transport HTTPX. Des cas séparés couvrent les pages
substituées, la redistribution refusée, les faits attribués à un autre hôte, les
horodatages/localisateurs absents, les champs dupliqués et les statuts inconnus.

### Seconde barrière pour les faits de financement

Même après validation du contrat amont, EventLink applique une seconde allowlist
au champ `funding.description`. Seuls les montants structurés (devise, montant,
périodicité optionnelle) et les sept indicateurs financiers normalisés acceptés
par le contrat sont conservés. Une phrase, même courte, qui aurait été renvoyée
par erreur dans ce champ est écartée ; le statut de preuve devient alors
`UNVERIFIED` si aucune autre valeur exploitable n'est présente. Cette vérification
locale protège l'historique et l'interface contre une régression du service amont.

### Présentation des mentions non vérifiées dans la fiche Akin

La fiche distingue maintenant un champ `MISSING` (aucune information explicite
n'a été trouvée) d'un champ `UNVERIFIED` (une mention a été relevée, mais elle
n'a pas produit de fait compact et publiable). Lorsqu'une page officielle a été
consultée sans fait exploitable, Akin n'affirme plus qu'aucun champ n'était
indiqué si des mentions non vérifiées existent. Les champs véritablement absents
restent affichés séparément dans la section des informations non précisées.


### Reprise et limites de l'inspection officielle

Les erreurs du service d'inspection sont normalisées sans jamais promouvoir la
piste Web en source vérifiée. Une erreur d'authentification du service, un refus
d'adresse, une limite de débit (`429`) et une indisponibilité temporaire
(`408`, `425`, `5xx`, délai dépassé ou erreur réseau) produisent des états
distincts et des avertissements adaptés. Une réponse JSON invalide est marquée
`INVALID_RESPONSE`. Les états restent `WEB_LINK_ONLY` et aucun fait officiel
n'est ajouté dans ces situations.

L'inspection reste bornée à trois pages distinctes par exécution Akin. Les URL
dupliquées ne consomment pas de tentative supplémentaire. Les tests HTTPX
contrôlent les statuts `401`, `408`, `422`, `429`, `500`, `502`, `503`, `504`,
les délais de lecture et le plafond des trois requêtes distinctes.

Les réponses HTTP de redirection (`3xx`) ne sont jamais suivies par le client
Akin. Elles donnent l'état `PAGE_REDIRECTED` : l'adresse de destination doit être
vérifiée et enregistrée séparément avant une nouvelle inspection. Une réponse
`200` dont le corps n'est pas un JSON valide reste `INVALID_RESPONSE` et ne peut
pas être présentée comme une page officielle vérifiée.

Les autres réponses client `4xx` sont affichées comme demande d'inspection
rejetée (`INSPECTION_REJECTED`) avec un avertissement dédié. Cette distinction
évite d'affirmer à tort que la page a été inspectée ou que les faits ont été
extraits lorsque le service a seulement refusé la requête.

### Vérification du commutateur d'activation

Le parcours complet est testé dans les deux configurations du paramètre
`OPPORTUNITY_AGENT_OFFICIAL_PAGE_INSPECTION_ENABLED`. Lorsqu'il est absent ou
faux, aucune requête d'inspection n'est exécutée et les pistes restent
`WEB_LINK_ONLY`. Lorsqu'il est vrai et que la demande exige une preuve officielle,
la tâche `official_page.inspect` est ajoutée au plan puis exécutée sur les
candidats Web retenus. Ces tests utilisent un client HTTP sans réseau et des
services simulés ; ils ne dépendent d'aucun fournisseur ni jeton de production.

### Conservation des preuves officielles dans l'historique Akin

Les résultats provenant de la recherche Web restent transitoires : leur titre,
leur URL de découverte, leur extrait et leurs signaux de classement ne sont pas
copiés dans l'historique durable. Une exception étroite permet désormais de
conserver un instantané autonome des seuls faits extraits d'une page officielle,
à condition que l'inspection ait abouti et que le contrat amont confirme à la
fois `storage_allowed=true` (permission `STORE_CONTENT`) et
`reporting_allowed=true` (permission `REDISTRIBUTE_CONTENT`). Une page consultée
sans autorisation de redistribution, ou sans autorisation de conservation, ne
produit aucun instantané stocké.

L'instantané conserve uniquement l'identifiant de la source officielle, l'URL
et la date de consultation, les statuts de champs autorisés sans leurs raisons
textuelles, et les faits structurés attribués à la même page avec leur date,
localisateur et état de preuve. Les descriptions brutes, extraits, titres Web,
conflits comprenant les valeurs d'autres sources et métadonnées de classement
sont exclus. Le nombre de pages conservées est limité au plafond d'inspection
Akin (trois par exécution) et les URL identiques sont dédupliquées.

Au rechargement d'une conversation, Flutter décode `official_page_evidence`
comme une section distincte des résultats d'opportunités. Akin restitue les
faits avec leur attribution et distingue les éléments confirmés,
contradictoires, périmés, absents ou non exploitables. Cela préserve la mémoire
des preuves officielles sans transformer une piste Web temporaire en fiche
catalogue persistante.

### Réutilisation des preuves officielles dans les questions de suivi

Lorsqu'un message de suivi fait clairement référence à un élément précédent (par
exemple « Et pour le logement ? » ou « Et la bourse ? »), l'API peut rechercher
les instantanés `official_page_evidence` déjà conservés dans les exécutions de la
même conversation. La lecture est effectuée uniquement après la recherche de la
conversation avec le couple `_id` / `user_id` de l'utilisateur authentifié ; aucun
historique d'un autre utilisateur n'est accessible à ce mécanisme.

Cette mémoire ne lit jamais les titres, extraits ou pistes de recherche Web
transitoires. Elle revalide la structure de chaque instantané, l'UUID fournisseur,
l'URL HTTPS, l'horodatage, les champs autorisés et l'attribution de chaque fait à
la page conservée. Trois instantanés officiels au maximum sont réutilisés. La
réponse cite l'URL et la date du contrôle, signale les contrôles de plus de trente
jours et ne présente pas une ancienne observation comme une information actuelle.
Un champ marqué `MISSING` est présenté comme non précisé par la page contrôlée ;
si aucune preuve n'a été conservée pour le sujet demandé, Akin le dit sans
inventer de réponse.

Le raccourci est volontairement limité aux formulations de suivi. Une nouvelle
demande de recherche continue vers le moteur normal et n'est pas satisfaite avec
la mémoire précédente. La réponse dédiée utilise l'intention
`REFERENCE_PRIOR_OFFICIAL_EVIDENCE`, le mode
`conversation_evidence_memory` et les indicateurs `conversation_memory_used=true`
et `new_search_performed=false`. Flutter affiche un repère visible indiquant que
la réponse provient de la mémoire de la conversation et qu'aucune nouvelle
recherche n'a été lancée. Cette mémoire est un mécanisme de restitution, pas une
validation de fraîcheur ni une autorisation de republication supplémentaire.

### Mémoire des fiches classifiées du catalogue

En complément des instantanés de pages officielles, Akin conserve maintenant un
instantané compact des opportunités provenant du catalogue central. La projection
n'accepte que les résultats portant exactement
`source_verification_status=CATALOG_SOURCE_CLASSIFICATION`, avec un identifiant
non-Web, un titre, une URL de publication HTTPS et un horodatage de l'exécution.
Les pistes `WEB_LINK_ONLY`, les résultats sans classification reconnue et les
anciens résultats bruts ne sont pas promus rétroactivement en mémoire validée.

La projection est enregistrée séparément sous
`executions[].catalog_opportunity_memory`, sans modifier la fiche catalogue déjà
conservée sous `executions[].results`. Elle garde au plus cinq fiches distinctes
par exécution, ainsi que les éléments structurés utiles : titre et source,
organisme, lieu et zone géographique, liens de candidature, dates, état des
candidatures au moment de l'examen, champs d'admissibilité classifiés, public
cible, domaines, niveaux d'études, modalités de financement, avantages reconnus,
rémunération et langues de formation. Les valeurs d'énumérations sont vérifiées
contre des listes fermées ; les avantages sont normalisés à partir d'alias exacts
et non d'une simple présence de mot-clé.

Les extraits de preuve, justifications en prose, avertissements, descriptions
libres d'éligibilité, conflits, signaux de classement et descriptions de pages
ne sont pas copiés dans cette mémoire. La date `observed_at` correspond à la fin
de l'exécution catalogue. L'historique réutilise au maximum cinq fiches uniques,
les plus récentes d'abord. Les instantanés de plus de trente jours sont signalés
comme anciens ; le statut affiché reste explicitement historique et ne constitue
pas une nouvelle validation de l'ouverture des candidatures.

Les questions de suivi reconnues peuvent retrouver une échéance, une ouverture,
les avantages de logement/transport/repas, la classification du financement,
l'admissibilité au Bénin ou à l'international, le public étudiant, la candidature
individuelle, le lieu, les domaines, le salaire, les dates de programme, les
niveaux d'études ou les langues. Akin ne déduit pas une durée exacte à partir de
dates de début et de fin. Un champ absent est présenté comme absent de l'instantané,
non comme une preuve d'inéligibilité ou d'absence de prise en charge.

La mémoire catalogue est isolée par `user_id` comme le reste de l'historique.
Elle utilise uniquement le sous-document `catalog_opportunity_memory` et ne lit
pas les `results` bruts des anciennes conversations. Le flux de suivi essaie
d'abord les preuves officielles lorsqu'elles contiennent une observation sur le
sujet demandé, puis la mémoire catalogue si aucune observation officielle
pertinente n'est conservée. Une nouvelle demande de découverte garde la priorité
sur toute mémoire et déclenche le parcours normal. Les réponses de mémoire portent
l'intention `REFERENCE_PRIOR_CATALOG_OPPORTUNITY`, le mode
`conversation_catalog_memory`, `conversation_memory_used=true`,
`catalog_opportunities_reused` et `new_search_performed=false`.

### Comparaison de plusieurs fiches mémorisées

Akin peut répondre aux demandes explicites de comparaison des fiches catalogue
déjà conservées dans le fil, par exemple « Compare ces deux opportunités » ou
« Fais une comparaison des opportunités que tu m'as trouvées ». La comparaison
utilise au plus cinq identifiants catalogue uniques, en retenant les instantanés
les plus récents. Une seule fiche ne suffit pas : Akin indique qu'une deuxième
fiche est nécessaire au lieu de produire une comparaison artificielle.

La restitution compare séparément les échéances et le statut observé, l'admissibilité
au Bénin, l'éligibilité internationale, la classification du financement et son
niveau de preuve, les montants publiés, les avantages normalisés, le public
étudiant, le lieu et la zone géographique, les domaines, les niveaux d'études et
les liens de candidature. Chaque ligne cite le titre concerné ; chaque fiche
présente sa date d'examen et son URL source. Les observations anciennes et les
publications déjà signalées comme anciennes sont marquées.

Les champs absents sont explicitement marqués comme non enregistrés. L'absence
d'un avantage ne devient pas une preuve que l'organisateur ne le fournit pas ;
une admissibilité non précisée ne devient pas une exclusion. Les contradictions
et les états de preuve restent distincts. Les montants d'aide ne sont pas
assimilés à un financement intégral. La comparaison ne calcule pas de score
composite et ne désigne pas de gagnant automatique : elle expose les différences
sans inventer de pondération des critères ni supposer les priorités du candidat.

Cette réponse porte l'intention `COMPARE_PRIOR_CATALOG_OPPORTUNITIES`, le mode
`conversation_catalog_comparison`, le nombre de fiches comparées, le nombre de
critères et `new_search_performed=false`. La demande est résolue uniquement à
partir de la mémoire de la conversation autorisée à l'utilisateur authentifié.
Une instruction explicite de rechercher de nouvelles opportunités conserve la
priorité sur la comparaison mémorisée. L'interface affiche un badge distinct
« Comparaison depuis la mémoire · sans nouvelle recherche ».

### Rapprochement des classifications catalogue et des preuves officielles

Lorsqu'une demande explicite mentionne à la fois une comparaison et des preuves
ou sources officielles, Akin peut présenter les instantanés catalogue et les
contrôles officiels déjà conservés dans la même conversation. Le rapprochement
automatique n'est permis que si l'URL HTTPS de la page contrôlée est identique à
l'URL de publication d'une seule fiche catalogue (hôte normalisé, port HTTPS par
défaut et fragment ignorés ; chemin et paramètres conservés). Si plusieurs fiches
partagent cette URL, si les URL diffèrent ou si la fiche n'est pas présente dans
la mémoire accessible, aucun lien n'est créé.

Le sous-document `catalogue_reference` de `official_page_evidence` conserve
uniquement l'identifiant, le titre, l'URL et la date de la fiche correspondante.
La projection et la lecture révalident ces quatre valeurs ainsi que l'égalité
d'URL ; une référence invalide est ignorée. Les pages sans correspondance sont
présentées dans une section indépendante et ne sont jamais attribuées à une
opportunité par simple proximité temporelle ou présence dans la même exécution.

La réponse expose séparément les classifications catalogue et les faits/statuts
observés sur la page officielle, avec leurs dates et niveaux de preuve respectifs.
Un contrôle officiel n'augmente ni ne remplace le niveau de preuve catalogue. Les
champs de sens différent ne sont pas déclarés contradictoires automatiquement,
les observations anciennes sont signalées et aucun score ou gagnant automatique
n'est produit. Une nouvelle demande de recherche conserve la priorité.

Cette réponse utilise l'intention `COMPARE_CATALOG_AND_OFFICIAL_EVIDENCE`, le mode
`conversation_catalog_official_evidence_comparison` et les indicateurs
`official_evidence_catalogue_links`, `independent_official_evidence_sources` et
`new_search_performed=false`. Elle reste soumise à l'isolation de l'historique par
`user_id` et l'interface affiche le badge de comparaison depuis la mémoire.

### Historique des contrôles de pages officielles

Akin peut restituer les différences entre plusieurs contrôles officiels déjà
conservés dans la même conversation, à la demande de l'utilisateur (par exemple
« Qu'est-ce qui a changé depuis le dernier contrôle ? » ou « Montre l'historique
des changements »). La comparaison exige au moins deux instantanés du même
fournisseur et de la même page HTTPS exacte ; les contrôles sont ordonnés par
leur date réelle, et seuls les deux plus récents sont comparés pour chaque page.

Les valeurs explicitement observées sont comparées champ par champ. Une valeur
qui diffère est présentée avec les deux observations et leurs dates. Si un champ
précédemment observé n'apparaît plus dans le dernier instantané, Akin précise
qu'il n'a pas été retrouvé et que cela ne prouve pas sa suppression sur la page.
Un statut `MISSING` ou `CONFLICTING` reste un statut d'observation, pas une
conclusion sur une modification du site. Les pages ou fournisseurs différents
ne sont jamais rapprochés.

Cette fonctionnalité réutilise uniquement la mémoire autorisée de la conversation,
ne déclenche aucune recherche ni inspection en direct et porte l'intention
`REVIEW_OFFICIAL_EVIDENCE_HISTORY`, le mode
`conversation_official_evidence_change_history` et
`new_search_performed=false`. Une demande explicite de nouvelles opportunités
conserve la priorité sur l'historique mémorisé.

### Chronologie visuelle des changements officiels

Les réponses `REVIEW_OFFICIAL_EVIDENCE_HISTORY` exposent également une structure
`official_evidence_history_timeline` dans leur résumé : URL de la page, dates des
deux contrôles et changements par champ (`changed`, `not_observed`, `added` ou
`status`). L'interface Flutter Akin rend ces données sous forme de chronologie
visuelle, avec les valeurs précédentes et récentes et une distinction visuelle
entre une valeur modifiée et un champ non retrouvé. Le panneau rappelle que la
comparaison concerne les instantanés conservés et non une vérification en direct.

### Suivi explicite des opportunités enregistrées

L'API EventLink expose `POST /opportunities/watchlist`, `GET /opportunities/watchlist`
et `DELETE /opportunities/watchlist/{watch_id}` pour qu'un utilisateur connecté
puisse enregistrer, consulter et retirer ses demandes de suivi. La persistance
est isolée par `user_id` et l'identité source (`source_item_id`) est unique par
utilisateur. Seuls les identifiants stables du catalogue sont acceptés : le titre,
les dates et les autres faits sont à relire depuis leur source et ne sont pas
copiés depuis le client.

Cette fonctionnalité constitue une liste de suivi persistante et un consentement
explicite à un futur suivi ; elle ne déclenche pas encore de vérification
périodique. Les fiches du catalogue Flutter proposent le bouton `Suivre` et
rechargent la liste personnelle à l'ouverture de l'écran. L'utilisateur peut
retirer un élément depuis le même bouton. L'interface affiche explicitement que
les contrôles automatiques ne sont pas encore disponibles. Les réponses indiquent
`state: saved_waiting_for_monitoring` et `monitoring_available: false`. Aucun
changement ni notification ne doit être annoncé avant qu'un ordonnanceur fiable,
la collecte de nouveaux instantanés et la comparaison des preuves soient
effectivement raccordés.

Lorsqu'un utilisateur ajoute une opportunité au suivi, EventLink résout désormais
son `source_item_id` auprès de l'endpoint privé `/api/v1/opportunities/by-id/{id}`
de l'Opportunity Agent. Le backend vérifie que les identifiants source/item
correspondent exactement, que l'élément est toujours publié dans le catalogue
approuvé et qu'il possède une URL HTTPS exploitable. Le titre et l'URL canonique
sont enregistrés côté serveur dans le document de suivi ; le client ne peut pas
fournir ni remplacer ces informations. Cette résolution ne déclenche toujours
pas de collecte périodique : `monitoring_available` reste à `false`.


### Worker de surveillance des opportunités

Un processus dédié peut exécuter `python -m app.workers.opportunity_watch_runner`
à partir de `backend/`. Ajouter `--once` pour exécuter un seul cycle puis
fermer proprement le processus (cron/systemd).
Il doit être déployé comme worker de fond distinct de
l'API, avec une seule instance. Son activation exige explicitement
`OPPORTUNITY_WATCH_MONITOR_ENABLED=true`,
`OPPORTUNITY_AGENT_OFFICIAL_PAGE_INSPECTION_ENABLED=true` et le jeton
`OPPORTUNITY_AGENT_SERVICE_TOKEN`. L'intervalle est configurable via
`OPPORTUNITY_WATCH_MONITOR_INTERVAL_SECONDS` (6 heures par défaut, minimum
5 minutes).

Le worker utilise uniquement l'endpoint d'inspection officielle gouverné de
l'Opportunity Agent. Il conserve un premier instantané comme référence, puis
compare les valeurs factuelles positives entre instantanés de la même page et du
même fournisseur. Une absence de fait dans un nouvel instantané n'est jamais
interprétée comme une suppression. Les notifications in-app sont dédupliquées
par empreinte de transition ; FCM reste optionnel. Le worker n'est pas activé par
défaut et doit être déployé/configuré avant d'annoncer la surveillance comme
active aux utilisateurs.
