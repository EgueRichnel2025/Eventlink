from fastapi import APIRouter, HTTPException
from bson import ObjectId
from bson.errors import InvalidId
from datetime import datetime
from app.schemas.event_schema import (
    EventCreate, EventStatutUpdate, CommentaireCreate, EventOut, CommentaireOut
)
from app.database import get_collection
from app.services.fcm_service import envoyer_notification_groupe

router = APIRouter()


def _event_vers_out(event) -> EventOut:
    return EventOut(
        id=str(event["_id"]),
        groupe_id=event["groupe_id"],
        lien=event["lien"],
        description=event["description"],
        image_url=event.get("image_url"),
        ajoute_par=event["ajoute_par"],
        date_ajout=event["date_ajout"].isoformat(),
        statut_membres=event.get("statut_membres", {}),
        commentaires=[
            CommentaireOut(
                user_id=c["user_id"],
                texte=c["texte"],
                date=c["date"].isoformat(),
            )
            for c in event.get("commentaires", [])
        ],
    )


@router.post("", response_model=EventOut)
async def creer_event(event: EventCreate, groupe_id: str, user_id: str):
    events = get_collection("events")
    groupes = get_collection("groupes")
    users = get_collection("users")

    nouvel_event = {
        "groupe_id": groupe_id,
        "lien": event.lien,
        "description": event.description,
        "image_url": event.image_url,
        "ajoute_par": user_id,
        "date_ajout": datetime.utcnow(),
        "statut_membres": {},
        "commentaires": [],
    }
    resultat = await events.insert_one(nouvel_event)
    nouvel_event["_id"] = resultat.inserted_id

    try:
        groupe = await groupes.find_one({"_id": ObjectId(groupe_id)})
        if groupe:
            membres_ids = [ObjectId(m) for m in groupe.get("membres", []) if m != user_id]
            if membres_ids:
                tokens = []
                async for m in users.find({"_id": {"$in": membres_ids}}):
                    if m.get("fcm_token"):
                        tokens.append(m["fcm_token"])
                await envoyer_notification_groupe(
                    tokens, "Nouvel event ajouté", event.description[:100]
                )
    except InvalidId:
        pass

    return _event_vers_out(nouvel_event)


@router.get("", response_model=list[EventOut])
async def lister_events(groupe_id: str):
    events = get_collection("events")
    resultats = events.find({"groupe_id": groupe_id}).sort("date_ajout", -1)
    return [_event_vers_out(e) async for e in resultats]


@router.get("/{event_id}", response_model=EventOut)
async def get_event(event_id: str):
    events = get_collection("events")
    try:
        event = await events.find_one({"_id": ObjectId(event_id)})
    except InvalidId:
        raise HTTPException(status_code=400, detail="event_id invalide")

    if not event:
        raise HTTPException(status_code=404, detail="Event introuvable")
    return _event_vers_out(event)


@router.patch("/{event_id}/statut", response_model=EventOut)
async def changer_statut(event_id: str, data: EventStatutUpdate, user_id: str):
    events = get_collection("events")
    try:
        await events.update_one(
            {"_id": ObjectId(event_id)},
            {"$set": {f"statut_membres.{user_id}": data.nouveau_statut}},
        )
        event = await events.find_one({"_id": ObjectId(event_id)})
    except InvalidId:
        raise HTTPException(status_code=400, detail="event_id invalide")

    if not event:
        raise HTTPException(status_code=404, detail="Event introuvable")
    return _event_vers_out(event)


@router.post("/{event_id}/commentaires", response_model=EventOut)
async def ajouter_commentaire(event_id: str, commentaire: CommentaireCreate, user_id: str):
    events = get_collection("events")
    nouveau_commentaire = {
        "user_id": user_id,
        "texte": commentaire.texte,
        "date": datetime.utcnow(),
    }
    try:
        await events.update_one(
            {"_id": ObjectId(event_id)},
            {"$push": {"commentaires": nouveau_commentaire}},
        )
        event = await events.find_one({"_id": ObjectId(event_id)})
    except InvalidId:
        raise HTTPException(status_code=400, detail="event_id invalide")

    if not event:
        raise HTTPException(status_code=404, detail="Event introuvable")
    return _event_vers_out(event)