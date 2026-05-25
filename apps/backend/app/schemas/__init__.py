"""
Schemas package — re-exports all public schema types.
"""

from app.schemas.auth import LoginRequest, RefreshTokenRequest, TokenResponse
from app.schemas.document import (
    AIAnalysis,
    ApprovalHistoryItem,
    ClaimResponse,
    DocumentDetail,
    DocumentListItem,
    DocumentListResponse,
    DocumentUploadRequest,
    DocumentUploadResponse,
    GroupedDocumentList,
    LockedByInfo,
    RoutingHistoryItem,
    StudentDocumentDetail,
    StudentDocumentListItem,
    WorkflowActionRequest,
    WorkflowProgress,
    WorkflowProgressInfo,
)

__all__ = [
    # Auth
    "LoginRequest",
    "RefreshTokenRequest",
    "TokenResponse",
    # Document — staff schemas (Dev2)
    "LockedByInfo",
    "DocumentListItem",
    "GroupedDocumentList",
    "DocumentDetail",
    "WorkflowActionRequest",
    "ClaimResponse",
    "ApprovalHistoryItem",
    "WorkflowProgressInfo",
    # Document — student schemas (Dev1)
    "DocumentUploadResponse",
    "DocumentUploadRequest",
    "DocumentListResponse",
    "AIAnalysis",
    "RoutingHistoryItem",
    "WorkflowProgress",
    "StudentDocumentListItem",
    "StudentDocumentDetail",
]
