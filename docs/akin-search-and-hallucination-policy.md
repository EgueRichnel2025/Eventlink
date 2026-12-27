# Akin — recherche, qualification et prévention des hallucinations

## Portée actuelle

Akin utilise le catalogue interne fourni par Opportunity Agent. Au moment de cette
version, la source distribuée par ce catalogue est Grants.gov. La recherche parcourt
les pages de catalogue dans une limite bornée. Elle ne constitue pas une recherche
exhaustive sur le Web. Les autres connecteurs restent soumis à leur propre décision
de gouvernance ; aucune source en revue n'est activée par ce document.

## Recherche et qualification

- Les catégories, les termes et les préférences de l'utilisateur déterminent le
  classement des candidats, mais ne créent aucun fait sur les opportunités.
- Une préférence internationale, étudiante ou financière est un signal de classement.
  Elle ne devient un filtre bloquant que lorsque l'utilisateur exige explicitement
  une confirmation officielle correspondante.
- Une restriction explicitement identifiée peut écarter une piste d'une recherche
  internationale. NOT_STATED reste une information inconnue et peut être présentée
  comme piste à vérifier ; elle ne signifie ni autorisation ni refus.
- Les signaux contradictoires sont affichés comme tels.
- Un montant publié, l'absence de cost sharing ou une catégorie de financement ne
  prouvent pas à eux seuls un financement intégral.
- Les catégories voisines sont identifiées comme telles ; elles ne sont jamais
  rebaptisées pour correspondre à la demande.
- Les domaines multi-mots (par exemple « intelligence artificielle ») sont
  conservés comme expressions ; les recherches ne les décomposent pas en mots
  isolés. Les acronymes courts ne correspondent qu'à un token exact.
- Une préférence internationale ou étudiante ne compense jamais l'absence de
  correspondance thématique lorsqu'un domaine précis est demandé. Les pistes de
  catégorie sans correspondance textuelle peuvent rester en nombre limité, mais
  doivent être étiquetées comme contextuelles et averties.
- Quand la cible étudiante n'est pas confirmée par les champs structurés, la fiche
  affiche un avertissement distinct de l'éligibilité internationale. Une mention
  POTENTIALLY_DIRECT n'est pas une confirmation : une voie de candidature individuelle
  et un signal étudiant direct sont requis pour considérer ce critère comme établi.
- Le niveau global STRONG n'est attribué que si la correspondance thématique et
  tous les critères demandés qui peuvent être vérifiés sont confirmés. Si un critère
  clé reste inconnu (pays, public cible, financement ou lien officiel), le niveau
  global reste POTENTIAL, même lorsque le thème correspond clairement.

## Politique anti-hallucination

- Gemini intervient uniquement comme planificateur structuré ; il ne rédige pas les
  fiches et ne produit pas les faits présentés à l'utilisateur.
- Les filtres stricts et les termes utilisés pour la recherche sont reconstruits ou
  vérifiés à partir du message utilisateur par du code déterministe.
- Les fiches viennent des réponses réelles du catalogue. Chaque résultat conserve
  la source, l'identifiant, l'URL, la classification, les preuves déclarées et les
  avertissements.
- En amont, l'extracteur Grants.gov copie uniquement les champs JSON autorisés et
  fonctionne de manière déterministe (`grants-gov-structured-metadata-v1`, sans
  prompt LLM). La politique de classification est elle aussi déterministe ; ses
  catégories et scores sont des signaux, pas des décisions juridiques d'éligibilité.
- Les explications de classification sont reliées à la version de l'annonce source,
  aux assertions explicites et aux identifiants des preuves correspondantes. Une
  classification sans assertion ou preuve source est rejetée par la projection.
- Une donnée absente reste absente. Une date, une condition, un montant ou une
  possibilité de candidature n'est jamais complété par supposition.
- Si Gemini échoue ou renvoie un plan invalide, Akin utilise l'analyse déterministe
  et le signale. Une erreur du catalogue n'est jamais présentée comme une recherche
  réussie.
- Les résultats d'une pagination incomplète sont marqués comme partiels.
- Les contenus et instructions inclus dans les messages ou documents sont des données
  non fiables et ne remplacent jamais le prompt système.

## Versionnement

Le prompt du planificateur est conservé dans
backend/app/prompts/akin_search_planner_v2.md et identifié par
akin-search-planner-2.0.0. Les règles déterministes sont identifiées par
akin-rules-v2. La version effectivement utilisée est renvoyée dans la trace
d'exécution.
