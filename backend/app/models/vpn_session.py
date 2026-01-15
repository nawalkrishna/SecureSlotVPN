"""
VPN Session Models

Pydantic models for VPN session management.
"""

from datetime import datetime
from enum import Enum
from typing import Optional
from uuid import UUID

from pydantic import BaseModel, Field


class SessionState(str, Enum):
    """VPN session state enum."""
    PENDING = "pending"
    ACTIVE = "active"
    REVOKED = "revoked"
    EXPIRED = "expired"


class SessionResponse(BaseModel):
    """Response model for a VPN session."""
    id: UUID
    slot_id: UUID
    wg_server_id: UUID
    public_key: str
    assigned_ip: str
    state: SessionState
    created_at: datetime
    activated_at: Optional[datetime]
    expires_at: datetime
    revoked_at: Optional[datetime]
    revoke_reason: Optional[str]
    config_downloaded_at: Optional[datetime]
    
    class Config:
        from_attributes = True


class SessionWithConfig(SessionResponse):
    """Session response with WireGuard config included."""
    config: str = Field(..., description="WireGuard client configuration")
    qr_code: Optional[str] = Field(None, description="Base64 encoded QR code PNG")


class SessionAdminResponse(SessionResponse):
    """Admin view with additional details."""
    user_id: UUID
    start_time: datetime
    end_time: datetime
    user_email: Optional[str] = None


class SessionRevokeRequest(BaseModel):
    """Request to revoke a session."""
    reason: str = Field(..., min_length=1, max_length=500, description="Reason for revocation")


class ActiveSessionResponse(BaseModel):
    """Response for user's active session check."""
    has_active_session: bool
    session: Optional[SessionWithConfig] = None
    time_remaining_seconds: Optional[int] = None
