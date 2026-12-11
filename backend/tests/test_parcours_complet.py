"""
Test d'intégration couvrant le parcours principal décrit dans le cahier des
charges : profil -> création de groupe -> plusieurs groupes -> événement ->
statut personnel -> commentaire.

Utilise mongomock-motor pour simuler MongoDB sans base réelle.
"""

import asyncio
from pathlib import Path
from datetime import datetime, timedelta, timezone

import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from mongomock_motor import AsyncMongoMockClient

from app.database import mongodb as mongodb_module
from app.utils.security import decode_token


@pytest_asyncio.fixture
async def client():
    # Remplace la connexion Mongo réelle par un mock en mémoire.
    mongodb_module.mongodb.client = AsyncMongoMockClient()
    mongodb_module.mongodb.db = mongodb_module.mongodb.client["eventlink_test"]

    from app.main import app  # importé après le patch pour capturer le mock

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as ac:
        yield ac


@pytest.mark.asyncio
async def test_parcours_complet(client: AsyncClient):
    # 1. Création du profil (première utilisation)
    resp = await client.post("/auth/profil", json={
        "prenom": "Richnel",
        "nom": "EGUE",
        "email": "richnel.test@example.com",
        "password": "TestPassword123",
    })
    assert resp.status_code == 201
    data = resp.json()
    token = data["access_token"]
    headers = {"Authorization": f"Bearer {token}"}

    # 2. Pas encore de groupe
    resp = await client.get("/groupes/mes-groupes", headers=headers)
    assert resp.status_code == 200
    assert resp.json() == []

    # 3. Création d'un premier groupe
    resp = await client.post("/groupes/creer", json={"nom": "Groupe INSPEI"}, headers=headers)
    assert resp.status_code == 201
    groupe_inspei = resp.json()
    assert groupe_inspei["nombre_membres"] == 1
    code_invitation = groupe_inspei["code_invitation"]
    assert len(code_invitation) == 6

    # 4. Création d'un second groupe -> l'utilisateur doit avoir 2 groupes
    resp = await client.post("/groupes/creer", json={"nom": "Groupe Aventure"}, headers=headers)
    assert resp.status_code == 201

    resp = await client.get("/groupes/mes-groupes", headers=headers)
    noms = sorted(g["nom"] for g in resp.json())
    assert noms == ["Groupe Aventure", "Groupe INSPEI"]

    # 5. Un second utilisateur rejoint le groupe INSPEI via le code
    resp = await client.post("/auth/profil", json={
        "prenom": "Alice",
        "nom": "K.",
        "email": "alice.test@example.com",
        "password": "TestPassword123",
    })
    token_alice = resp.json()["access_token"]
    headers_alice = {"Authorization": f"Bearer {token_alice}"}

    resp = await client.post(
        "/groupes/rejoindre", json={"code_invitation": code_invitation}, headers=headers_alice
    )
    assert resp.status_code == 200
    assert resp.json()["nombre_membres"] == 2

    # 6. Alice ne doit voir QUE le groupe INSPEI (pas Aventure)
    resp = await client.get("/groupes/mes-groupes", headers=headers_alice)
    noms_alice = [g["nom"] for g in resp.json()]
    assert noms_alice == ["Groupe INSPEI"]

    group_id = groupe_inspei["_id"]

    # 7. Création d'un événement par Richnel dans Groupe INSPEI
    resp = await client.post(
        f"/events?groupe_id={group_id}",
        json={
            "lien": "https://example.com/hackathon",
            "description": "Hackathon IA à ne pas manquer",
            "categorie": "hackathon",
        },
        headers=headers,
    )
    assert resp.status_code == 201
    event = resp.json()
    event_id = event["_id"]
    assert event["auteur"]["prenom"] == "Richnel"
    assert event["mon_statut"] is None

    # 8. Statut personnel : Richnel -> inscrit, Alice -> à voir (indépendants)
    resp = await client.patch(f"/events/{event_id}/statut", json={"statut": "inscrit"}, headers=headers)
    assert resp.status_code == 200

    resp = await client.patch(f"/events/{event_id}/statut", json={"statut": "a_voir"}, headers=headers_alice)
    assert resp.status_code == 200

    resp = await client.get(f"/events/{event_id}", headers=headers)
    assert resp.json()["mon_statut"] == "inscrit"

    resp = await client.get(f"/events/{event_id}", headers=headers_alice)
    assert resp.json()["mon_statut"] == "a_voir"

    # 9. Commentaire d'Alice
    resp = await client.post(
        f"/events/{event_id}/commentaires", json={"texte": "Ça a l'air génial !"}, headers=headers_alice
    )
    assert resp.status_code == 201
    assert resp.json()["prenom"] == "Alice"

    resp = await client.get(f"/events/{event_id}/commentaires", headers=headers)
    assert len(resp.json()) == 1

    # 10. Alice ne peut pas accéder au groupe "Aventure" auquel elle n'appartient pas
    resp = await client.get(f"/groupes/mes-groupes", headers=headers_alice)
    aventure_id = None
    resp2 = await client.get("/groupes/mes-groupes", headers=headers)
    for g in resp2.json():
        if g["nom"] == "Groupe Aventure":
            aventure_id = g["_id"]
    resp = await client.get(f"/events?groupe_id={aventure_id}", headers=headers_alice)
    assert resp.status_code == 403

@pytest.mark.asyncio
async def test_refresh_token_revoque_est_refuse(client: AsyncClient):
    response = await client.post("/auth/profil", json={
        "prenom": "Test",
        "nom": "Refresh",
        "email": "refresh.revoked@example.com",
        "password": "TestPassword123",
    })
    assert response.status_code == 201
    refresh_token = response.json()["refresh_token"]
    refresh_exp = datetime.fromtimestamp(
        decode_token(refresh_token)["exp"],
        tz=timezone.utc,
    )
    assert refresh_exp - datetime.now(timezone.utc) > timedelta(days=364)

    db = mongodb_module.mongodb.db
    session = await db.refresh_tokens.find_one({})
    assert session is not None

    # La session est utilisable avant révocation.
    valid_response = await client.post(
        "/auth/refresh",
        json={"refresh_token": refresh_token},
    )
    assert valid_response.status_code == 200
    assert valid_response.json().get("access_token")

    await db.refresh_tokens.update_one(
        {"_id": session["_id"]},
        {"$set": {"revoked": True}},
    )

    revoked_response = await client.post(
        "/auth/refresh",
        json={"refresh_token": refresh_token},
    )
    assert revoked_response.status_code == 401


@pytest.mark.asyncio
async def test_refresh_token_expire_en_base_est_refuse(client: AsyncClient):
    response = await client.post("/auth/profil", json={
        "prenom": "Test",
        "nom": "Expired",
        "email": "refresh.expired@example.com",
        "password": "TestPassword123",
    })
    assert response.status_code == 201
    refresh_token = response.json()["refresh_token"]

    db = mongodb_module.mongodb.db
    session = await db.refresh_tokens.find_one({})
    assert session is not None

    await db.refresh_tokens.update_one(
        {"_id": session["_id"]},
        {
            "$set": {
                "expires_at": datetime.now(timezone.utc) - timedelta(minutes=1),
            }
        },
    )

    expired_response = await client.post(
        "/auth/refresh",
        json={"refresh_token": refresh_token},
    )
    assert expired_response.status_code == 401


@pytest.mark.asyncio
async def test_photo_commentaire_stockee_hors_mongodb(client: AsyncClient):
    """Les photos envoyées dans la discussion restent hors de MongoDB."""
    from app.routes.event_routes import MESSAGE_UPLOADS_DIR

    profile = await client.post(
        "/auth/profil",
        json={
            "prenom": "Photo",
            "nom": "Tester",
            "email": "photo.message@example.com",
            "password": "TestPassword123",
        },
    )
    assert profile.status_code == 201
    headers = {"Authorization": f"Bearer {profile.json()['access_token']}"}

    group = await client.post(
        "/groupes/creer",
        json={"nom": "Groupe Photos"},
        headers=headers,
    )
    assert group.status_code == 201

    event = await client.post(
        f"/events?groupe_id={group.json()['_id']}",
        json={
            "lien": "https://example.com/photo-thread",
            "description": "Conversation avec photo",
            "categorie": "autre",
        },
        headers=headers,
    )
    assert event.status_code == 201
    event_id = event.json()["_id"]

    photo_bytes = b"\xff\xd8\xffeventlink-test-photo\xff\xd9"
    upload = await client.post(
        f"/events/{event_id}/commentaires/upload",
        headers=headers,
        files={"file": ("photo.jpg", photo_bytes, "image/jpeg")},
    )
    assert upload.status_code == 200
    uploaded = upload.json()
    assert uploaded["success"] is True
    assert uploaded["size_bytes"] == len(photo_bytes)

    from urllib.parse import urlsplit
    filename = Path(urlsplit(uploaded["media_url"]).path).name
    media_file = MESSAGE_UPLOADS_DIR / event_id / filename
    assert media_file.read_bytes() == photo_bytes

    download_path = f"/events/{event_id}/commentaires/media/{filename}"
    protected_download = await client.get(download_path)
    assert protected_download.status_code == 401
    authorized_download = await client.get(download_path, headers=headers)
    assert authorized_download.status_code == 200
    assert authorized_download.content == photo_bytes

    outsider = await client.post(
        "/auth/profil",
        json={
            "prenom": "Hors",
            "nom": "Groupe",
            "email": "photo.outsider@example.com",
            "password": "TestPassword123",
        },
    )
    assert outsider.status_code == 201
    outsider_headers = {
        "Authorization": f"Bearer {outsider.json()['access_token']}"
    }
    denied_download = await client.get(download_path, headers=outsider_headers)
    assert denied_download.status_code == 403

    empty_message = await client.post(
        f"/events/{event_id}/commentaires",
        headers=headers,
        json={"texte": ""},
    )
    assert empty_message.status_code == 422

    message = await client.post(
        f"/events/{event_id}/commentaires",
        headers=headers,
        json={
            "texte": "",
            "image_url": uploaded["media_url"],
            "image_content_type": uploaded["content_type"],
            "image_size_bytes": uploaded["size_bytes"],
        },
    )
    assert message.status_code == 201
    assert message.json()["image_url"] == uploaded["media_url"]

    stored = await mongodb_module.mongodb.db.comments.find_one(
        {"image_url": uploaded["media_url"]}
    )
    assert stored is not None
    assert stored["image_size_bytes"] == len(photo_bytes)
    assert "image_bytes" not in stored

    deleted = await client.delete(
        f"/events/{event_id}/commentaires/{message.json()['_id']}",
        headers=headers,
    )
    assert deleted.status_code == 200
    assert not media_file.exists()
    removed_download = await client.get(download_path, headers=headers)
    assert removed_download.status_code == 404


@pytest.mark.asyncio
async def test_image_publication_stockee_dans_supabase_et_protegee(
    client: AsyncClient, monkeypatch: pytest.MonkeyPatch
):
    """L'image jointe à un post est partagée via le bucket privé Supabase."""
    from urllib.parse import urlsplit

    from app.config.settings import settings
    from app.routes import event_routes

    objets_distants: dict[str, tuple[bytes, str]] = {}

    async def faux_upload(chemin: str, contenu: bytes, content_type: str) -> None:
        objets_distants[chemin] = (contenu, content_type)

    async def faux_telechargement(chemin: str) -> bytes | None:
        objet = objets_distants.get(chemin)
        return objet[0] if objet else None

    async def fausse_suppression(chemin: str) -> None:
        objets_distants.pop(chemin, None)

    monkeypatch.setattr(settings, "SUPABASE_URL", "https://storage.example.test")
    monkeypatch.setattr(settings, "SUPABASE_SECRET_KEY", "test-secret-not-real")
    monkeypatch.setattr(event_routes.storage_service, "upload", faux_upload)
    monkeypatch.setattr(event_routes.storage_service, "download", faux_telechargement)
    monkeypatch.setattr(event_routes.storage_service, "delete", fausse_suppression)

    profile = await client.post(
        "/auth/profil",
        json={
            "prenom": "Auteur",
            "nom": "Post",
            "email": "post.author@example.com",
            "password": "TestPassword123",
        },
    )
    assert profile.status_code == 201
    headers = {"Authorization": f"Bearer {profile.json()['access_token']}"}
    auteur = await mongodb_module.mongodb.db.users.find_one(
        {"email": "post.author@example.com"}
    )
    user_id = str(auteur["_id"])

    group = await client.post(
        "/groupes/creer", json={"nom": "Groupe Publications"}, headers=headers
    )
    assert group.status_code == 201
    group_id = group.json()["_id"]

    image_bytes = b"\xff\xd8\xffpublication-image\xff\xd9"
    upload = await client.post(
        "/events/upload",
        headers=headers,
        files={"file": ("publication.jpg", image_bytes, "image/jpeg")},
    )
    assert upload.status_code == 200
    image_url = upload.json()["image_url"]
    filename = Path(urlsplit(image_url).path).name
    object_path = f"events/{user_id}/{filename}"
    assert objets_distants[object_path] == (image_bytes, "image/jpeg")

    publication = await client.post(
        f"/events?groupe_id={group_id}",
        headers=headers,
        json={
            "lien": "https://example.com/publication-image",
            "description": "Publication avec une image jointe",
            "categorie": "autre",
            "image_url": image_url,
        },
    )
    assert publication.status_code == 201, publication.text
    assert publication.json()["image_url"] == image_url

    image_path = urlsplit(image_url).path
    unauthorized = await client.get(image_path)
    assert unauthorized.status_code == 401
    authorized = await client.get(image_path, headers=headers)
    assert authorized.status_code == 200
    assert authorized.content == image_bytes

    # A second participant in the same group must also be able to see the image.
    second_member = await client.post(
        "/auth/profil",
        json={
            "prenom": "Membre",
            "nom": "Groupe",
            "email": "post.group.member@example.com",
            "password": "TestPassword123",
        },
    )
    assert second_member.status_code == 201
    second_headers = {
        "Authorization": f"Bearer {second_member.json()['access_token']}"
    }
    joined = await client.post(
        "/groupes/rejoindre",
        json={"code_invitation": group.json()["code_invitation"]},
        headers=second_headers,
    )
    assert joined.status_code == 200
    second_member_image = await client.get(image_path, headers=second_headers)
    assert second_member_image.status_code == 200
    assert second_member_image.content == image_bytes

    outsider = await client.post(
        "/auth/profil",
        json={
            "prenom": "Autre",
            "nom": "Membre",
            "email": "post.outsider@example.com",
            "password": "TestPassword123",
        },
    )
    assert outsider.status_code == 201
    outsider_headers = {
        "Authorization": f"Bearer {outsider.json()['access_token']}"
    }
    forbidden = await client.get(image_path, headers=outsider_headers)
    assert forbidden.status_code == 403

    deleted = await client.delete(
        f"/events/{publication.json()['_id']}", headers=headers
    )
    assert deleted.status_code == 200
    assert object_path not in objets_distants


@pytest.mark.asyncio
async def test_image_publication_refuse_url_externe(
    client: AsyncClient, monkeypatch: pytest.MonkeyPatch
):
    """La création d'un post n'accepte pas une URL d'image arbitraire."""
    from app.config.settings import settings
    from app.routes import event_routes

    monkeypatch.setattr(settings, "SUPABASE_URL", "https://storage.example.test")
    monkeypatch.setattr(settings, "SUPABASE_SECRET_KEY", "test-secret-not-real")

    profile = await client.post(
        "/auth/profil",
        json={
            "prenom": "Auteur",
            "nom": "URL",
            "email": "post.external@example.com",
            "password": "TestPassword123",
        },
    )
    headers = {"Authorization": f"Bearer {profile.json()['access_token']}"}
    group = await client.post(
        "/groupes/creer", json={"nom": "Groupe URL"}, headers=headers
    )
    response = await client.post(
        f"/events?groupe_id={group.json()['_id']}",
        headers=headers,
        json={
            "lien": "https://example.com/external",
            "description": "Image externe refusée",
            "categorie": "autre",
            "image_url": "https://example.org/events/media/000000000000000000000001/fake.jpg",
        },
    )
    assert response.status_code == 400
