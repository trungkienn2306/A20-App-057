"""
API v1 root router — aggregates all sub-routers.
"""

from fastapi import APIRouter

router = APIRouter(prefix="/api/v1")


def register_routes(app_router: APIRouter) -> None:
    """
    Register all v1 sub-routers.
    Called from main.py during app startup.
    """
    from app.api.v1.admin.departments import router as admin_dept_router
    from app.api.v1.admin.departments import public_router as dept_public_router
    from app.api.v1.admin.document_types import router as admin_doctype_router
    from app.api.v1.admin.document_types import public_router as doctype_public_router
    from app.api.v1.admin.document_types import internal_router as doctype_internal_router
    from app.api.v1.admin.users import router as admin_users_router
    from app.api.v1.admin.stats import router as admin_stats_router
    from app.api.v1.documents import router as doc_router
    from app.api.v1.documents import internal_router as doc_internal_router
    from app.api.v1.integrations import router as integration_router
    from app.api.v1.notifications import router as notification_router

    app_router.include_router(admin_dept_router, tags=["Admin — Departments"])
    app_router.include_router(dept_public_router, tags=["Departments"])
    app_router.include_router(admin_doctype_router, tags=["Admin — Document Types"])
    app_router.include_router(doctype_public_router, tags=["Document Types"])
    app_router.include_router(doctype_internal_router, tags=["Internal — AI Worker"])
    app_router.include_router(admin_users_router, tags=["Admin — Users"])
    app_router.include_router(admin_stats_router, tags=["Admin — Stats"])
    app_router.include_router(doc_router, tags=["Documents"])
    app_router.include_router(doc_internal_router, tags=["Internal — AI Worker"])
    app_router.include_router(integration_router, tags=["Integrations — Mock"])
    app_router.include_router(
        notification_router, prefix="/notifications", tags=["Notifications"]
    )
