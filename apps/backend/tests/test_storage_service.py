"""Unit tests for storage_service — written BEFORE implementation (TDD Red phase)."""
from pathlib import Path
import uuid
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from botocore.exceptions import ClientError

from app.services.storage_service import (
    FileTooLargeError,
    InvalidContentTypeError,
    StorageError,
    StorageService,
)

MAX_SIZE = 10 * 1024 * 1024  # 10 MB


# ---------------------------------------------------------------------------
# Validation logic (no external deps — fast unit tests)
# ---------------------------------------------------------------------------


class TestFileValidation:
    def setup_method(self):
        self.service = StorageService.__new__(StorageService)

    def test_pdf_is_accepted(self):
        self.service._validate_file("report.pdf", b"fake", "application/pdf")

    def test_jpeg_is_accepted(self):
        self.service._validate_file("photo.jpg", b"fake", "image/jpeg")

    def test_jpg_extension_is_accepted(self):
        self.service._validate_file("photo.jpg", b"fake", "image/jpg")

    def test_png_is_accepted(self):
        self.service._validate_file("scan.png", b"fake", "image/png")

    def test_exe_raises_invalid_content_type(self):
        with pytest.raises(InvalidContentTypeError):
            self.service._validate_file("virus.exe", b"fake", "application/octet-stream")

    def test_docx_raises_invalid_content_type(self):
        with pytest.raises(InvalidContentTypeError):
            self.service._validate_file("doc.docx", b"fake", "application/vnd.openxmlformats")

    def test_file_exactly_10mb_is_accepted(self):
        content = b"x" * MAX_SIZE
        self.service._validate_file("big.pdf", content, "application/pdf")

    def test_file_over_10mb_raises_file_too_large(self):
        content = b"x" * (MAX_SIZE + 1)
        with pytest.raises(FileTooLargeError):
            self.service._validate_file("huge.pdf", content, "application/pdf")

    def test_invalid_type_checked_before_size(self):
        """Invalid content type should raise even for small files."""
        with pytest.raises(InvalidContentTypeError):
            self.service._validate_file("bad.exe", b"tiny", "application/octet-stream")


class TestObjectKeyGeneration:
    def setup_method(self):
        self.service = StorageService.__new__(StorageService)

    def test_key_starts_with_documents_prefix(self):
        student_id = uuid.uuid4()
        key = self.service._generate_object_key(student_id=student_id, filename="doc.pdf")
        assert key.startswith(f"documents/{student_id}/")

    def test_key_ends_with_correct_extension(self):
        key = self.service._generate_object_key(student_id=uuid.uuid4(), filename="scan.pdf")
        assert key.endswith(".pdf")

    def test_key_has_no_spaces(self):
        key = self.service._generate_object_key(student_id=uuid.uuid4(), filename="my document.pdf")
        assert " " not in key

    def test_two_keys_for_same_file_are_unique(self):
        student_id = uuid.uuid4()
        key1 = self.service._generate_object_key(student_id=student_id, filename="doc.pdf")
        key2 = self.service._generate_object_key(student_id=student_id, filename="doc.pdf")
        assert key1 != key2

    def test_key_preserves_student_id(self):
        student_id = uuid.uuid4()
        key = self.service._generate_object_key(student_id=student_id, filename="x.png")
        assert f"/{student_id}/" in key


# ---------------------------------------------------------------------------
# Upload logic (mocked aioboto3 async client)
# ---------------------------------------------------------------------------


class TestStorageServiceUpload:
    def _make_settings(self):
        s = MagicMock()
        s.s3_bucket_name = "test-bucket"
        s.s3_endpoint_url = "http://localhost:9000"
        s.s3_access_key_id = "minioadmin"
        s.s3_secret_access_key = "minioadmin123"
        s.s3_region = "us-east-1"
        s.s3_auto_create_bucket = True
        s.s3_startup_bucket_check = True
        s.s3_startup_fail_fast = False
        s.environment = "test"
        return s

    def _mock_aioboto3_session(self):
        """Return (mock_client, mock_session) for patching aioboto3.Session()."""
        mock_client = AsyncMock()

        mock_cm = MagicMock()
        mock_cm.__aenter__ = AsyncMock(return_value=mock_client)
        mock_cm.__aexit__ = AsyncMock(return_value=False)

        mock_session = MagicMock()
        mock_session.client.return_value = mock_cm

        return mock_client, mock_session

    @pytest.mark.asyncio
    async def test_upload_success_returns_file_url(self):
        mock_client, mock_session = self._mock_aioboto3_session()
        settings = self._make_settings()

        with patch("app.services.storage_service.get_settings", return_value=settings):
            with patch(
                "app.services.storage_service.aioboto3.Session",
                return_value=mock_session,
            ):
                service = StorageService()
                url = await service.upload_file(
                    file_content=b"%PDF fake",
                    filename="test.pdf",
                    content_type="application/pdf",
                    student_id=1,
                )

        assert isinstance(url, str)
        assert "documents/1/" in url
        assert url.endswith(".pdf")
        mock_client.put_object.assert_awaited_once()

    @pytest.mark.asyncio
    async def test_upload_creates_bucket_when_missing(self):
        mock_client, mock_session = self._mock_aioboto3_session()
        settings = self._make_settings()

        missing_bucket_exc = ClientError(
            {"Error": {"Code": "NoSuchBucket", "Message": "bucket missing"}},
            "HeadBucket",
        )
        mock_client.head_bucket.side_effect = [missing_bucket_exc]

        with patch("app.services.storage_service.get_settings", return_value=settings):
            with patch(
                "app.services.storage_service.aioboto3.Session",
                return_value=mock_session,
            ):
                service = StorageService()
                await service.upload_file(
                    file_content=b"%PDF fake",
                    filename="test.pdf",
                    content_type="application/pdf",
                    student_id=1,
                )

        mock_client.create_bucket.assert_awaited_once_with(Bucket="test-bucket")
        mock_client.put_object.assert_awaited_once()

    @pytest.mark.asyncio
    async def test_upload_handles_bucket_create_race_condition(self):
        mock_client, mock_session = self._mock_aioboto3_session()
        settings = self._make_settings()

        missing_bucket_exc = ClientError(
            {"Error": {"Code": "NoSuchBucket", "Message": "bucket missing"}},
            "HeadBucket",
        )
        race_exc = ClientError(
            {"Error": {"Code": "BucketAlreadyOwnedByYou", "Message": "already exists"}},
            "CreateBucket",
        )
        mock_client.head_bucket.side_effect = [missing_bucket_exc]
        mock_client.create_bucket.side_effect = race_exc

        with patch("app.services.storage_service.get_settings", return_value=settings):
            with patch(
                "app.services.storage_service.aioboto3.Session",
                return_value=mock_session,
            ):
                service = StorageService()
                await service.upload_file(
                    file_content=b"%PDF fake",
                    filename="test.pdf",
                    content_type="application/pdf",
                    student_id=1,
                )

        mock_client.put_object.assert_awaited_once()

    @pytest.mark.asyncio
    async def test_upload_raises_when_bucket_missing_and_auto_create_disabled(self):
        mock_client, mock_session = self._mock_aioboto3_session()
        settings = self._make_settings()
        settings.s3_auto_create_bucket = False

        missing_bucket_exc = ClientError(
            {"Error": {"Code": "NoSuchBucket", "Message": "bucket missing"}},
            "HeadBucket",
        )
        mock_client.head_bucket.side_effect = [missing_bucket_exc]

        with patch("app.services.storage_service.get_settings", return_value=settings):
            with patch(
                "app.services.storage_service.aioboto3.Session",
                return_value=mock_session,
            ):
                service = StorageService()
                with pytest.raises(StorageError):
                    await service.upload_file(
                        file_content=b"%PDF fake",
                        filename="test.pdf",
                        content_type="application/pdf",
                        student_id=1,
                    )
        mock_client.put_object.assert_not_called()

    @pytest.mark.asyncio
    async def test_invalid_type_raises_before_calling_s3(self):
        settings = self._make_settings()
        _, mock_session = self._mock_aioboto3_session()

        with patch("app.services.storage_service.get_settings", return_value=settings):
            with patch(
                "app.services.storage_service.aioboto3.Session",
                return_value=mock_session,
            ) as session_factory:
                service = StorageService()
                with pytest.raises(InvalidContentTypeError):
                    await service.upload_file(
                        file_content=b"fake",
                        filename="virus.exe",
                        content_type="application/octet-stream",
                        student_id=uuid.uuid4(),
                    )
                # Validation must abort before any S3 session is opened
                session_factory.assert_not_called()

    @pytest.mark.asyncio
    async def test_too_large_raises_before_calling_s3(self):
        settings = self._make_settings()
        big = b"x" * (MAX_SIZE + 1)
        _, mock_session = self._mock_aioboto3_session()

        with patch("app.services.storage_service.get_settings", return_value=settings):
            with patch(
                "app.services.storage_service.aioboto3.Session",
                return_value=mock_session,
            ) as session_factory:
                service = StorageService()
                with pytest.raises(FileTooLargeError):
                    await service.upload_file(
                        file_content=big,
                        filename="huge.pdf",
                        content_type="application/pdf",
                        student_id=uuid.uuid4(),
                    )
                # Validation must abort before any S3 session is opened
                session_factory.assert_not_called()
