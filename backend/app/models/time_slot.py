"""
Time Slot Models

Pydantic models for time slot booking and management.
"""

from datetime import datetime, timedelta, timezone
from enum import Enum
from typing import Optional
from uuid import UUID

from pydantic import BaseModel, Field, field_validator, model_validator


class SlotStatus(str, Enum):
    """Time slot status enum."""
    SCHEDULED = "scheduled"
    ACTIVE = "active"
    EXPIRED = "expired"
    REVOKED = "revoked"
    CANCELLED = "cancelled"


class SlotCreate(BaseModel):
    """Request model for creating a time slot."""
    start_time: datetime = Field(..., description="Start time in UTC")
    end_time: datetime = Field(..., description="End time in UTC")
    purpose: Optional[str] = Field(None, max_length=500, description="Optional access purpose")
    wg_server_id: Optional[UUID] = Field(None, description="Specific server, or auto-assign")
    
    @field_validator("start_time", "end_time", mode="before")
    @classmethod
    def ensure_utc(cls, v: datetime) -> datetime:
        """Ensure datetime is timezone-aware (UTC)."""
        if isinstance(v, str):
            v = datetime.fromisoformat(v.replace("Z", "+00:00"))
        if v.tzinfo is None:
            v = v.replace(tzinfo=timezone.utc)
        return v
    
    @model_validator(mode="after")
    def validate_time_range(self):
        """Validate time range constraints."""
        if self.end_time <= self.start_time:
            raise ValueError("end_time must be after start_time")
        
        duration = self.end_time - self.start_time
        
        if duration < timedelta(minutes=15):
            raise ValueError("Slot duration must be at least 15 minutes")
        
        if duration > timedelta(hours=24):
            raise ValueError("Slot duration cannot exceed 24 hours")
        
        # Check if start time is in the past (with 1 minute grace)
        now = datetime.now(timezone.utc)
        if self.start_time < now - timedelta(minutes=1):
            raise ValueError("Cannot book slots in the past")
        
        return self


class SlotResponse(BaseModel):
    """Response model for a time slot."""
    id: UUID
    user_id: UUID
    wg_server_id: Optional[UUID]
    start_time: datetime
    end_time: datetime
    status: SlotStatus
    purpose: Optional[str]
    created_at: datetime
    updated_at: datetime
    session_state: Optional[str] = None  # From JOIN with vpn_sessions
    
    class Config:
        from_attributes = True


class SlotListResponse(BaseModel):
    """Paginated list of slots."""
    slots: list[SlotResponse]
    total: int
    page: int
    per_page: int


class SlotAdminResponse(SlotResponse):
    """Admin view includes user email."""
    user_email: Optional[str] = None
