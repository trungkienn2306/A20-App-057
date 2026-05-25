"""
Admin Stats schemas.
"""

from typing import Dict

from pydantic import BaseModel


class AdminStatsResponse(BaseModel):
    # Users
    total_users: int
    active_users: int
    users_by_role: Dict[str, int]

    # Config
    total_departments: int
    total_document_types: int

    # Documents
    total_documents: int
    documents_by_status: Dict[str, int]
    pending_documents: int
    approved_documents: int
    rejected_documents: int
