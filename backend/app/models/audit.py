"""
Audit Log Models

Pydantic models for audit logging.
"""

from datetime import datetime
from enum import Enum
from typing import Any, Optional
from uuid import UUID

from pydantic import BaseModel, Field


class ActorType(str, Enum):
    """Type of actor performing an action."""
    USER = "user"
    ADMIN = "admin"
    SYSTEM = "system"


class AuditAction(str, Enum):
    """Audit action types."""
    # Slot actions
    SLOT_CREATED = "slot.created"
    SLOT_CANCELLED = "slot.cancelled"
    SLOT_ACTIVATED = "slot.activated"
    SLOT_EXPIRED = "slot.expired"
    SLOT_REVOKED = "slot.revoked"
    
    # Session actions
    SESSION_CREATED = "session.created"
    SESSION_ACTIVATED = "session.activated"
    SESSION_REVOKED = "session.revoked"
    SESSION_EXPIRED = "session.expired"
    SESSION_CONFIG_DOWNLOADED = "session.config_downloaded"
    
    # Admin actions
    ADMIN_REVOKE = "admin.revoke"
    ADMIN_OVERRIDE = "admin.override"
    
    # System actions
    SYSTEM_RECONCILE = "system.reconcile"
    SYSTEM_STARTUP = "system.startup"


class AuditLogCreate(BaseModel):
    """Internal model for creating audit log entries."""
    actor_id: Optional[UUID]
    actor_type: ActorType
    action: str
    resource_type: str
    resource_id: Optional[UUID]
    metadata: dict[str, Any] = Field(default_factory=dict)
    ip_address: Optional[str] = None
    user_agent: Optional[str] = None


class AuditLogResponse(BaseModel):
    """Response model for audit log entries."""
    id: UUID
    actor_id: Optional[UUID]
    actor_type: ActorType
    action: str
    resource_type: str
    resource_id: Optional[UUID]
    metadata: dict[str, Any]
    ip_address: Optional[str]
    user_agent: Optional[str]
    created_at: datetime
    
    class Config:
        from_attributes = True


class AuditLogListResponse(BaseModel):
    """Paginated list of audit logs."""
    logs: list[AuditLogResponse]
    total: int
    page: int
    per_page: int
