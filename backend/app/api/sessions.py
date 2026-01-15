"""
VPN Session API Endpoints

User-facing endpoints for VPN session management and config retrieval.
"""

from datetime import datetime, timezone
from typing import Optional
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Request, status
from fastapi.responses import PlainTextResponse
import structlog

from app.auth.jwt import TokenPayload
from app.auth.permissions import get_current_user
from app.models.vpn_session import (
    ActiveSessionResponse,
    SessionResponse,
    SessionWithConfig,
)
from app.services.session_service import (
    SessionNotFoundError,
    SessionService,
    SessionServiceError,
    get_session_service,
)

logger = structlog.get_logger()
router = APIRouter(prefix="/sessions", tags=["VPN Sessions"])


@router.get(
    "/active",
    response_model=ActiveSessionResponse,
    summary="Get active session",
    description="Get your currently active VPN session with connection configuration.",
)
async def get_active_session(
    user: TokenPayload = Depends(get_current_user),
    session_service: SessionService = Depends(get_session_service),
):
    """Get user's active VPN session with config."""
    session = await session_service.get_user_active_session(UUID(user.user_id))
    
    if not session:
        return ActiveSessionResponse(has_active_session=False)
    
    # Calculate time remaining
    now = datetime.now(timezone.utc)
    expires_at = session.expires_at
    if isinstance(expires_at, str):
        expires_at = datetime.fromisoformat(expires_at.replace("Z", "+00:00"))
    
    time_remaining = int((expires_at - now).total_seconds())
    time_remaining = max(0, time_remaining)
    
    return ActiveSessionResponse(
        has_active_session=True,
        session=session,
        time_remaining_seconds=time_remaining,
    )


@router.get(
    "/{session_id}",
    response_model=SessionResponse,
    summary="Get session details",
    description="Get details of a specific VPN session.",
)
async def get_session(
    session_id: UUID,
    user: TokenPayload = Depends(get_current_user),
    session_service: SessionService = Depends(get_session_service),
):
    """Get session by ID."""
    session = await session_service.get_session(session_id)
    
    if not session:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Session not found",
        )
    
    # Authorization is handled by RLS, but we could add extra check here
    
    return session


@router.get(
    "/{session_id}/config",
    response_class=PlainTextResponse,
    summary="Download WireGuard config",
    description="Download the WireGuard configuration file for an active session.",
)
async def download_config(
    session_id: UUID,
    user: TokenPayload = Depends(get_current_user),
    session_service: SessionService = Depends(get_session_service),
):
    """Download WireGuard config file."""
    try:
        config, _ = await session_service.get_config(
            session_id=session_id,
            user_id=UUID(user.user_id),
        )
        
        return PlainTextResponse(
            content=config,
            media_type="text/plain",
            headers={
                "Content-Disposition": f"attachment; filename=wg-session-{session_id}.conf",
            },
        )
        
    except SessionNotFoundError:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Session not found",
        )
    except SessionServiceError as e:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(e),
        )


@router.get(
    "/{session_id}/qr",
    summary="Get QR code",
    description="Get a QR code image (base64 PNG) for the WireGuard configuration.",
)
async def get_qr_code(
    session_id: UUID,
    user: TokenPayload = Depends(get_current_user),
    session_service: SessionService = Depends(get_session_service),
):
    """Get QR code for WireGuard config."""
    try:
        _, qr_code = await session_service.get_config(
            session_id=session_id,
            user_id=UUID(user.user_id),
        )
        
        return {
            "qr_code": qr_code,
            "format": "png",
            "encoding": "base64",
        }
        
    except SessionNotFoundError:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Session not found",
        )
    except SessionServiceError as e:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(e),
        )
