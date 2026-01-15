"""
Slot Service

Business logic for time slot booking and management.
"""

from datetime import datetime, timedelta, timezone
from typing import Optional
from uuid import UUID

import structlog

from app.config import get_settings
from app.db import get_database
from app.db.queries import (
    CANCEL_SLOT,
    CHECK_SLOT_OVERLAP,
    COUNT_USER_SLOTS_TODAY,
    CREATE_SLOT,
    GET_LEAST_LOADED_SERVER,
    GET_SLOT_BY_ID,
    GET_USER_ACTIVE_SLOT,
    GET_USER_SLOTS,
    UPDATE_SLOT_STATUS,
)
from app.models.time_slot import SlotCreate, SlotResponse, SlotStatus
from app.services.audit_service import get_audit_service
from app.models.audit import AuditAction

logger = structlog.get_logger()
settings = get_settings()


class SlotServiceError(Exception):
    """Base exception for slot service errors."""
    pass


class SlotValidationError(SlotServiceError):
    """Validation error for slot creation."""
    pass


class SlotNotFoundError(SlotServiceError):
    """Slot not found."""
    pass


class SlotService:
    """Service for managing time slots."""
    
    def __init__(self):
        self.audit = get_audit_service()
    
    async def create_slot(
        self,
        user_id: UUID,
        data: SlotCreate,
        request=None,
    ) -> SlotResponse:
        """
        Create a new time slot booking.
        
        Args:
            user_id: User creating the slot
            data: Slot creation data
            request: Optional FastAPI request for audit
            
        Returns:
            Created slot
            
        Raises:
            SlotValidationError: If validation fails
        """
        db = get_database()
        
        # Check daily limit
        today_start = datetime.now(timezone.utc).replace(
            hour=0, minute=0, second=0, microsecond=0
        )
        today_end = today_start + timedelta(days=1)
        
        result = await db.fetch_one(
            query=COUNT_USER_SLOTS_TODAY,
            values={
                "user_id": str(user_id),
                "today_start": today_start,
                "today_end": today_end,
            },
        )
        
        if result["count"] >= settings.max_slots_per_user_per_day:
            raise SlotValidationError(
                f"Maximum {settings.max_slots_per_user_per_day} slots per day reached"
            )
        
        # Check for overlapping slots
        overlap = await db.fetch_one(
            query=CHECK_SLOT_OVERLAP,
            values={
                "user_id": str(user_id),
                "start_time": data.start_time,
                "end_time": data.end_time,
            },
        )
        
        if overlap["has_overlap"]:
            raise SlotValidationError("Time slot overlaps with an existing booking")
        
        # Assign server if not specified
        wg_server_id = data.wg_server_id
        if not wg_server_id:
            server = await db.fetch_one(query=GET_LEAST_LOADED_SERVER)
            if not server:
                raise SlotValidationError("No VPN servers available")
            wg_server_id = server["id"]
        
        # Create the slot
        row = await db.fetch_one(
            query=CREATE_SLOT,
            values={
                "user_id": str(user_id),
                "wg_server_id": str(wg_server_id),
                "start_time": data.start_time,
                "end_time": data.end_time,
                "purpose": data.purpose,
            },
        )
        
        slot = SlotResponse(**dict(row))
        
        # Audit log
        await self.audit.log_user_action(
            user_id=user_id,
            action=AuditAction.SLOT_CREATED,
            resource_type="slot",
            resource_id=slot.id,
            metadata={
                "start_time": data.start_time.isoformat(),
                "end_time": data.end_time.isoformat(),
                "purpose": data.purpose,
            },
            request=request,
        )
        
        logger.info(
            "slot_created",
            slot_id=str(slot.id),
            user_id=str(user_id),
            start_time=data.start_time.isoformat(),
            end_time=data.end_time.isoformat(),
        )
        
        return slot
    
    async def get_slot(self, slot_id: UUID) -> Optional[SlotResponse]:
        """Get a slot by ID."""
        db = get_database()
        row = await db.fetch_one(
            query=GET_SLOT_BY_ID,
            values={"slot_id": str(slot_id)},
        )
        
        if not row:
            return None
        
        return SlotResponse(**dict(row))
    
    async def get_user_slots(
        self,
        user_id: UUID,
        limit: int = 20,
        offset: int = 0,
    ) -> list[SlotResponse]:
        """Get all slots for a user."""
        db = get_database()
        rows = await db.fetch_all(
            query=GET_USER_SLOTS,
            values={
                "user_id": str(user_id),
                "limit": limit,
                "offset": offset,
            },
        )
        
        return [SlotResponse(**dict(row)) for row in rows]
    
    async def get_user_active_slot(self, user_id: UUID) -> Optional[SlotResponse]:
        """Get the user's currently active slot, if any."""
        db = get_database()
        row = await db.fetch_one(
            query=GET_USER_ACTIVE_SLOT,
            values={"user_id": str(user_id)},
        )
        
        if not row:
            return None
        
        return SlotResponse(**dict(row))
    
    async def cancel_slot(
        self,
        slot_id: UUID,
        user_id: UUID,
        request=None,
    ) -> SlotResponse:
        """
        Cancel a scheduled slot (user can only cancel pending slots).
        
        Args:
            slot_id: Slot to cancel
            user_id: User cancelling (must own the slot)
            request: Optional FastAPI request for audit
            
        Returns:
            Cancelled slot
            
        Raises:
            SlotNotFoundError: If slot not found or not cancellable
        """
        db = get_database()
        
        row = await db.fetch_one(
            query=CANCEL_SLOT,
            values={
                "slot_id": str(slot_id),
                "user_id": str(user_id),
            },
        )
        
        if not row:
            raise SlotNotFoundError(
                "Slot not found or cannot be cancelled (already active/expired)"
            )
        
        slot = SlotResponse(**dict(row))
        
        # Audit log
        await self.audit.log_user_action(
            user_id=user_id,
            action=AuditAction.SLOT_CANCELLED,
            resource_type="slot",
            resource_id=slot_id,
            request=request,
        )
        
        logger.info("slot_cancelled", slot_id=str(slot_id), user_id=str(user_id))
        
        return slot
    
    async def update_status(
        self,
        slot_id: UUID,
        status: SlotStatus,
    ) -> Optional[SlotResponse]:
        """Update slot status (internal use)."""
        db = get_database()
        
        row = await db.fetch_one(
            query=UPDATE_SLOT_STATUS,
            values={
                "slot_id": str(slot_id),
                "status": status.value,
            },
        )
        
        if not row:
            return None
        
        return SlotResponse(**dict(row))


# Global service instance
_slot_service: Optional[SlotService] = None


def get_slot_service() -> SlotService:
    """Get the slot service singleton."""
    global _slot_service
    if _slot_service is None:
        _slot_service = SlotService()
    return _slot_service
