"""
utils/security.py
Hash de mot de passe et génération de code d'invitation.
"""

import random
import string
from passlib.context import CryptContext

pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")


def hasher_mot_de_passe(mot_de_passe: str) -> str:
    return pwd_context.hash(mot_de_passe)


def verifier_mot_de_passe(mot_de_passe_clair: str, mot_de_passe_hash: str) -> bool:
    return pwd_context.verify(mot_de_passe_clair, mot_de_passe_hash)


def generer_code_invitation(longueur: int = 6) -> str:
    caracteres = string.ascii_uppercase + string.digits
    return "".join(random.choice(caracteres) for _ in range(longueur))