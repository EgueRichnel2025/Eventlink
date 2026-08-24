from fastapi import APIRouter, HTTPException
from app.schemas.user_schema import (
    UserCreate, UserLogin, UserOut, ForgotPasswordRequest, ResetPasswordRequest
)
from app.services.auth_service import verifier_email_existe, authentifier_utilisateur
from app.utils.security import hasher_mot_de_passe
from app.database import get_collection

router = APIRouter()


@router.post("/register", response_model=UserOut)
async def register(user: UserCreate):
    if await verifier_email_existe(user.email):
        raise HTTPException(status_code=400, detail="Cet email est déjà utilisé")

    users = get_collection("users")
    nouvel_utilisateur = {
        "nom": user.nom,
        "email": user.email,
        "mot_de_passe_hash": hasher_mot_de_passe(user.mot_de_passe),
        "fcm_token": None,
        "groupe_id": None,
    }
    resultat = await users.insert_one(nouvel_utilisateur)

    return UserOut(
        id=str(resultat.inserted_id),
        nom=user.nom,
        email=user.email,
        groupe_id=None,
    )


@router.post("/login", response_model=UserOut)
async def login(credentials: UserLogin):
    utilisateur = await authentifier_utilisateur(credentials.email, credentials.mot_de_passe)
    if not utilisateur:
        raise HTTPException(status_code=401, detail="Email ou mot de passe incorrect")

    return UserOut(
        id=str(utilisateur["_id"]),
        nom=utilisateur["nom"],
        email=utilisateur["email"],
        groupe_id=utilisateur.get("groupe_id"),
    )


@router.post("/mot-de-passe-oublie")
async def mot_de_passe_oublie(data: ForgotPasswordRequest):
    if not await verifier_email_existe(data.email):
        raise HTTPException(status_code=404, detail="Aucun compte associé à cet email")
    return {"status": "email_trouve"}


@router.post("/reinitialiser-mot-de-passe")
async def reinitialiser_mot_de_passe(data: ResetPasswordRequest):
    users = get_collection("users")
    utilisateur = await users.find_one({"email": data.email})
    if not utilisateur:
        raise HTTPException(status_code=404, detail="Aucun compte associé à cet email")

    await users.update_one(
        {"_id": utilisateur["_id"]},
        {"$set": {"mot_de_passe_hash": hasher_mot_de_passe(data.nouveau_mot_de_passe)}},
    )
    return {"status": "mot_de_passe_mis_a_jour"}