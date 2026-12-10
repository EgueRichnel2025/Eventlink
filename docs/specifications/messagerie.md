# Spécification fonctionnelle — Messagerie EventLink

- **Date :** 10 décembre 2026
- **Statut :** exigences à prendre en compte pour la conception et les prochaines implémentations
- **Référence d'expérience :** interactions familières à WhatsApp, adaptées à l'identité visuelle d'EventLink.

## 1. Interactions avec les messages

Dans chaque discussion, l'utilisateur doit pouvoir :

- **Épingler un message** pour le retrouver facilement dans la conversation.
- **Réagir à un message** avec un emoji.
- **Répondre en faisant glisser le message vers la droite** (geste de réponse rapide).
- **Faire un appui long sur un message** pour ouvrir un menu d'actions contextuel. Ce menu doit notamment donner accès à la réponse, aux réactions et à l'épinglage.

Les interactions doivent être naturelles, rapides et cohérentes sur l'ensemble des discussions.

## 2. Apparence des discussions

- Chaque discussion possède un **fond de conversation par défaut**.
- L'utilisateur doit pouvoir personnaliser ce fond avec **une image qu'il choisit lui-même**.
- Les messages envoyés par l'utilisateur courant doivent être affichés avec une **couleur plus vive et affirmée**.
- Les messages reçus des autres participants doivent utiliser une **couleur plus légère**.
- La distinction entre messages envoyés et reçus doit rester immédiatement visible, avec un contraste suffisant pour que le texte soit lisible.

## 3. Photos et stockage des médias

### Règle fondamentale

**Les fichiers photo ne doivent pas être enregistrés dans MongoDB ni intégrés directement aux documents de messages.**

Les photos doivent être conservées localement sur les téléphones des utilisateurs après réception, dans la mesure permise par les autorisations et l'espace disponible sur l'appareil.

### Conséquence pour l'envoi et la réception

Une photo envoyée doit pouvoir être transférée et consultée par les autres participants. Le fait de la garder uniquement sur le téléphone de l'expéditeur ne suffit donc pas.

L'architecture devra utiliser un mécanisme séparé pour le transfert des fichiers (par exemple un stockage de fichiers/objets distinct de MongoDB). Les appareils des destinataires pourront ensuite télécharger et conserver une copie locale.

MongoDB ne conservera que les **informations nécessaires au message et à la référence du média**, par exemple :
- l'identifiant ou la référence du fichier distant ;
- le nom et le type MIME ;
- la taille du fichier ;
- les métadonnées utiles à l'affichage et au téléchargement.

Les octets de la photo eux-mêmes ne doivent pas être stockés dans MongoDB.

## 4. Objectif d'expérience

La messagerie EventLink doit reprendre les habitudes d'utilisation qui rendent WhatsApp intuitif : gestes simples, actions accessibles sur les messages, personnalisation visuelle des discussions et partage de photos fluide.

Il s'agit de reproduire cette **logique d'expérience utilisateur**, tout en conservant l'identité graphique propre à EventLink.

## 5. Point de vigilance sur l'état d'avancement

Ce document consigne les attentes fonctionnelles exprimées pour EventLink. Il ne signifie pas que ces fonctionnalités sont déjà développées, testées ou opérationnelles.

Avant de considérer la messagerie comme prête, chaque comportement devra être vérifié dans l'application et, lorsque nécessaire, dans le backend et le mécanisme de transfert des médias.
