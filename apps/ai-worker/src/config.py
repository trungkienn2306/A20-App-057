# -*- coding: utf-8 -*-
"""Legacy compatibility exports for OCR worker modules."""
from __future__ import annotations

from src.core.config import get_settings

_settings = get_settings()

REDIS_URL = _settings.redis_url
CELERY_BROKER_URL = _settings.resolved_celery_broker_url
CELERY_RESULT_BACKEND = _settings.resolved_celery_result_backend

S3_ENDPOINT_URL = _settings.s3_endpoint_url
S3_ACCESS_KEY_ID = _settings.s3_access_key_id
S3_SECRET_ACCESS_KEY = _settings.s3_secret_access_key
S3_BUCKET_NAME = _settings.s3_bucket_name
S3_REGION = _settings.s3_region

BACKEND_URL = _settings.backend_internal_api_url.rstrip("/")
BACKEND_API_KEY = _settings.backend_internal_api_token
