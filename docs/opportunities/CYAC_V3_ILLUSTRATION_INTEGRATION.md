# Continental Youth AI Challenge — intégration de l'illustration V3

Date de vérification de la source : 30 décembre 2026
Statut : **raccord Flutter préparé ; publication en catalogue bloquée**

## Source et faits vérifiés

Page officielle : https://cyaclive.quiviveglobal.org/
Pages officielles complémentaires :
- https://cyaclive.quiviveglobal.org/challenge/
- https://cyaclive.quiviveglobal.org/rules/
- https://cyaclive.quiviveglobal.org/faq/

La page officielle annonce une clôture des soumissions le **28 février 2027 à 23:59 GMT+1**, une participation gratuite, et une éligibilité des personnes de moins de 40 ans de tout pays. Les candidatures peuvent être individuelles ou en équipe si chaque membre respecte la limite d'âge. Une seule soumission est permise par candidat. Le défi comporte neuf catégories, dont langues africaines, agriculture et souveraineté alimentaire, santé, éducation et compétences, emploi/commerce/inclusion financière, climat/énergie/environnement, commerce/intégration régionale, services publics et innovation ouverte.

Sources consultées le 30 décembre 2026 : pages officielles CYAC ci-dessus. La FAQ précise notamment que les participants doivent considérer leurs propres dépenses et que les règles de propriété intellectuelle méritent une lecture attentive avant de soumettre une solution.

## Image associée

- Fichier candidat non embarqué dans l’application : `docs/opportunities/candidate-assets/TI-OPP-005_CYAC_2026-2027_V3.png`
- Origine : image V3 de Text2Image, générée par Z-Image-Turbo puis retouchée localement sur CPU ; l'icône carrée officielle EventLink est posée en signature.
- Contenu : cinq jeunes personnes collaborant autour d'un ordinateur dans un espace de travail générique ; aucun produit, secteur, prototype, lieu ou participant réel n'est identifié.
- La carte affiche explicitement la mention « Illustration éditoriale » pour éviter toute confusion avec une photographie documentaire.
- Le manifeste JSON voisin conserve les empreintes et les limites de droits. La licence Apache-2.0 concerne le modèle ; elle ne constitue pas, à elle seule, un avis juridique sur les droits de sortie, l'utilisation commerciale ou les droits séparés de l'icône EventLink.

## Règle de raccord dans l'application

`OpportunityIllustrations.assetForPublicationUrl()` reconnaît uniquement une URL HTTPS dont l'hôte exact est `cyaclive.quiviveglobal.org`. Le titre, le texte libre et les hôtes ressemblants ne servent jamais de clé. Une fiche Grants.gov, une page homonyme ou un domaine suffixé ne recevra pas cette image. Le verrou `cyacPublicationApproved` est actuellement `false` : la fonction retourne donc `null` et aucune image ne s’affiche.

Le modèle mobile expose `illustrationAsset` à partir de `publication_url`. Le rendu de la carte est implémenté en 16:9, avec une légende indiquant que l’image ne représente ni les participants réels ni le lieu du concours. Il reste inactif tant que le verrou de publication est fermé.

## Limite actuelle du catalogue — blocage conservé

La route active `GET /api/v1/opportunities` a été interrogée avec le jeton service EventLink le 30 décembre 2026. Les recherches exactes `Continental Youth AI Challenge`, `QUI VIVE Global` et `Quivive` retournent chacune **zéro fiche**.

Le contrat actuel du catalogue dépend de sources officiellement configurées et explicitement autorisées pour `REDISTRIBUTE_CONTENT`. La documentation de l'Opportunity Agent liste actuellement Grants.gov et l'API EU Funding & Tenders comme sources candidates du catalogue ; elle indique que le périmètre est limité aux sources autorisées pour diffusion. Quivive n'est pas présent dans cette liste vérifiée. Ce PR n'ajoute donc aucune fiche manuelle, ne modifie ni les données du catalogue ni les droits de source, et n'affirme pas que le concours est déjà publié dans EventLink.

Le raccord de code est préparé. Même après l’arrivée d’un `source_item` canonique et l’autorisation de diffusion, l’image restera inactive tant que la revue humaine et la revue des droits ne seront pas validées. L’activation exigera un changement versionné qui ouvre le verrou, déplace l’image candidate dans les assets Flutter et l’ajoute explicitement au manifeste d’assets. D’ici là, aucun écran du catalogue ne l’affichera et le PNG n’est pas embarqué dans le binaire mobile.

## Portes restantes avant production

1. Évaluer et approuver explicitement la gouvernance d'accès/diffusion de la source Quivive, ou attendre son ingestion via un connecteur déjà autorisé.
2. Obtenir la fiche canonique dans le catalogue et vérifier son URL officielle exacte.
3. Terminer la revue humaine finale de l'image et la revue des droits de l'asset.
4. Après ces validations, déplacer le PNG candidat de `docs/opportunities/candidate-assets/` vers les assets Flutter, l’ajouter au manifeste d’assets, puis ouvrir `cyacPublicationApproved` dans un changement versionné et testé.

Le présent changement prépare le rendu mobile uniquement. Il ne publie pas le concours, ne crée pas de faux résultat, n'autorise pas la redistribution de contenu source et ne modifie pas les préférences ou les statuts d'opportunité.
