# Déploiement Render de la surveillance des opportunités

## État vérifié au 1er janvier 2027

La surveillance automatique est implémentée dans EventLink, mais elle n'est pas
activée en production. Le worker doit rester désactivé tant que toutes les
conditions ci-dessous ne sont pas remplies.

Constats relevés dans les environnements disponibles :

- Le service Render `eventlink-api` utilise le dépôt `EgueRichnel2025/Eventlink`,
  le répertoire `backend`, la branche `main`, Python, et la région Ohio.
- Son environnement ne contient actuellement ni `OPPORTUNITY_AGENT_BASE_URL`,
  ni `OPPORTUNITY_AGENT_SERVICE_TOKEN`, ni
  `OPPORTUNITY_AGENT_OFFICIAL_PAGE_INSPECTION_ENABLED`.
- Aucun service Opportunity Agent n'est présent dans l'espace Render inspecté.
- L'API Opportunity Agent locale répond correctement sur les contrôles
  `/health/live` et `/health/ready`, mais son adresse `127.0.0.1:8100` n'est
  accessible que depuis la machine locale et ne peut pas être utilisée par
  Render.
- Le worker EventLink est uniquement présent sur la branche de fonctionnalité.
  Le service Render existant déploie `main`.
- Le service Render `eventlink-api` est actuellement sur le plan `free`.

## Variante gratuite : exécuter le worker sur le PC

Pour éviter un Background Worker payant, le processus de surveillance peut être
lancé sur le PC de développement avec le mode ponctuel :

```bash
cd /home/richnel/Recuperation/EventLink/backend
python -m app.workers.opportunity_watch_runner --once
```

Un cron ou un timer systemd peut lancer cette commande toutes les six heures.
Le PC doit rester allumé et connecté au réseau pendant chaque cycle. Le mode
`--once` ferme proprement MongoDB après un seul cycle ; le mode permanent
existant reste disponible sans cet argument.

Configuration locale requise (dans un fichier `.env` ignoré par Git ou dans
l'environnement du processus) :

- `MONGODB_URI` et `MONGODB_DB_NAME` doivent viser **la même base MongoDB que
  l'API EventLink de production** si l'objectif est de surveiller les suivis des
  utilisateurs de l'application publiée. Le MongoDB local par défaut ne contient
  pas les suivis de production.
- `OPPORTUNITY_AGENT_BASE_URL=http://127.0.0.1:8100` si l'API Agent locale tourne
  sur ce port sur le même PC.
- `OPPORTUNITY_AGENT_SERVICE_TOKEN` doit correspondre au secret configuré côté
  Agent. Ne jamais afficher, envoyer dans le chat ou committer ce secret.
- Les deux flags `OPPORTUNITY_AGENT_OFFICIAL_PAGE_INSPECTION_ENABLED` et
  `OPPORTUNITY_WATCH_MONITOR_ENABLED` restent désactivés jusqu'à la validation
  de l'API Agent, de l'allowlist et de la base réellement ciblée.

### Vérification ponctuelle d'un tunnel Cloudflare gratuit

Un Quick Tunnel `cloudflared tunnel --url http://127.0.0.1:<port>` permet de
valider temporairement l'accessibilité HTTPS depuis l'extérieur, sans domaine ni
ressource Cloudflare précréée. Son URL est aléatoire et change à chaque lancement.
Cloudflare ne garantit pas sa disponibilité : il est réservé aux essais, pas à
une intégration de production.

Avant tout essai, démarrer une instance de l'image Agent qui contient les routes
attendues, écouter uniquement sur `127.0.0.1`, puis vérifier depuis l'URL HTTPS
que `/health/ready` répond `200` et que les routes catalogue/inspection répondent
`401` sans jeton. Ne jamais désactiver l'authentification pour faire passer le
test. Arrêter ensuite `cloudflared` et supprimer le conteneur d'essai.

Un Quick Tunnel ne doit pas être enregistré dans Render comme URL de production :
il disparaît à l'arrêt du processus et n'offre aucune garantie d'uptime.

**Limite actuelle :** ce worker local peut joindre l'Agent local, mais l'API
EventLink hébergée sur Render ne peut pas joindre `127.0.0.1` sur le PC. Le
parcours complet de création/validation d'un suivi depuis l'application publiée
nécessite donc encore une URL HTTPS sécurisée vers l'Agent (par exemple un
tunnel privé) ou un hébergement gratuit vérifié de l'API Agent. Ne jamais
configurer `localhost` comme URL Agent dans Render. Aucun tunnel, service ou
déploiement n'est créé par cette procédure.

Cette variante évite le coût d'un worker permanent, mais dépend de la
disponibilité du PC et ne constitue pas à elle seule une activation de la
surveillance en production.

## Architecture cible

Déployer d'abord l'API Opportunity Agent sur une adresse HTTPS accessible depuis
EventLink. Elle doit conserver sa base PostgreSQL, ses migrations, ses réglages
de gouvernance et son authentification service-à-service. L'API ne doit pas être
remplacée par le processus scheduler ou par le worker Dramatiq : ce sont des
processus distincts du dépôt Agent.

Après validation de l'API distante, créer un unique Background Worker Render
pour EventLink, à partir du même dépôt et de la même branche que l'API EventLink.
Ne jamais exécuter plusieurs instances de ce worker : la planification actuelle
est conçue pour un singleton.

## Configuration du Background Worker EventLink

| Paramètre Render | Valeur |
| --- | --- |
| Type | Background Worker |
| Dépôt | `https://github.com/EgueRichnel2025/Eventlink` |
| Branche | `main` (après intégration explicite des commits de fonctionnalité) |
| Root Directory | `backend` |
| Runtime | Python |
| Build Command | `pip install -r requirements.txt` |
| Start Command | `python -m app.workers.opportunity_watch_runner` |
| Région | Ohio, pour rester proche de l'API EventLink actuelle |
| Instances | Une seule |

Le worker doit recevoir les mêmes paramètres MongoDB que l'API EventLink, sans
copier ni afficher leurs valeurs dans les dépôts ou les journaux. Variables
nécessaires ou utiles :

- `MONGODB_URI` et `MONGODB_DB_NAME` : même base EventLink que l'API ;
- `OPPORTUNITY_AGENT_BASE_URL` : URL HTTPS publique de l'API Agent ;
- `OPPORTUNITY_AGENT_SERVICE_TOKEN` : secret partagé avec
  `OPPORTUNITY_CATALOG_SERVICE_TOKEN` côté Agent ;
- `OPPORTUNITY_AGENT_OFFICIAL_PAGE_INSPECTION_ENABLED=true` : seulement après
  activation de l'inspection officielle côté Agent et vérification de sa
  gouvernance/allowlist ;
- `OPPORTUNITY_WATCH_MONITOR_ENABLED=true` : à activer en dernier ;
- `OPPORTUNITY_WATCH_MONITOR_INTERVAL_SECONDS=21600` : contrôle toutes les six
  heures par défaut.

`FIREBASE_CREDENTIALS_PATH` est facultatif pour la persistance des notifications
in-app. Pour activer les push FCM, fournir le fichier de credentials par un
mécanisme de secret file adapté au runtime et vérifier que le chemin existe dans
le worker. Ne jamais placer le JSON de service account dans Git.

## Ordre d'activation obligatoire

1. Intégrer et déployer l'API Agent avec sa base PostgreSQL et ses migrations.
2. Vérifier les endpoints de santé depuis l'extérieur et tester les endpoints
   Agent avec authentification service-à-service.
3. Configurer le même secret aléatoire dans `OPPORTUNITY_CATALOG_SERVICE_TOKEN`
   côté Agent et `OPPORTUNITY_AGENT_SERVICE_TOKEN` côté EventLink. Ne pas
   réutiliser un jeton de développement local.
4. Configurer l'URL HTTPS Agent et les variables de surveillance sur l'API
   EventLink ; laisser `OPPORTUNITY_WATCH_MONITOR_ENABLED=false`.
5. Intégrer la branche EventLink après revue, déployer l'API, puis créer le
   Background Worker avec les variables nécessaires et le monitoring toujours
   désactivé.
6. Vérifier les logs de démarrage, l'accès MongoDB, l'accès Agent et le contrôle
   d'une opportunité de test autorisée. Vérifier qu'aucune donnée absente n'est
   interprétée comme une suppression.
7. Activer le flag du worker en dernier, avec une seule instance, puis vérifier
   le premier cycle, l'instantané de référence et l'absence de notifications
   dupliquées.

## Garde-fous

- Ne pas configurer `127.0.0.1` ou `localhost` comme URL Agent sur Render.
- Ne pas démarrer le worker avant que l'API Agent distante et l'authentification
  service-à-service soient opérationnelles.
- Ne pas activer l'inspection de pages sans allowlist de domaines approuvés et
  droits de collecte adaptés côté Agent.
- Ne pas créer le worker à partir d'une branche qui n'a pas été revue et
  intégrée à la branche de déploiement.
- Ne pas créer de service Render, modifier des variables de production, lancer
  un déploiement ou activer le worker sans autorisation explicite.
