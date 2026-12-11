from pathlib import Path
from uuid import uuid4
from urllib.parse import urlsplit

from bson import ObjectId
from fastapi import (
    APIRouter,
    Depends,
    File,
    HTTPException,
    Query,
    Request,
    UploadFile,
    status,
)
from fastapi.responses import FileResponse, Response
from motor.motor_asyncio import AsyncIOMotorDatabase

from app.database.mongodb import get_database
from app.schemas.event_schemas import (
    ChangerStatutRequest,
    CommentairePublic,
    CommentaireRequest,
    CreerEventRequest,
    EventPublic,
    ModifierEventRequest,
    ReactionRequest,
)
from app.services import event_service, notification_service
from app.services.storage_service import (
    StorageNotConfigured,
    StorageRequestError,
    storage_service,
)
from app.utils.dependencies import get_current_user, get_current_user_id

router = APIRouter(tags=["Événements"])


BASE_DIR = Path(__file__).resolve().parent.parent.parent
EVENT_UPLOADS_DIR = BASE_DIR / "uploads" / "events"
MESSAGE_UPLOADS_DIR = BASE_DIR / "private_uploads" / "messages"
EVENT_UPLOADS_DIR.mkdir(parents=True, exist_ok=True)
MESSAGE_UPLOADS_DIR.mkdir(parents=True, exist_ok=True)

ALLOWED_IMAGE_TYPES = {
    "image/jpeg": ".jpg",
    "image/png": ".png",
    "image/webp": ".webp",
}

ALLOWED_IMAGE_EXTENSIONS = {
    ".jpg": ".jpg",
    ".jpeg": ".jpg",
    ".png": ".png",
    ".webp": ".webp",
}

MAX_IMAGE_SIZE = 10 * 1024 * 1024


async def _verifier_reference_image_publication(
    image_url: str, request: Request, owner_id: ObjectId
) -> str:
    """Valide qu'une image de publication a été téléversée par son auteur."""
    parsed = urlsplit(image_url)
    base = urlsplit(str(request.base_url))
    parts = Path(parsed.path).parts

    if (
        parsed.scheme != base.scheme
        or parsed.netloc != base.netloc
        or len(parts) != 5
        or parts[1:3] != ("events", "media")
        or parts[3] != str(owner_id)
        or Path(parts[4]).name != parts[4]
        or Path(parts[4]).suffix.lower() not in ALLOWED_IMAGE_EXTENSIONS
    ):
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST,
            "La référence de l'image de publication est invalide.",
        )

    return f"events/{owner_id}/{parts[4]}"


async def _supprimer_image_publication(event: dict) -> None:
    """Supprime l'image d'une publication du stockage distant ou local historique."""
    image_url = event.get("image_url")
    if not image_url:
        return

    path = urlsplit(image_url).path
    parts = Path(path).parts

    if (
        len(parts) == 5
        and parts[1:3] == ("events", "media")
        and Path(parts[4]).name == parts[4]
        and Path(parts[4]).suffix.lower() in ALLOWED_IMAGE_EXTENSIONS
    ):
        object_path = f"events/{parts[3]}/{parts[4]}"
        if storage_service.is_configured:
            try:
                await storage_service.delete(object_path)
            except StorageRequestError:
                import logging
                logging.getLogger(__name__).exception(
                    "Échec de suppression de l'image distante %s", object_path
                )
    elif len(parts) == 4 and parts[1:3] == ("uploads", "events"):
        legacy_file = EVENT_UPLOADS_DIR / parts[3]
        if legacy_file.is_file() and legacy_file.name == parts[3]:
            legacy_file.unlink(missing_ok=True)


async def _verifier_membre(
    db: AsyncIOMotorDatabase,
    group_id: ObjectId,
    user_id: ObjectId,
) -> dict:
    """Vérifie l'appartenance au groupe pour des identifiants passés en query/déduits d'un event.

    Utilisé partout où le group_id ne provient pas d'un paramètre de chemin nommé
    `group_id` (auquel cas `require_group_member` de dependencies.py suffit).
    """
    membership = await db.group_members.find_one(
        {
            "group_id": group_id,
            "user_id": user_id,
        }
    )

    if membership is None:
        raise HTTPException(
            status.HTTP_403_FORBIDDEN,
            "Vous n'êtes pas membre de ce groupe",
        )

    return membership


@router.post("/events/upload", response_model=dict)
async def uploader_image_event(
    request: Request,
    file: UploadFile = File(...),
    user: dict = Depends(get_current_user),
):
    """Envoie dans Supabase l'image jointe à une publication EventLink."""
    extension = ALLOWED_IMAGE_TYPES.get(file.content_type or "")
    if extension is None:
        extension = ALLOWED_IMAGE_EXTENSIONS.get(
            Path(file.filename or "").suffix.lower()
        )
    if extension is None:
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST,
            "Format d'image non supporté. Utilisez JPG, PNG ou WebP.",
        )

    contenu = await file.read(MAX_IMAGE_SIZE + 1)
    if not contenu:
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST,
            "Le fichier image est vide.",
        )
    if len(contenu) > MAX_IMAGE_SIZE:
        raise HTTPException(
            status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            "L'image ne doit pas dépasser 10 Mo.",
        )

    nom_fichier = f"{uuid4().hex}{extension}"
    content_type = next(
        mime for mime, suffix in ALLOWED_IMAGE_TYPES.items() if suffix == extension
    )
    object_path = f"events/{user['_id']}/{nom_fichier}"

    try:
        await storage_service.upload(object_path, contenu, content_type)
    except StorageNotConfigured as exc:
        raise HTTPException(
            status.HTTP_503_SERVICE_UNAVAILABLE,
            "Le stockage distant des images de publication n'est pas configuré.",
        ) from exc
    except StorageRequestError as exc:
        raise HTTPException(
            status.HTTP_502_BAD_GATEWAY,
            "Impossible d'envoyer l'image de la publication vers le stockage distant.",
        ) from exc

    image_url = (
        f"{str(request.base_url).rstrip('/')}/events/media/"
        f"{user['_id']}/{nom_fichier}"
    )
    return {
        "success": True,
        "image_url": image_url,
        "filename": nom_fichier,
    }


@router.get(
    "/events/media/{owner_id}/{filename}",
    response_class=Response,
)
async def telecharger_image_publication(
    owner_id: str,
    filename: str,
    request: Request,
    user: dict = Depends(get_current_user),
    db: AsyncIOMotorDatabase = Depends(get_database),
):
    """Délivre l'image d'une publication uniquement aux membres de son groupe."""
    try:
        owner_object_id = ObjectId(owner_id)
    except Exception as exc:
        raise HTTPException(
            status.HTTP_404_NOT_FOUND, "Image de publication introuvable."
        ) from exc

    if (
        Path(filename).name != filename
        or Path(filename).suffix.lower() not in ALLOWED_IMAGE_EXTENSIONS
    ):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Nom de fichier invalide.")

    image_url = (
        f"{str(request.base_url).rstrip('/')}/events/media/"
        f"{owner_object_id}/{filename}"
    )
    event = await db.events.find_one({"image_url": image_url})
    if event is None:
        raise HTTPException(
            status.HTTP_404_NOT_FOUND, "Image de publication introuvable."
        )

    await _verifier_membre(db, event["group_id"], user["_id"])

    try:
        contenu = await storage_service.download(
            f"events/{owner_object_id}/{filename}"
        )
    except StorageNotConfigured as exc:
        raise HTTPException(
            status.HTTP_503_SERVICE_UNAVAILABLE,
            "Le stockage distant des images de publication n'est pas configuré.",
        ) from exc
    except StorageRequestError as exc:
        raise HTTPException(
            status.HTTP_502_BAD_GATEWAY,
            "Impossible de récupérer l'image de la publication.",
        ) from exc

    if contenu is None:
        raise HTTPException(
            status.HTTP_404_NOT_FOUND, "Image de publication introuvable."
        )

    extension = Path(filename).suffix.lower()
    content_type = next(
        mime for mime, suffix in ALLOWED_IMAGE_TYPES.items()
        if suffix == ALLOWED_IMAGE_EXTENSIONS[extension]
    )
    return Response(
        content=contenu,
        media_type=content_type,
        headers={"Cache-Control": "private, no-store"},
    )


@router.post(
    "/events",
    response_model=EventPublic,
    status_code=status.HTTP_201_CREATED,
)
async def creer_event(
    payload: CreerEventRequest,
    request: Request,
    groupe_id: str = Query(..., alias="groupe_id"),
    user: dict = Depends(get_current_user),
    db: AsyncIOMotorDatabase = Depends(get_database),
):
    await _verifier_membre(
        db,
        ObjectId(groupe_id),
        user["_id"],
    )

    if payload.image_url:
        object_path = await _verifier_reference_image_publication(
            payload.image_url, request, user["_id"]
        )
        try:
            image_exists = await storage_service.download(object_path)
        except StorageRequestError as exc:
            raise HTTPException(
                status.HTTP_502_BAD_GATEWAY,
                "Impossible de vérifier l'image de la publication.",
            ) from exc
        if image_exists is None:
            raise HTTPException(
                status.HTTP_400_BAD_REQUEST,
                "L'image de la publication n'a pas été téléversée.",
            )

    event = await event_service.creer_event(
        db,
        group_id=ObjectId(groupe_id),
        auteur_id=user["_id"],
        lien=str(payload.lien),
        description=payload.description,
        image_url=payload.image_url,
        categorie=payload.categorie.value,
    )

    await notification_service.notifier_membres_groupe(
        db,
        group_id=ObjectId(groupe_id),
        exclure_user_id=user["_id"],
        type_notif="nouvel_evenement",
        titre="Nouvel événement",
        corps=f"{user['prenom']} a ajouté une nouvelle opportunité.",
        data={
            "event_id": str(event["_id"]),
            "group_id": groupe_id,
        },
    )

    return EventPublic.model_validate(event)


@router.get(
    "/events",
    response_model=list[EventPublic],
)
async def lister_events(
    groupe_id: str = Query(..., alias="groupe_id"),
    categorie: str | None = None,
    statut: str | None = None,
    q: str | None = None,
    user_id: str = Depends(get_current_user_id),
    db: AsyncIOMotorDatabase = Depends(get_database),
):
    await _verifier_membre(
        db,
        ObjectId(groupe_id),
        ObjectId(user_id),
    )

    events = await event_service.lister_events(
        db,
        ObjectId(groupe_id),
        ObjectId(user_id),
        categorie=categorie,
        statut=statut,
        recherche=q,
    )

    return [
        EventPublic.model_validate(e)
        for e in events
    ]


@router.get(
    "/events/{event_id}",
    response_model=EventPublic,
)
async def obtenir_event(
    event_id: str,
    user_id: str = Depends(get_current_user_id),
    db: AsyncIOMotorDatabase = Depends(get_database),
):
    event = await event_service.obtenir_event(
        db,
        ObjectId(event_id),
        ObjectId(user_id),
    )

    membership = await db.group_members.find_one(
        {
            "group_id": event["group_id"],
            "user_id": ObjectId(user_id),
        }
    )

    if membership is None:
        raise HTTPException(
            status.HTTP_403_FORBIDDEN,
            "Vous n'êtes pas membre de ce groupe",
        )

    return EventPublic.model_validate(event)


@router.put(
    "/events/{event_id}",
    response_model=dict,
)
async def modifier_event(
    event_id: str,
    payload: ModifierEventRequest,
    request: Request,
    user_id: str = Depends(get_current_user_id),
    db: AsyncIOMotorDatabase = Depends(get_database),
):
    event = await db.events.find_one(
        {"_id": ObjectId(event_id)}
    )

    if event is None:
        raise HTTPException(
            status.HTTP_404_NOT_FOUND,
            "Événement introuvable",
        )

    if str(event["auteur_id"]) != user_id:
        raise HTTPException(
            status.HTTP_403_FORBIDDEN,
            "Seul l'auteur peut modifier cet événement",
        )

    updates = payload.model_dump()

    if updates.get("image_url") is not None:
        object_path = await _verifier_reference_image_publication(
            updates["image_url"], request, ObjectId(user_id)
        )
        try:
            image_exists = await storage_service.download(object_path)
        except StorageRequestError as exc:
            raise HTTPException(
                status.HTTP_502_BAD_GATEWAY,
                "Impossible de vérifier la nouvelle image de la publication.",
            ) from exc
        if image_exists is None:
            raise HTTPException(
                status.HTTP_400_BAD_REQUEST,
                "La nouvelle image de la publication n'a pas été téléversée.",
            )

    if updates.get("lien") is not None:
        updates["lien"] = str(updates["lien"])

    if updates.get("categorie") is not None:
        updates["categorie"] = (
            updates["categorie"].value
            if hasattr(updates["categorie"], "value")
            else updates["categorie"]
        )

    ancienne_image = event.get("image_url")
    await event_service.modifier_event(
        db,
        ObjectId(event_id),
        updates,
    )
    if (
        updates.get("image_url") is not None
        and ancienne_image
        and ancienne_image != updates["image_url"]
    ):
        await _supprimer_image_publication({"image_url": ancienne_image})

    return {"success": True}


@router.delete(
    "/events/{event_id}",
    response_model=dict,
)
async def supprimer_event(
    event_id: str,
    raison: str | None = None,
    user_id: str = Depends(get_current_user_id),
    db: AsyncIOMotorDatabase = Depends(get_database),
):
    event = await db.events.find_one(
        {"_id": ObjectId(event_id)}
    )

    if event is None:
        raise HTTPException(
            status.HTTP_404_NOT_FOUND,
            "Événement introuvable",
        )

    membership = await db.group_members.find_one(
        {
            "group_id": event["group_id"],
            "user_id": ObjectId(user_id),
        }
    )

    est_auteur = str(event["auteur_id"]) == user_id

    est_admin = (
        membership is not None
        and membership["role"] in ("owner", "admin")
    )

    # L'auteur peut supprimer son propre événement sans raison.
    if est_auteur:
        await _supprimer_image_publication(event)
        await event_service.supprimer_event(
            db,
            ObjectId(event_id),
        )

        return {"success": True}

    # Un administrateur ou le propriétaire peut supprimer
    # l'événement d'un autre membre, mais une raison est obligatoire.
    if not est_admin:
        raise HTTPException(
            status.HTTP_403_FORBIDDEN,
            "Action non autorisée",
        )

    raison = raison.strip() if raison else ""

    if not raison:
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST,
            "Une raison est obligatoire pour supprimer l'événement d'un autre membre",
        )

    if len(raison) > 500:
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST,
            "La raison ne peut pas dépasser 500 caractères",
        )

    supprimeur = await db.users.find_one(
        {"_id": ObjectId(user_id)}
    )

    if supprimeur is None:
        raise HTTPException(
            status.HTTP_404_NOT_FOUND,
            "Utilisateur introuvable",
        )

    supprimeur_nom = (
        f"{supprimeur.get('prenom', '')} "
        f"{supprimeur.get('nom', '')}"
    ).strip()

    if not supprimeur_nom:
        supprimeur_nom = "Un administrateur"

    role = membership["role"]

    # La notification est enregistrée avant la suppression
    # afin que l'auteur conserve l'information même sans Firebase.
    await notification_service.notifier_suppression_evenement(
        db=db,
        auteur_id=event["auteur_id"],
        event_id=ObjectId(event_id),
        group_id=event["group_id"],
        supprimeur_nom=supprimeur_nom,
        supprimeur_role=role,
        raison=raison,
    )

    await _supprimer_image_publication(event)
    await event_service.supprimer_event(
        db,
        ObjectId(event_id),
    )

    return {"success": True}


@router.patch(
    "/events/{event_id}/statut",
    response_model=dict,
)
async def changer_statut(
    event_id: str,
    payload: ChangerStatutRequest,
    user_id: str = Depends(get_current_user_id),
    db: AsyncIOMotorDatabase = Depends(get_database),
):
    event = await db.events.find_one(
        {"_id": ObjectId(event_id)}
    )

    if event is None:
        raise HTTPException(
            status.HTTP_404_NOT_FOUND,
            "Événement introuvable",
        )

    membership = await db.group_members.find_one(
        {
            "group_id": event["group_id"],
            "user_id": ObjectId(user_id),
        }
    )

    if membership is None:
        raise HTTPException(
            status.HTTP_403_FORBIDDEN,
            "Vous n'êtes pas membre de ce groupe",
        )

    await event_service.changer_statut(
        db,
        ObjectId(event_id),
        ObjectId(user_id),
        payload.statut.value,
    )

    return {"success": True}


@router.post(
    "/events/{event_id}/reactions",
    response_model=dict,
)
async def add_reaction(
    event_id: str,
    payload: ReactionRequest,
    user: dict = Depends(get_current_user),
    db: AsyncIOMotorDatabase = Depends(get_database),
):
    """Ajoute, modifie ou supprime la réaction d'un utilisateur."""

    event_object_id = ObjectId(event_id)
    user_object_id = ObjectId(user["_id"])
    reaction_type = payload.type.strip()

    if not reaction_type:
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST,
            "Le type de réaction ne peut pas être vide",
        )

    event = await event_service.obtenir_event(
        db,
        event_object_id,
        user_object_id,
    )

    if event is None:
        raise HTTPException(
            status.HTTP_404_NOT_FOUND,
            "Événement introuvable",
        )

    existing_reaction = await db.event_reactions.find_one(
        {
            "event_id": event_object_id,
            "user_id": user_object_id,
        }
    )

    if existing_reaction is None:
        await db.event_reactions.insert_one(
            {
                "event_id": event_object_id,
                "user_id": user_object_id,
                "reaction_type": reaction_type,
            }
        )

    elif existing_reaction["reaction_type"] == reaction_type:
        await db.event_reactions.delete_one(
            {
                "_id": existing_reaction["_id"],
            }
        )

    else:
        await db.event_reactions.update_one(
            {
                "_id": existing_reaction["_id"],
            },
            {
                "$set": {
                    "reaction_type": reaction_type,
                }
            },
        )

    updated_event = await event_service.obtenir_event(
        db,
        event_object_id,
        user_object_id,
    )

    return EventPublic.model_validate(
        updated_event
    ).model_dump()


@router.post(
    "/events/{event_id}/views",
    response_model=dict,
)
async def increment_views(
    event_id: str,
    user_id: str = Depends(get_current_user_id),
    db: AsyncIOMotorDatabase = Depends(get_database),
):
    """Incrémente le nombre de vues d'un événement."""

    event = await db.events.find_one(
        {"_id": ObjectId(event_id)}
    )

    if event is None:
        raise HTTPException(
            status.HTTP_404_NOT_FOUND,
            "Événement introuvable",
        )

    membership = await db.group_members.find_one(
        {
            "group_id": event["group_id"],
            "user_id": ObjectId(user_id),
        }
    )

    if membership is None:
        raise HTTPException(
            status.HTTP_403_FORBIDDEN,
            "Vous n'êtes pas membre de ce groupe",
        )

    await db.events.update_one(
        {"_id": ObjectId(event_id)},
        {"$inc": {"vues": 1}},
    )

    updated_event = await event_service.obtenir_event(
        db,
        ObjectId(event_id),
        ObjectId(user_id),
    )

    return EventPublic.model_validate(
        updated_event
    ).model_dump()


@router.post(
    "/events/{event_id}/commentaires/upload",
    response_model=dict,
)
async def uploader_photo_commentaire(
    event_id: str,
    request: Request,
    file: UploadFile = File(...),
    user: dict = Depends(get_current_user),
    db: AsyncIOMotorDatabase = Depends(get_database),
):
    """Stocke une photo hors MongoDB et retourne sa référence partageable."""
    event = await db.events.find_one({"_id": ObjectId(event_id)})
    if event is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Événement introuvable")

    await _verifier_membre(db, event["group_id"], user["_id"])

    extension = ALLOWED_IMAGE_TYPES.get(file.content_type or "")
    if extension is None:
        extension_fallback = ALLOWED_IMAGE_EXTENSIONS.get(
            Path(file.filename or "").suffix.lower()
        )
        if extension_fallback is None:
            raise HTTPException(
                status.HTTP_400_BAD_REQUEST,
                "Format non supporté. Utilisez JPG, PNG ou WebP.",
            )
        extension = extension_fallback

    contenu = await file.read(MAX_IMAGE_SIZE + 1)
    if not contenu:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "La photo est vide.")
    if len(contenu) > MAX_IMAGE_SIZE:
        raise HTTPException(
            status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            "La photo ne doit pas dépasser 10 Mo.",
        )

    dossier_evenement = MESSAGE_UPLOADS_DIR / str(event["_id"])
    dossier_evenement.mkdir(parents=True, exist_ok=True)
    nom_fichier = f"{uuid4().hex}{extension}"
    chemin_fichier = dossier_evenement / nom_fichier
    try:
        chemin_fichier.write_bytes(contenu)
    except OSError as exc:
        raise HTTPException(
            status.HTTP_500_INTERNAL_SERVER_ERROR,
            "Impossible d'enregistrer la photo.",
        ) from exc

    image_url = (
        f"{str(request.base_url).rstrip('/')}/events/{event['_id']}"
        f"/commentaires/media/{nom_fichier}"
    )
    content_type = next(
        mime for mime, suffix in ALLOWED_IMAGE_TYPES.items() if suffix == extension
    )

    return {
        "success": True,
        "media_url": image_url,
        "filename": nom_fichier,
        "content_type": content_type,
        "size_bytes": len(contenu),
    }


@router.get(
    "/events/{event_id}/commentaires/media/{filename}",
    response_class=FileResponse,
)
async def telecharger_photo_commentaire(
    event_id: str,
    filename: str,
    user: dict = Depends(get_current_user),
    db: AsyncIOMotorDatabase = Depends(get_database),
):
    """Délivre une photo uniquement aux membres du groupe de l'événement."""
    event = await db.events.find_one({"_id": ObjectId(event_id)})
    if event is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Événement introuvable")

    await _verifier_membre(db, event["group_id"], user["_id"])

    if Path(filename).name != filename or Path(filename).suffix.lower() not in ALLOWED_IMAGE_EXTENSIONS:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Nom de fichier invalide.")

    chemin_media = MESSAGE_UPLOADS_DIR / str(event["_id"]) / filename
    if not chemin_media.is_file():
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Photo introuvable.")

    content_type = next(
        mime for mime, suffix in ALLOWED_IMAGE_TYPES.items()
        if suffix == ALLOWED_IMAGE_EXTENSIONS[Path(filename).suffix.lower()]
    )
    return FileResponse(
        chemin_media,
        media_type=content_type,
        filename=filename,
        headers={"Cache-Control": "private, no-store"},
    )


@router.get(
    "/events/{event_id}/commentaires",
    response_model=list[CommentairePublic],
)
async def lister_commentaires(
    event_id: str,
    user_id: str = Depends(get_current_user_id),
    db: AsyncIOMotorDatabase = Depends(get_database),
):
    event = await db.events.find_one(
        {"_id": ObjectId(event_id)}
    )

    if event is None:
        raise HTTPException(
            status.HTTP_404_NOT_FOUND,
            "Événement introuvable",
        )

    membership = await db.group_members.find_one(
        {
            "group_id": event["group_id"],
            "user_id": ObjectId(user_id),
        }
    )

    if membership is None:
        raise HTTPException(
            status.HTTP_403_FORBIDDEN,
            "Vous n'êtes pas membre de ce groupe",
        )

    commentaires = await event_service.lister_commentaires(
        db,
        ObjectId(event_id),
        ObjectId(user_id),
    )

    return [
        CommentairePublic.model_validate(c)
        for c in commentaires
    ]


@router.post(
    "/events/{event_id}/commentaires",
    response_model=CommentairePublic,
    status_code=status.HTTP_201_CREATED,
)
async def ajouter_commentaire(
    event_id: str,
    payload: CommentaireRequest,
    request: Request,
    user: dict = Depends(get_current_user),
    db: AsyncIOMotorDatabase = Depends(get_database),
):
    event = await db.events.find_one(
        {"_id": ObjectId(event_id)}
    )

    if event is None:
        raise HTTPException(
            status.HTTP_404_NOT_FOUND,
            "Événement introuvable",
        )

    membership = await db.group_members.find_one(
        {
            "group_id": event["group_id"],
            "user_id": user["_id"],
        }
    )

    if membership is None:
        raise HTTPException(
            status.HTTP_403_FORBIDDEN,
            "Vous n'êtes pas membre de ce groupe",
        )

    if payload.image_url:
        prefix = (
            f"{str(request.base_url).rstrip('/')}/events/{event['_id']}"
            "/commentaires/media/"
        )
        parsed_url = urlsplit(payload.image_url)
        nom_fichier = Path(parsed_url.path).name
        chemin_media = MESSAGE_UPLOADS_DIR / str(event["_id"]) / nom_fichier
        if (
            not payload.image_url.startswith(prefix)
            or parsed_url.path != (
                f"/events/{event['_id']}/commentaires/media/{nom_fichier}"
            )
            or not nom_fichier
            or not chemin_media.is_file()
        ):
            raise HTTPException(
                status.HTTP_400_BAD_REQUEST,
                "La référence de photo est invalide ou n'a pas été téléversée.",
            )
        taille_reelle = chemin_media.stat().st_size
        if taille_reelle != payload.image_size_bytes:
            raise HTTPException(
                status.HTTP_400_BAD_REQUEST,
                "Les métadonnées de la photo ne correspondent pas au fichier.",
            )


    mentions_utilisateurs = list(
        dict.fromkeys(
            mention.user_id
            for mention in payload.mentions
            if mention.mention_type == "user" and mention.user_id is not None
        )
    )

    mentions_all = any(
        mention.mention_type == "all"
        for mention in payload.mentions
    )

    if mentions_utilisateurs:
        membres_mentionnes = await db.group_members.count_documents(
            {
                "group_id": event["group_id"],
                "user_id": {"$in": mentions_utilisateurs},
            }
        )

        if membres_mentionnes != len(mentions_utilisateurs):
            raise HTTPException(
                status.HTTP_400_BAD_REQUEST,
                "Un utilisateur mentionné n'est pas membre du groupe",
            )

    mentions = [
        {
            "mention_type": "all",
        }
    ] if mentions_all else []

    mentions.extend(
        {
            "mention_type": "user",
            "user_id": mention_user_id,
        }
        for mention_user_id in mentions_utilisateurs
    )

    commentaire = await event_service.ajouter_commentaire(
        db,
        ObjectId(event_id),
        user["_id"],
        payload.texte,
        payload.parent_comment_id,
        mentions,
        image_url=payload.image_url,
        image_content_type=payload.image_content_type,
        image_size_bytes=payload.image_size_bytes,
    )

    await notification_service.notifier_membres_groupe(
        db,
        group_id=event["group_id"],
        exclure_user_id=user["_id"],
        type_notif="nouveau_commentaire",
        titre="Nouveau commentaire",
        corps=f"{user['prenom']} a commenté un événement.",
        data={
            "event_id": event_id,
            "group_id": str(event["group_id"]),
        },
    )


    await notification_service.notifier_mentions_commentaire(
        db,
        group_id=event["group_id"],
        auteur_id=user["_id"],
        event_id=ObjectId(event_id),
        comment_id=commentaire["_id"],
        mentions=mentions,
    )

    return CommentairePublic.model_validate(commentaire)


@router.put(
    "/events/{event_id}/commentaires/{comment_id}",
    response_model=CommentairePublic,
)
async def modifier_commentaire(
    event_id: str,
    comment_id: str,
    payload: CommentaireRequest,
    user: dict = Depends(get_current_user),
    db: AsyncIOMotorDatabase = Depends(get_database),
):
    event = await db.events.find_one(
        {"_id": ObjectId(event_id)}
    )

    if event is None:
        raise HTTPException(
            status.HTTP_404_NOT_FOUND,
            "Événement introuvable",
        )

    membership = await db.group_members.find_one(
        {
            "group_id": event["group_id"],
            "user_id": user["_id"],
        }
    )

    if membership is None:
        raise HTTPException(
            status.HTTP_403_FORBIDDEN,
            "Vous n'êtes pas membre de ce groupe",
        )

    commentaire = await db.comments.find_one(
        {
            "_id": ObjectId(comment_id),
            "event_id": ObjectId(event_id),
        }
    )

    if commentaire is None:
        raise HTTPException(
            status.HTTP_404_NOT_FOUND,
            "Commentaire introuvable",
        )

    if commentaire["user_id"] != user["_id"]:
        raise HTTPException(
            status.HTTP_403_FORBIDDEN,
            "Seul l'auteur peut modifier ce commentaire",
        )

    commentaire = await event_service.modifier_commentaire(
        db,
        ObjectId(event_id),
        ObjectId(comment_id),
        user["_id"],
        payload.texte,
    )

    return CommentairePublic.model_validate(commentaire)


@router.delete(
    "/events/{event_id}/commentaires/{comment_id}",
    response_model=dict,
)
async def supprimer_commentaire(
    event_id: str,
    comment_id: str,
    user: dict = Depends(get_current_user),
    db: AsyncIOMotorDatabase = Depends(get_database),
):
    event = await db.events.find_one(
        {"_id": ObjectId(event_id)}
    )

    if event is None:
        raise HTTPException(
            status.HTTP_404_NOT_FOUND,
            "Événement introuvable",
        )

    membership = await db.group_members.find_one(
        {
            "group_id": event["group_id"],
            "user_id": user["_id"],
        }
    )

    if membership is None:
        raise HTTPException(
            status.HTTP_403_FORBIDDEN,
            "Vous n'êtes pas membre de ce groupe",
        )

    commentaire = await db.comments.find_one(
        {
            "_id": ObjectId(comment_id),
            "event_id": ObjectId(event_id),
        }
    )

    if commentaire is None:
        raise HTTPException(
            status.HTTP_404_NOT_FOUND,
            "Commentaire introuvable",
        )

    est_auteur = commentaire["user_id"] == user["_id"]
    est_admin = membership["role"] in ("admin", "owner")

    if not (est_auteur or est_admin):
        raise HTTPException(
            status.HTTP_403_FORBIDDEN,
            "Action non autorisée",
        )

    await event_service.supprimer_commentaire(
        db,
        ObjectId(event_id),
        ObjectId(comment_id),
    )

    image_url = commentaire.get("image_url")
    if image_url:
        morceaux = Path(urlsplit(image_url).path).parts
        if len(morceaux) >= 5 and morceaux[-2] == "media":
            media_event_id = morceaux[-4]
            nom_fichier = morceaux[-1]
            if media_event_id == event_id and len(nom_fichier) <= 48:
                chemin_media = MESSAGE_UPLOADS_DIR / media_event_id / nom_fichier
                if chemin_media.is_file():
                    chemin_media.unlink(missing_ok=True)
                    try:
                        chemin_media.parent.rmdir()
                    except OSError:
                        pass


    return {"success": True}


@router.post(
    "/events/{event_id}/commentaires/{comment_id}/epingle",
    response_model=CommentairePublic,
)
async def toggle_comment_epingle(
    event_id: str,
    comment_id: str,
    user: dict = Depends(get_current_user),
    db: AsyncIOMotorDatabase = Depends(get_database),
):
    event = await db.events.find_one(
        {"_id": ObjectId(event_id)}
    )

    if event is None:
        raise HTTPException(
            status.HTTP_404_NOT_FOUND,
            "Événement introuvable",
        )

    membership = await db.group_members.find_one(
        {
            "group_id": event["group_id"],
            "user_id": user["_id"],
        }
    )

    if membership is None:
        raise HTTPException(
            status.HTTP_403_FORBIDDEN,
            "Vous n'êtes pas membre de ce groupe",
        )

    est_admin = membership["role"] in ("admin", "owner")

    if not est_admin:
        raise HTTPException(
            status.HTTP_403_FORBIDDEN,
            "Seuls les administrateurs ou le propriétaire peuvent épingler un commentaire",
        )

    commentaire = await event_service.toggle_comment_epingle(
        db,
        ObjectId(event_id),
        ObjectId(comment_id),
    )

    return CommentairePublic.model_validate(commentaire)


@router.post(
    "/events/{event_id}/commentaires/{comment_id}/reactions",
    response_model=CommentairePublic,
)
async def toggle_comment_reaction(
    event_id: str,
    comment_id: str,
    payload: ReactionRequest,
    user: dict = Depends(get_current_user),
    db: AsyncIOMotorDatabase = Depends(get_database),
):
    event = await db.events.find_one(
        {"_id": ObjectId(event_id)}
    )

    if event is None:
        raise HTTPException(
            status.HTTP_404_NOT_FOUND,
            "Événement introuvable",
        )

    membership = await db.group_members.find_one(
        {
            "group_id": event["group_id"],
            "user_id": user["_id"],
        }
    )

    if membership is None:
        raise HTTPException(
            status.HTTP_403_FORBIDDEN,
            "Vous n'êtes pas membre de ce groupe",
        )

    commentaire = await event_service.toggle_comment_reaction(
        db,
        ObjectId(event_id),
        ObjectId(comment_id),
        user["_id"],
        payload.type,
    )

    return CommentairePublic.model_validate(commentaire)
