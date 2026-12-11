"""Accès serveur au bucket privé Supabase Storage d'EventLink."""

from urllib.parse import quote

import httpx

from app.config.settings import settings


class StorageNotConfigured(RuntimeError):
    """Raised when the server-side Supabase Storage credentials are absent."""


class StorageRequestError(RuntimeError):
    """Raised when Supabase Storage rejects or cannot complete a request."""


class SupabaseStorageService:
    def __init__(self, transport: httpx.AsyncBaseTransport | None = None) -> None:
        self._transport = transport

    @property
    def is_configured(self) -> bool:
        return bool(settings.SUPABASE_URL and settings.SUPABASE_SECRET_KEY)

    def _object_url(self, object_path: str) -> str:
        if not self.is_configured:
            raise StorageNotConfigured(
                "Supabase Storage n'est pas configuré côté backend."
            )
        bucket = quote(settings.SUPABASE_STORAGE_BUCKET, safe="")
        path = quote(object_path.lstrip("/"), safe="/")
        return f"{settings.SUPABASE_URL}/storage/v1/object/{bucket}/{path}"

    def _headers(self, content_type: str | None = None) -> dict[str, str]:
        # Les clés récentes sb_secret_* ne sont pas des JWT : elles vont
        # uniquement dans apikey. Pour compatibilité, les anciennes clés
        # service_role (JWT) sont également acceptées dans Authorization.
        headers = {"apikey": settings.SUPABASE_SECRET_KEY}
        if settings.SUPABASE_SECRET_KEY.startswith("eyJ"):
            headers["Authorization"] = (
                f"Bearer {settings.SUPABASE_SECRET_KEY}"
            )
        if content_type:
            headers["Content-Type"] = content_type
        return headers

    async def upload(
        self, object_path: str, content: bytes, content_type: str
    ) -> None:
        url = self._object_url(object_path)
        try:
            async with httpx.AsyncClient(
                timeout=settings.SUPABASE_STORAGE_TIMEOUT_SECONDS,
                transport=self._transport,
            ) as client:
                response = await client.post(
                    url,
                    content=content,
                    headers={**self._headers(content_type), "x-upsert": "false"},
                )
        except httpx.HTTPError as exc:
            raise StorageRequestError("Connexion à Supabase Storage impossible.") from exc

        if response.status_code not in (200, 201):
            raise StorageRequestError(
                f"Supabase Storage a refusé l'envoi (HTTP {response.status_code})."
            )

    async def download(self, object_path: str) -> bytes | None:
        url = self._object_url(object_path)
        try:
            async with httpx.AsyncClient(
                timeout=settings.SUPABASE_STORAGE_TIMEOUT_SECONDS,
                transport=self._transport,
            ) as client:
                response = await client.get(url, headers=self._headers())
        except httpx.HTTPError as exc:
            raise StorageRequestError("Connexion à Supabase Storage impossible.") from exc

        if response.status_code == 404:
            return None
        # Supabase Storage peut encapsuler son code métier 404 dans un HTTP 400.
        if response.status_code == 400:
            try:
                body = response.json()
            except ValueError:
                body = {}
            if str(body.get("statusCode", "")) == "404":
                return None
        if response.status_code != 200:
            raise StorageRequestError(
                f"Supabase Storage a refusé la lecture (HTTP {response.status_code})."
            )
        return response.content

    async def delete(self, object_path: str) -> None:
        if not self.is_configured:
            raise StorageNotConfigured(
                "Supabase Storage n'est pas configuré côté backend."
            )
        url = (
            f"{settings.SUPABASE_URL}/storage/v1/object/"
            f"{quote(settings.SUPABASE_STORAGE_BUCKET, safe='')}"
        )
        try:
            async with httpx.AsyncClient(
                timeout=settings.SUPABASE_STORAGE_TIMEOUT_SECONDS,
                transport=self._transport,
            ) as client:
                response = await client.request(
                    "DELETE",
                    url,
                    json={"prefixes": [object_path.lstrip("/")]},
                    headers=self._headers(),
                )
        except httpx.HTTPError as exc:
            raise StorageRequestError("Connexion à Supabase Storage impossible.") from exc

        if response.status_code not in (200, 204):
            raise StorageRequestError(
                f"Supabase Storage a refusé la suppression (HTTP {response.status_code})."
            )


storage_service = SupabaseStorageService()
