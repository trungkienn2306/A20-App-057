"""Storage service — uploads files to MinIO/S3 with validation."""
import logging
import uuid
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import AsyncIterator
from urllib.parse import urlparse, urlunparse

import aioboto3
from botocore.exceptions import ClientError

from app.core.config import get_settings

ALLOWED_CONTENT_TYPES: frozenset[str] = frozenset(
    {"application/pdf", "image/jpeg", "image/jpg", "image/png"}
)
ALLOWED_EXTENSIONS: frozenset[str] = frozenset({".pdf", ".jpeg", ".jpg", ".png"})
MAX_FILE_SIZE_BYTES: int = 10 * 1024 * 1024  # 10 MB


class StorageError(Exception):
    """Base class for storage errors."""


class FileTooLargeError(StorageError):
    """File exceeds the maximum allowed size."""


class InvalidContentTypeError(StorageError):
    """File type is not accepted."""


logger = logging.getLogger(__name__)


class StorageService:
    """Handles file upload to MinIO / S3."""

    # ------------------------------------------------------------------
    # Validation helpers (pure — no I/O)
    # ------------------------------------------------------------------

    def _validate_file(self, filename: str, content: bytes, content_type: str) -> None:
        """Raise descriptive errors before touching S3."""
        ext = Path(filename).suffix.lower()
        if content_type not in ALLOWED_CONTENT_TYPES or ext not in ALLOWED_EXTENSIONS:
            raise InvalidContentTypeError(
                f"File type '{content_type}' is not allowed. "
                "Accepted formats: pdf, jpeg, jpg, png."
            )

        if len(content) > MAX_FILE_SIZE_BYTES:
            raise FileTooLargeError(
                f"File size {len(content):,} bytes exceeds the 10 MB limit."
            )

    def _generate_object_key(self, student_id: uuid.UUID, filename: str) -> str:
        """Return a unique, sanitised S3 object key."""
        ext = Path(filename).suffix.lower()
        timestamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
        uid = uuid.uuid4().hex[:8]
        return f"documents/{student_id}/{timestamp}_{uid}{ext}"

    def _extract_object_key(self, file_url: str) -> str:
        settings = get_settings()
        prefix = f"{settings.s3_endpoint_url}/{settings.s3_bucket_name}/"
        if not file_url.startswith(prefix):
            raise StorageError(f"Unexpected storage URL: {file_url}")
        return file_url[len(prefix):]

    @asynccontextmanager
    async def _s3_client(self) -> AsyncIterator:
        """Open an authenticated aioboto3 S3 client for one operation."""
        settings = get_settings()
        session = aioboto3.Session()
        async with session.client(
            "s3",
            endpoint_url=settings.s3_endpoint_url,
            aws_access_key_id=settings.s3_access_key_id,
            aws_secret_access_key=settings.s3_secret_access_key,
            region_name=settings.s3_region,
        ) as client:
            yield client

    @staticmethod
    def _error_code(exc: Exception) -> str:
        if isinstance(exc, ClientError):
            return str(exc.response.get("Error", {}).get("Code", ""))
        return ""

    def _is_missing_bucket_error(self, exc: Exception) -> bool:
        code = self._error_code(exc)
        return code in {"NoSuchBucket", "404", "NotFound"}

    def _is_bucket_already_created_error(self, exc: Exception) -> bool:
        code = self._error_code(exc)
        return code in {"BucketAlreadyOwnedByYou", "BucketAlreadyExists"}

    async def ensure_bucket_exists(self, client=None) -> None:
        """
        Ensure the configured bucket exists (idempotent, race-safe).

        - Checks with head_bucket
        - Creates if missing and auto-create is enabled
        - Handles concurrent create race safely
        """
        settings = get_settings()
        bucket = settings.s3_bucket_name

        async def _check_and_create(active_client) -> None:
            try:
                await active_client.head_bucket(Bucket=bucket)
                return
            except Exception as exc:
                if not self._is_missing_bucket_error(exc):
                    raise StorageError(
                        f"Failed to check bucket '{bucket}': {exc}"
                    ) from exc
                if not settings.s3_auto_create_bucket:
                    raise StorageError(
                        f"Bucket '{bucket}' does not exist and S3_AUTO_CREATE_BUCKET=false."
                    ) from exc

            try:
                await active_client.create_bucket(Bucket=bucket)
                logger.info("Created missing S3 bucket '%s'.", bucket)
                return
            except Exception as create_exc:
                # Another instance may have created it first.
                if self._is_bucket_already_created_error(create_exc):
                    return
                try:
                    await active_client.head_bucket(Bucket=bucket)
                    return
                except Exception as recheck_exc:
                    raise StorageError(
                        f"Failed to create bucket '{bucket}': {create_exc}; "
                        f"recheck failed: {recheck_exc}"
                    ) from create_exc

        if client is not None:
            await _check_and_create(client)
            return

        async with self._s3_client() as active_client:
            await _check_and_create(active_client)

    async def validate_startup_storage(self) -> None:
        """
        Startup storage readiness check. Honors startup env flags.
        """
        settings = get_settings()
        if not settings.s3_startup_bucket_check:
            return

        try:
            await self.ensure_bucket_exists()
        except StorageError as exc:
            if settings.s3_startup_fail_fast:
                raise
            logger.warning("Storage startup check failed (warn-only): %s", exc)

    # ------------------------------------------------------------------
    # Upload
    # ------------------------------------------------------------------

    async def upload_file(
        self,
        file_content: bytes,
        filename: str,
        content_type: str,
        student_id: uuid.UUID,
    ) -> str:
        """Validate then upload to MinIO/S3. Returns the public file URL."""
        self._validate_file(filename, file_content, content_type)

        settings = get_settings()
        object_key = self._generate_object_key(student_id, filename)

        async with self._s3_client() as client:
            await self.ensure_bucket_exists(client=client)
            try:
                await client.put_object(
                    Bucket=settings.s3_bucket_name,
                    Key=object_key,
                    Body=file_content,
                    ContentType=content_type,
                )
            except StorageError:
                raise
            except Exception as exc:
                raise StorageError(f"Failed to upload file to storage: {exc}") from exc

        return f"{settings.s3_endpoint_url}/{settings.s3_bucket_name}/{object_key}"

    # ------------------------------------------------------------------
    # Presigned URL
    # ------------------------------------------------------------------

    async def generate_presigned_url(
        self,
        file_url: str,
        expires_in: int = 3600,
    ) -> str:
        """Generate a presigned GET URL valid for *expires_in* seconds.

        Accepts the stored public URL (``<endpoint>/<bucket>/<key>``) and
        returns a temporary signed URL the browser can fetch directly.

        When ``S3_PUBLIC_ENDPOINT_URL`` is configured (e.g. ``http://localhost:9000``
        in Docker environments where the backend talks to MinIO via an internal
        hostname such as ``http://minio:9000``), the generated presigned URL's
        host is rewritten so that the browser can resolve it.  The AWS signature
        remains valid because MinIO validates the *path* and *query string*, not
        the host header, when the virtual-hosted-style addressing is disabled.
        """
        object_key = self._extract_object_key(file_url)
        settings = get_settings()

        async with self._s3_client() as client:
            try:
                presigned = await client.generate_presigned_url(
                    "get_object",
                    Params={
                        "Bucket": settings.s3_bucket_name,
                        "Key": object_key,
                        "ResponseContentDisposition": "inline",
                    },
                    ExpiresIn=expires_in,
                )
            except Exception as exc:
                raise StorageError(
                    f"Failed to generate presigned URL: {exc}"
                ) from exc

        # Rewrite only the scheme+netloc of the presigned URL so the browser
        # can reach MinIO via the public-facing address.  Using urlparse keeps
        # the replacement surgical — query-string parameters (including the AWS
        # signature) and the path are never touched.
        public_endpoint = settings.s3_public_endpoint_url.rstrip("/")
        internal_endpoint = settings.s3_endpoint_url.rstrip("/")
        if public_endpoint and public_endpoint != internal_endpoint:
            parsed_presigned = urlparse(presigned)
            parsed_public = urlparse(public_endpoint)
            presigned = urlunparse(
                parsed_presigned._replace(
                    scheme=parsed_public.scheme,
                    netloc=parsed_public.netloc,
                )
            )

        return presigned

    # ------------------------------------------------------------------
    # Delete
    # ------------------------------------------------------------------

    async def delete_file(self, file_url: str) -> None:
        """Delete an uploaded file when downstream processing fails."""
        settings = get_settings()
        object_key = self._extract_object_key(file_url)

        async with self._s3_client() as client:
            try:
                await client.delete_object(
                    Bucket=settings.s3_bucket_name,
                    Key=object_key,
                )
            except Exception as exc:
                raise StorageError(f"Failed to delete file from storage: {exc}") from exc
