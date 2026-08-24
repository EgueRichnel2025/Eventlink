from fastapi import APIRouter, HTTPException
from bson import ObjectId
from bson.errors import InvalidId
from app.schemas.groupe_schema import GroupeCreate, GroupeJoin, GroupeOut
from app.database import get_collection
from app.utils.security import generer_code_invitation

router = APIRouter()


@router.post("/creer", response_model=GroupeOut)
async def creer_groupe(groupe: GroupeCreate, user_id: str):
    groupes = get_collection("groupes")
    users = get_collection("users")
    code = generer_code_invitation()

    nouveau_groupe = {
        "nom": groupe.nom,
        "code_invitation": code,
        "membres": [user_id],
    }
    resultat = await groupes.insert_one(nouveau_groupe)
    groupe_id = str(resultat.inserted_id)

    try:
        await users.update_one(
            {"_id": ObjectId(user_id)},
            {"$set": {"groupe_id": groupe_id}},
        )
    except InvalidId:
        raise HTTPException(status_code=400, detail="user_id invalide")

    return GroupeOut(
        id=groupe_id,
        nom=groupe.nom,
        code_invitation=code,
        membres=[user_id],
    )


@router.post("/rejoindre", response_model=GroupeOut)
async def rejoindre_groupe(data: GroupeJoin):
    groupes = get_collection("groupes")
    users = get_collection("users")

    groupe = await groupes.find_one({"code_invitation": data.code_invitation.upper()})
    if not groupe:
        raise HTTPException(status_code=404, detail="Code d'invitation invalide")

    groupe_id = str(groupe["_id"])
    membres = groupe.get("membres", [])

    if data.user_id not in membres:
        await groupes.update_one(
            {"_id": groupe["_id"]},
            {"$push": {"membres": data.user_id}},
        )
        membres.append(data.user_id)

    try:
        await users.update_one(
            {"_id": ObjectId(data.user_id)},
            {"$set": {"groupe_id": groupe_id}},
        )
    except InvalidId:
        raise HTTPException(status_code=400, detail="user_id invalide")

    return GroupeOut(
        id=groupe_id,
        nom=groupe["nom"],
        code_invitation=groupe["code_invitation"],
        membres=membres,
    )


@router.get("/{groupe_id}", response_model=GroupeOut)
async def get_groupe(groupe_id: str):
    groupes = get_collection("groupes")
    try:
        groupe = await groupes.find_one({"_id": ObjectId(groupe_id)})
    except InvalidId:
        raise HTTPException(status_code=400, detail="groupe_id invalide")

    if not groupe:
        raise HTTPException(status_code=404, detail="Groupe introuvable")

    return GroupeOut(
        id=str(groupe["_id"]),
        nom=groupe["nom"],
        code_invitation=groupe["code_invitation"],
        membres=groupe.get("membres", []),
    )