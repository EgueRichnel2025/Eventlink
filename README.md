# 🔗 EventLink

> **Organisez les liens importants de vos groupes et ne perdez plus aucune opportunité.**

**EventLink** est une application mobile collaborative développée avec **Flutter**, permettant aux membres d'un même groupe de **centraliser, partager et suivre des liens importants** : opportunités, formations, concours, hackathons, événements, ressources, etc.

L'idée est simple : dans une conversation classique, les liens importants peuvent rapidement être noyés parmi les messages. EventLink permet de les regrouper dans un espace dédié où chaque membre peut les consulter et suivre son propre statut.

---

## 🎯 Pourquoi EventLink ?

Dans les groupes de discussion, de nombreux liens intéressants sont partagés quotidiennement.

Par exemple :

* 🎓 une formation ;
* 💼 une opportunité ;
* 🏆 un hackathon ;
* 💰 une bourse ;
* 📚 une ressource ;
* 🎉 un événement ;
* 🌐 un site intéressant.

Mais après plusieurs jours, retrouver un lien précis dans une longue conversation peut devenir difficile.

### EventLink propose une solution simple :

> **Centraliser les liens importants d'un groupe dans une application dédiée.**

Chaque membre peut ainsi retrouver les événements partagés, consulter leurs informations et indiquer son propre statut.

---

# ✨ Fonctionnalités actuelles

## 👤 Authentification

L'application permet actuellement aux utilisateurs de :

* créer un compte ;
* se connecter ;
* se déconnecter ;
* accéder à leur espace personnel ;
* consulter leur profil.

Les mots de passe sont hashés côté backend avant leur stockage.

---

## 👥 Groupes

EventLink fonctionne autour de groupes.

Un utilisateur peut :

* créer un groupe ;
* obtenir un code d'invitation ;
* partager ce code avec d'autres personnes ;
* rejoindre un groupe grâce à son code.

Les membres d'un même groupe peuvent ensuite partager et consulter les événements du groupe.

### Exemple

```text
Utilisateur A
     │
     │ crée
     ▼
  Groupe
     │
     │ code d'invitation
     ▼
ABC123
     │
     ├──────────► Utilisateur B
     ├──────────► Utilisateur C
     └──────────► Utilisateur D
```

---

# 🔗 Événements

Un membre peut ajouter un événement au groupe.

Un événement peut actuellement contenir :

* 🔗 un lien ;
* 📝 une description ;
* 🖼️ une image ;
* 👤 l'utilisateur qui l'a ajouté ;
* 📅 sa date d'ajout.

Les événements sont ensuite affichés aux membres du groupe.

---

# 📊 Statut personnel

Chaque utilisateur peut suivre son propre état concernant un événement.

Les statuts actuellement utilisés sont :

* 👀 **À voir**
* 📝 **Inscrit**
* ✅ **Passé**

Le statut est personnel à chaque membre.

Par exemple, si Alice indique qu'elle est **inscrite** à un événement, cela ne change pas le statut de Bob.

---

# 💬 Commentaires

Les membres peuvent commenter les événements.

Cela permet notamment de :

* poser une question ;
* donner une information ;
* réagir à une opportunité ;
* discuter avec les autres membres du groupe.

Les commentaires sont associés à leur auteur et à l'événement concerné.

---

# 🔔 Notifications

EventLink intègre un système de notifications push basé sur **Firebase Cloud Messaging (FCM)**.

Le backend possède un service permettant d'envoyer des notifications aux membres concernés lorsqu'un nouvel événement est ajouté.

La fonctionnalité nécessite une configuration Firebase valide.

Si Firebase n'est pas configuré, l'application continue de fonctionner et les notifications sont simplement désactivées.

---

# 👤 Profil

Chaque utilisateur dispose d'un espace profil permettant notamment de consulter :

* ses informations ;
* son groupe ;
* le nom du groupe ;
* le code d'invitation du groupe.

---

# 📱 Interface mobile

L'application est développée avec Flutter afin de proposer une expérience mobile multiplateforme.

La structure du projet contient actuellement les configurations Flutter pour :

* Android ;
* iOS ;
* Web ;
* Windows ;
* Linux ;
* macOS.

---

# 🏗️ Architecture

EventLink utilise une architecture séparant l'application mobile du backend.

```text
┌─────────────────────────────┐
│       Application Flutter   │
│            Dart             │
└──────────────┬──────────────┘
               │
               │ HTTP / REST
               ▼
┌─────────────────────────────┐
│          FastAPI            │
│          Python             │
└──────────────┬──────────────┘
               │
               ▼
┌─────────────────────────────┐
│          MongoDB            │
│         Database            │
└─────────────────────────────┘
               │
               │
               ▼
┌─────────────────────────────┐
│   Firebase Cloud Messaging  │
│        Notifications        │
└─────────────────────────────┘
```

---

# 🛠️ Technologies utilisées

| Technologie                  | Utilisation                     |
| ---------------------------- | ------------------------------- |
| **Flutter**                  | Application mobile              |
| **Dart**                     | Développement de l'application  |
| **FastAPI**                  | API backend                     |
| **Python**                   | Développement du backend        |
| **MongoDB**                  | Base de données                 |
| **Firebase Cloud Messaging** | Notifications push              |
| **Passlib / bcrypt**         | Hashage des mots de passe       |
| **Provider**                 | Gestion d'état Flutter          |
| **REST API**                 | Communication Flutter ↔ Backend |

---

# 📂 Structure du projet

```text
Eventlink/
│
├── android/
├── ios/
├── linux/
├── macos/
├── windows/
├── web/
│
├── assets/
│   └── images/
│       └── logo_eventlink.jpeg
│
├── lib/
│   ├── config/
│   │   ├── constants.dart
│   │   └── theme.dart
│   │
│   ├── models/
│   │   ├── event_model.dart
│   │   ├── groupe_model.dart
│   │   └── user_model.dart
│   │
│   ├── providers/
│   │   ├── auth_provider.dart
│   │   └── event_provider.dart
│   │
│   ├── screens/
│   │   ├── auth/
│   │   ├── events/
│   │   ├── profil_screen.dart
│   │   └── splash_screen.dart
│   │
│   ├── services/
│   │   ├── api_service.dart
│   │   ├── auth_service.dart
│   │   └── notification_service.dart
│   │
│   ├── widgets/
│   │   ├── event_card.dart
│   │   ├── loading_indicator.dart
│   │   ├── password_field.dart
│   │   └── status_badge.dart
│   │
│   └── main.dart
│
├── eventlink_backend/
│   ├── app/
│   │   ├── models/
│   │   ├── routes/
│   │   ├── schemas/
│   │   ├── services/
│   │   └── utils/
│   │
│   ├── main.py
│   ├── requirements.txt
│   └── .env.example
│
├── assets/
├── pubspec.yaml
├── analysis_options.yaml
├── .gitignore
└── README.md
```

---

# ⚙️ Installation

## Prérequis

Avant de commencer, installer :

* [Flutter](https://docs.flutter.dev/get-started/install)
* Python 3
* MongoDB
* Git

---

## 1. Cloner le projet

```bash
git clone https://github.com/EgueRichnel2025/Eventlink.git
cd Eventlink
```

---

# 2. Configurer le backend

Entrer dans le backend :

```bash
cd eventlink_backend
```

Créer un environnement virtuel :

```bash
python -m venv venv
```

### Windows — Git Bash

```bash
source venv/Scripts/activate
```

### Windows — PowerShell

```powershell
.\venv\Scripts\Activate.ps1
```

### Linux / macOS

```bash
source venv/bin/activate
```

Installer les dépendances :

```bash
pip install -r requirements.txt
```

---

## 3. Configurer les variables d'environnement

Copier le fichier d'exemple :

```bash
cp .env.example .env
```

Le fichier `.env.example` contient actuellement :

```env
MONGO_URI=mongodb+srv://utilisateur:motdepasse@cluster.mongodb.net/eventlink
PORT=8000
FIREBASE_CREDENTIALS_PATH=firebase-credentials.json
```

Remplacer les valeurs d'exemple par vos propres paramètres.

### ⚠️ Sécurité

Ne jamais publier :

```text
.env
firebase-credentials.json
```

Ces fichiers sont exclus du dépôt via `.gitignore`.

---

# 4. Lancer le backend

Depuis `eventlink_backend` :

```bash
uvicorn main:app --reload --port 8000
```

Le backend sera disponible sur :

```text
http://localhost:8000
```

---

# 5. Installer les dépendances Flutter

Revenir à la racine du projet :

```bash
cd ..
```

Puis :

```bash
flutter pub get
```

Vérifier l'environnement Flutter :

```bash
flutter doctor
```

---

# 6. Lancer l'application

```bash
flutter run
```

Vous pouvez également choisir un appareil ou un émulateur spécifique :

```bash
flutter devices
```

puis :

```bash
flutter run -d <device_id>
```

---

# 🔐 Sécurité

EventLink prend en compte plusieurs bonnes pratiques :

* les mots de passe ne sont pas stockés en clair ;
* les mots de passe sont hashés avec bcrypt ;
* les variables sensibles sont stockées dans `.env` ;
* les credentials Firebase sont exclus du dépôt Git ;
* les fichiers temporaires Python sont ignorés ;
* l'environnement virtuel Python n'est pas versionné.

---

# 📌 État actuel du projet

EventLink est actuellement un **MVP en développement**.

### Fonctionnalités disponibles

* [x] Inscription
* [x] Connexion
* [x] Déconnexion
* [x] Gestion de l'authentification
* [x] Création de groupe
* [x] Génération d'un code d'invitation
* [x] Rejoindre un groupe
* [x] Affichage du profil
* [x] Création d'événement
* [x] Ajout de lien
* [x] Ajout de description
* [x] Ajout d'image
* [x] Liste des événements
* [x] Détail d'un événement
* [x] Statut personnel d'un événement
* [x] Commentaires
* [x] Intégration du système FCM
* [x] API REST FastAPI
* [x] Base de données MongoDB
* [x] Application Flutter

---

# ⚠️ Limites actuelles

EventLink est encore en développement.

Certaines fonctionnalités sont présentes dans la structure du projet mais nécessitent encore des améliorations ou une intégration plus complète.

Par exemple :

* la récupération de mot de passe doit encore être améliorée pour proposer un véritable processus sécurisé de récupération par email ;
* le système de notifications nécessite une configuration Firebase complète ;
* l'extraction automatique des informations depuis les liens peut encore être améliorée ;
* certaines fonctionnalités avancées de gestion des groupes restent à développer.

---

# 🚀 Pistes d'amélioration

Les fonctionnalités suivantes pourraient être ajoutées dans les prochaines versions.

## 🔎 Recherche et filtres

Permettre aux utilisateurs de rechercher rapidement un événement par :

* titre ;
* description ;
* catégorie ;
* statut.

---

## 🏷️ Catégorisation

Ajouter des catégories :

* 🎓 Formation
* 💼 Opportunité
* 🏆 Hackathon
* 💰 Bourse
* 🎉 Événement
* 📚 Ressource
* 🌐 Autre

---

## 📅 Calendrier

Ajouter une vue calendrier permettant de visualiser les événements importants.

---

## ⏰ Rappels

Permettre aux utilisateurs de programmer un rappel pour un événement.

---

## 🔗 Analyse automatique des liens

Lorsqu'un utilisateur colle un lien, EventLink pourrait automatiquement récupérer :

* le titre ;
* l'image ;
* la description ;
* le nom du site.

Cela permettrait de créer automatiquement une carte plus riche.

---

## 👥 Gestion avancée des groupes

Ajouter :

* administrateurs de groupe ;
* rôles ;
* gestion des membres ;
* suppression d'un membre ;
* transfert de propriété ;
* possibilité de quitter un groupe.

---

## 🔔 Notifications avancées

Ajouter des notifications pour :

* nouvel événement ;
* nouveau commentaire ;
* rappel ;
* modification d'un événement ;
* activité importante du groupe.

---

## 📊 Statistiques

Permettre aux utilisateurs de voir :

* nombre d'événements ajoutés ;
* événements suivis ;
* événements terminés ;
* événements auxquels ils sont inscrits.

---

# 🎯 Vision

EventLink part d'une idée simple :

> **Les conversations servent à échanger. EventLink sert à ne pas perdre ce qui compte.**

L'objectif est de proposer un espace où les groupes peuvent conserver leurs opportunités et événements importants de manière structurée, plutôt que de les laisser disparaître dans le flux d'une conversation.

---

# 👨‍💻 Auteur

**EGUE RICHNEL Céphas Habir  && SYLLA IMOROU IZOU-Dine**

---

## 📄 Licence

Projet actuellement en développement.

La licence pourra être définie ultérieurement.
