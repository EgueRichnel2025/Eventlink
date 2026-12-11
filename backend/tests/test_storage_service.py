"""Tests unitaires de l'intégration HTTP Supabase Storage."""

import httpx
import pytest

from app.config.settings import settings
from app.services.storage_service import SupabaseStorageService


@pytest.mark.asyncio
async def test_storage_upload_download_delete_uses_private_server_key(monkeypatch):
    monkeypatch.setattr(settings, "SUPABASE_URL", "https://example.supabase.co")
    monkeypatch.setattr(settings, "SUPABASE_SECRET_KEY", "sb_secret_test_only")
    monkeypatch.setattr(settings, "SUPABASE_STORAGE_BUCKET", "eventlink-media")

    received: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        received.append(request)
        if request.method == "GET":
            return httpx.Response(200, content=b"remote-photo-bytes")
        return httpx.Response(200, json={"message": "ok"})

    service = SupabaseStorageService(transport=httpx.MockTransport(handler))
    object_path = "65f00abc/photo.jpg"

    await service.upload(object_path, b"remote-photo-bytes", "image/jpeg")
    downloaded = await service.download(object_path)
    await service.delete(object_path)

    assert downloaded == b"remote-photo-bytes"
    assert [request.method for request in received] == ["POST", "GET", "DELETE"]
    assert all(request.headers["apikey"] == "sb_secret_test_only" for request in received)
    # Une clé sb_secret n'est pas un JWT et ne doit pas être envoyée en Bearer.
    assert all("authorization" not in request.headers for request in received)
    assert received[0].url.path.endswith("/eventlink-media/65f00abc/photo.jpg")
    assert received[0].headers["content-type"] == "image/jpeg"
    assert received[0].content == b"remote-photo-bytes"
    assert b'65f00abc/photo.jpg' in received[2].content


@pytest.mark.asyncio
async def test_storage_download_returns_none_for_missing_object(monkeypatch):
    monkeypatch.setattr(settings, "SUPABASE_URL", "https://example.supabase.co")
    monkeypatch.setattr(settings, "SUPABASE_SECRET_KEY", "sb_secret_test_only")

    service = SupabaseStorageService(
        transport=httpx.MockTransport(
            lambda request: httpx.Response(
                400, json={"statusCode": "404", "error": "Not Found"}
            )
        )
    )
    assert await service.download("event/photo.jpg") is None
