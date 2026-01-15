"""
API v1 Router

Versioned API router for forward compatibility.
"""

from fastapi import APIRouter

from app.api.admin import router as admin_router
from app.api.sessions import router as sessions_router
from app.api.slots import router as slots_router

# Versioned API router
api_v1_router = APIRouter(prefix="/api/v1")

# Include sub-routers
api_v1_router.include_router(slots_router)
api_v1_router.include_router(sessions_router)
api_v1_router.include_router(admin_router)


# Also maintain backward-compatible unversioned routes
api_router = APIRouter(prefix="/api")
api_router.include_router(slots_router)
api_router.include_router(sessions_router)
api_router.include_router(admin_router)
