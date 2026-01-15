"""
Admin API Endpoints

Admin-only endpoints for management and oversight.
"""

from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
import structlog

from app.auth.jwt import TokenPayload
from app.auth.permissions import require_admin
from app.db import get_database
from app.db.queries import GET_ALL_ACTIVE_SLOTS, GET_ALL_SLOTS
from app.models.audit import AuditLogListResponse, AuditLogResponse
from app.models.time_slot import SlotAdminResponse
from app.models.vpn_session import SessionAdminResponse, SessionRevokeRequest
from app.services.audit_service import get_audit_service
from app.services.session_service import (
    SessionNotFoundError,
    SessionService,
    get_session_service,
)

logger = structlog.get_logger()
router = APIRouter(prefix="/admin", tags=["Admin"])


@router.get(
    "/slots",
    response_model=list[SlotAdminResponse],
    summary="List all slots",
    description="Get all time slots across all users (admin only).",
)
async def list_all_slots(
    admin: TokenPayload = Depends(require_admin),
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
):
    """List all slots (admin)."""
    db = get_database()
    rows = await db.fetch_all(
        query=GET_ALL_SLOTS,
        values={"limit": limit, "offset": offset},
    )
    return [SlotAdminResponse(**dict(row)) for row in rows]


@router.get(
    "/slots/active",
    response_model=list[SlotAdminResponse],
    summary="List active slots",
    description="Get all currently active time slots (admin only).",
)
async def list_active_slots(
    admin: TokenPayload = Depends(require_admin),
):
    """List all active slots (admin)."""
    db = get_database()
    rows = await db.fetch_all(query=GET_ALL_ACTIVE_SLOTS)
    return [SlotAdminResponse(**dict(row)) for row in rows]


@router.get(
    "/sessions",
    response_model=list[SessionAdminResponse],
    summary="List all sessions",
    description="Get all VPN sessions (admin only).",
)
async def list_all_sessions(
    admin: TokenPayload = Depends(require_admin),
    session_service: SessionService = Depends(get_session_service),
):
    """List all sessions (admin)."""
    sessions = await session_service.get_all_active_sessions()
    return [SessionAdminResponse(**s) for s in sessions]


@router.post(
    "/sessions/{session_id}/revoke",
    response_model=SessionAdminResponse,
    summary="Revoke session",
    description="Immediately revoke a VPN session. This will disconnect the user.",
)
async def revoke_session(
    session_id: UUID,
    data: SessionRevokeRequest,
    request: Request,
    admin: TokenPayload = Depends(require_admin),
    session_service: SessionService = Depends(get_session_service),
):
    """Revoke a VPN session immediately (admin)."""
    try:
        session = await session_service.revoke_session(
            session_id=session_id,
            reason=data.reason,
            revoked_by=UUID(admin.user_id),
        )
        
        logger.warning(
            "admin_session_revoked",
            session_id=str(session_id),
            admin_id=admin.user_id,
            reason=data.reason,
        )
        
        return session
        
    except SessionNotFoundError:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Session not found",
        )


@router.get(
    "/audit",
    response_model=list[AuditLogResponse],
    summary="View audit logs",
    description="Get system audit logs (admin only).",
)
async def get_audit_logs(
    admin: TokenPayload = Depends(require_admin),
    limit: int = Query(100, ge=1, le=500),
    offset: int = Query(0, ge=0),
):
    """View audit logs (admin)."""
    audit_service = get_audit_service()
    logs = await audit_service.get_logs(limit=limit, offset=offset)
    return [AuditLogResponse(**log) for log in logs]


@router.get(
    "/audit/resource/{resource_type}/{resource_id}",
    response_model=list[AuditLogResponse],
    summary="View resource audit logs",
    description="Get audit logs for a specific resource (admin only).",
)
async def get_resource_audit_logs(
    resource_type: str,
    resource_id: UUID,
    admin: TokenPayload = Depends(require_admin),
):
    """View audit logs for a specific resource (admin)."""
    audit_service = get_audit_service()
    logs = await audit_service.get_logs_for_resource(
        resource_type=resource_type,
        resource_id=resource_id,
    )
    return [AuditLogResponse(**log) for log in logs]
