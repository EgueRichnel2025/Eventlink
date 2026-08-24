"""
services/fcm_service.py
Envoie les notifications push via Firebase Cloud Messaging.

Tant que firebase-credentials.json n'est pas rempli avec de vraies clés,
cette fonction ne plante pas : elle affiche juste un avertissement.
"""

import os
from app.config import FIREBASE_CREDENTIALS_PATH

_firebase_initialise = False
_firebase_disponible = False


def _initialiser_firebase():
    global _firebase_initialise, _firebase_disponible
    if _firebase_initialise:
        return

    _firebase_initialise = True

    if not os.path.exists(FIREBASE_CREDENTIALS_PATH):
        print("⚠️  firebase-credentials.json introuvable — notifications désactivées pour l'instant.")
        return

    try:
        import firebase_admin
        from firebase_admin import credentials
        cred = credentials.Certificate(FIREBASE_CREDENTIALS_PATH)
        firebase_admin.initialize_app(cred)
        _firebase_disponible = True
    except Exception as e:
        print(f"⚠️  Erreur d'initialisation Firebase : {e}")


async def envoyer_notification_groupe(fcm_tokens: list, titre: str, corps: str):
    """Envoie une notification push. Ne fait rien si Firebase n'est pas configuré."""
    if not fcm_tokens:
        return

    _initialiser_firebase()
    if not _firebase_disponible:
        return

    try:
        from firebase_admin import messaging
        message = messaging.MulticastMessage(
            notification=messaging.Notification(title=titre, body=corps),
            tokens=fcm_tokens,
        )
        response = messaging.send_multicast(message)
        print(f"Notifications envoyées : {response.success_count}/{len(fcm_tokens)}")
    except Exception as e:
        print(f"Erreur lors de l'envoi des notifications : {e}")