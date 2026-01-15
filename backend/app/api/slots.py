"""
Time Slot API Endpoints

User-facing endpoints for booking and managing VPN access time slots.
"""

from typing import Optional
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
import structlog

from app.auth.jwt import TokenPayload
from app.auth.permissions import get_current_user
from app.models.time_slot import SlotCreate, SlotListResponse, SlotResponse
from app.services.slot_service import (
    SlotNotFoundError,
    SlotService,
    SlotValidationError,
    get_slot_service,
)

logger = structlog.get_logger()
router = APIRouter(prefix="/slots", tags=["Time Slots"])


@router.post(
    "",
    response_model=SlotResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Book a time slot",
    description="Book a VPN access time slot. Slot must be in the future and not overlap with existing bookings.",
)
async def create_slot(
    data: SlotCreate,
    request: Request,
    user: TokenPayload = Depends(get_current_user),
    slot_service: SlotService = Depends(get_slot_service),
):
    """Create a new time slot booking."""
    try:
        slot = await slot_service.create_slot(
            user_id=UUID(user.user_id),
            data=data,
            request=request,
        )
        return slot
        
    except SlotValidationError as e:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(e),
        )


@router.get(
    "",
    response_model=list[SlotResponse],
    summary="List your time slots",
    description="Get all your booked time slots, ordered by start time (newest first).",
)
async def list_slots(
    user: TokenPayload = Depends(get_current_user),
    slot_service: SlotService = Depends(get_slot_service),
    limit: int = Query(20, ge=1, le=100),
    offset: int = Query(0, ge=0),
):
    """List user's time slots."""
    slots = await slot_service.get_user_slots(
        user_id=UUID(user.user_id),
        limit=limit,
        offset=offset,
    )
    return slots


@router.get(
    "/active",
    response_model=Optional[SlotResponse],
    summary="Get active slot",
    description="Get your currently active time slot, if any.",
)
async def get_active_slot(
    user: TokenPayload = Depends(get_current_user),
    slot_service: SlotService = Depends(get_slot_service),
):
    """Get user's currently active slot."""
    slot = await slot_service.get_user_active_slot(UUID(user.user_id))
    return slot


@router.get(
    "/{slot_id}",
    response_model=SlotResponse,
    summary="Get slot details",
    description="Get details of a specific time slot.",
)
async def get_slot(
    slot_id: UUID,
    user: TokenPayload = Depends(get_current_user),
    slot_service: SlotService = Depends(get_slot_service),
):
    """Get a specific slot by ID."""
    slot = await slot_service.get_slot(slot_id)
    
    if not slot:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Slot not found",
        )
    
    # Check ownership (RLS should handle this, but double-check)
    if str(slot.user_id) != user.user_id and not user.is_admin:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Not authorized to view this slot",
        )
    
    return slot


@router.delete(
    "/{slot_id}",
    response_model=SlotResponse,
    summary="Cancel a slot",
    description="Cancel a scheduled time slot. Only pending (not yet active) slots can be cancelled.",
)
async def cancel_slot(
    slot_id: UUID,
    request: Request,
    user: TokenPayload = Depends(get_current_user),
    slot_service: SlotService = Depends(get_slot_service),
):
    """Cancel a pending slot."""
    try:
        slot = await slot_service.cancel_slot(
            slot_id=slot_id,
            user_id=UUID(user.user_id),
            request=request,
        )
        return slot
        
    except SlotNotFoundError as e:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(e),
        )
