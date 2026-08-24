from app.database import get_collection
from app.utils.security import verifier_mot_de_passe


async def verifier_email_existe(email: str) -> bool:
    users = get_collection("users")
    utilisateur = await users.find_one({"email": email})
    return utilisateur is not None


async def authentifier_utilisateur(email: str, mot_de_passe: str):
    users = get_collection("users")
    utilisateur = await users.find_one({"email": email})
    if not utilisateur:
        return None
    if not verifier_mot_de_passe(mot_de_passe, utilisateur["mot_de_passe_hash"]):
        return None
    return utilisateur