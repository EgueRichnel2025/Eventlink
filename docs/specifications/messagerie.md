# Spécification fonctionnelle — Messagerie EventLink

- **Date :** 10 décembre 2026
- **Statut :** discussions collectives rattachées à un sujet/événement et accessibles aux membres du groupe concerné.
- **Référence d'expérience :** interactions familières à WhatsApp, adaptées à l'identité visuelle d'EventLink.

## 1. Interactions avec les messages

Dans chaque discussion, l'utilisateur doit pouvoir :

- **Épingler un message** pour le retrouver facilement dans la conversation.
- **Réagir à un message** avec un emoji.
- **Répondre en faisant glisser le message vers la droite** (geste de réponse rapide).
- **Faire un appui long sur un message** pour ouvrir un menu d'actions contextuel. Ce menu doit notamment donner accès à la réponse, aux réactions et à l'épinglage.

Les interactions doivent être naturelles, rapides et cohérentes sur l'ensemble des discussions.

## 2. Apparence des discussions

- Le fil de discussion utilise le **fond EventLink** aux rubans ivoire, orange et pêche fourni par le projet. Le cadrage doit laisser apparaître clairement ses motifs, même lorsque le fil est large et contient peu de messages.
- Les messages envoyés par l'utilisateur courant doivent être affichés avec une **couleur plus vive et affirmée**.
- Les messages reçus des autres participants doivent utiliser une **couleur plus légère**.
- La distinction entre messages envoyés et reçus doit rester immédiatement visible, avec un contraste suffisant pour que le texte soit lisible.

## 3. Images et stockage des médias

### 3.1 Image jointe à une publication EventLink

L’image choisie dans l’écran de création d’une publication (événement) est stockée dans le bucket privé Supabase Storage `eventlink-media`, sous `events/<user_id>/<filename>`. Le backend FastAPI effectue l’envoi, puis conserve uniquement l’URL de référence dans le document de l’événement MongoDB. L’accès à l’image passe par une route API authentifiée qui vérifie l’appartenance au groupe de la publication. Le bucket ne doit jamais être public.

Les octets de l’image ne sont jamais enregistrés dans MongoDB. Chaque appareil peut conserver une copie locale après téléchargement. Supprimer l’image originale de la galerie de l’auteur ne supprime donc pas l’image de la publication.

### 3.2 Photos échangées dans les discussions

Les photos éventuellement jointes aux messages de discussion suivent un parcours distinct de l’image d’une publication. Leur stockage est séparé de MongoDB, dans `backend/private_uploads/messages/<event_id>/`, avec un téléchargement protégé par authentification et appartenance au groupe. Chaque appareil conserve sa propre copie locale. Cette fonctionnalité ne constitue pas le parcours de stockage des images jointes aux publications.

MongoDB conserve uniquement les références et métadonnées utiles (URL, type MIME, taille), jamais les octets des photos.

## 4. Objectif d'expérience

Les discussions EventLink doivent reprendre les habitudes d'utilisation qui rendent WhatsApp intuitif : gestes simples, actions accessibles sur les messages, identité visuelle cohérente et partage de photos fluide.

Il s'agit de proposer cette **expérience de discussion collective**, tout en conservant l'identité graphique propre à EventLink.

## 5. État de l'implémentation

La première livraison concerne le fil de discussion des commentaires d'événements existant :

- fond EventLink intégré depuis `assets/images/backgrounds/eventlink_conversation_wallpaper.jpeg` ;
- messages de l'utilisateur courant à droite, en orange, et messages reçus à gauche, sur des bulles claires ;
- réponse rapide par glissement vers la droite et actions par appui long ;
- conservation des réactions emoji et de l'épinglage déjà présents (l'épinglage reste soumis aux droits administrateur/propriétaire du groupe) ;
- envoi prévu vers le bucket privé Supabase `eventlink-media`, avec les octets hors de MongoDB ;
- téléchargement protégé par le backend et cache local persistant des photos sur les appareils ;
- suppression de l’objet distant lors de la suppression du message photo.

Les discussions EventLink sont collectives : elles permettent aux membres d'un groupe d'échanger autour d'un sujet ou d'un événement. Il ne s'agit pas d'une messagerie privée autonome entre deux utilisateurs. Le fond EventLink fourni est le fond visuel des discussions ; la spécification ne prévoit pas de sélecteur de fonds individuels.

Le bucket Supabase privé `eventlink-media` est créé et configuré (JPEG/PNG/WebP, 10 Mio maximum par objet). Le backend local charge `SUPABASE_SECRET_KEY` depuis `backend/.env`. Un test réel contre Supabase a validé l’envoi, le téléchargement avec comparaison exacte des octets, la suppression et la confirmation d’absence de l’objet supprimé. Le parcours de création d’une publication (`POST /events/upload`) est raccordé à ce bucket privé ; son affichage utilise le téléchargement authentifié côté Flutter. Les tests automatisés backend couvrent le contrôle d’accès au groupe et le nettoyage de l’image à la suppression de la publication. La clé secrète (`sb_secret_…`) reste exclusivement côté serveur, dans l’en-tête `apikey` : elle ne doit jamais être intégrée à Flutter, commitée ou partagée publiquement. Un test fonctionnel complet depuis deux comptes sur l’interface reste à réaliser.
