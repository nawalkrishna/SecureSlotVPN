"""
Scheduler Jobs

Time-based jobs for session activation and expiration.
Uses APScheduler with database-level locking for leader election.
"""

from datetime import datetime, timezone
from typing import Optional

from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.interval import IntervalTrigger
import structlog

from app.config import get_settings
from app.db import get_database
from app.db.queries import (
    ACQUIRE_SCHEDULER_LOCK,
    GET_SLOTS_PENDING_ACTIVATION,
    GET_SLOTS_PENDING_EXPIRATION,
    REFRESH_SCHEDULER_LOCK,
)
from app.services.session_service import get_session_service
from app.scheduler.reconciler import run_reconciliation

logger = structlog.get_logger()
settings = get_settings()

# Global scheduler instance
_scheduler: Optional[AsyncIOScheduler] = None

# Lock name for leader election
SCHEDULER_LOCK_NAME = "vpn_scheduler_leader"


async def acquire_leader_lock() -> bool:
    """
    Attempt to acquire the scheduler leader lock.
    
    Only one scheduler instance should be active at a time.
    Uses database-level locking with TTL.
    
    Returns:
        True if this instance is the leader
    """
    db = get_database()
    
    try:
        result = await db.fetch_one(
            query=ACQUIRE_SCHEDULER_LOCK,
            values={
                "lock_name": SCHEDULER_LOCK_NAME,
                "holder_id": settings.instance_id,
                "ttl_seconds": settings.scheduler_lock_ttl,
            },
        )
        
        return result["acquired"] if result else False
        
    except Exception as e:
        logger.error("scheduler_lock_acquire_failed", error=str(e))
        return False


async def refresh_leader_lock() -> bool:
    """Refresh the leader lock heartbeat."""
    db = get_database()
    
    try:
        result = await db.fetch_one(
            query=REFRESH_SCHEDULER_LOCK,
            values={
                "lock_name": SCHEDULER_LOCK_NAME,
                "holder_id": settings.instance_id,
                "ttl_seconds": settings.scheduler_lock_ttl,
            },
        )
        
        return result["refreshed"] if result else False
        
    except Exception as e:
        logger.warning("scheduler_lock_refresh_failed", error=str(e))
        return False


async def activate_pending_slots():
    """
    Job: Activate slots whose start time has been reached.
    
    Runs every scheduler_activation_interval seconds.
    Only executes on the leader instance.
    """
    # Check leader status
    is_leader = await acquire_leader_lock()
    if not is_leader:
        logger.debug("scheduler_not_leader", job="activate_pending_slots")
        return
    
    db = get_database()
    session_service = get_session_service()
    
    now = datetime.now(timezone.utc)
    
    try:
        # Get slots ready for activation
        # Uses FOR UPDATE SKIP LOCKED to prevent race conditions
        slots = await db.fetch_all(
            query=GET_SLOTS_PENDING_ACTIVATION,
            values={"now": now},
        )
        
        if not slots:
            return
        
        logger.info("scheduler_activating_slots", count=len(slots))
        
        for slot in slots:
            slot_id = slot["id"]
            
            try:
                await session_service.activate_slot(slot_id, dict(slot))
                logger.info("scheduler_slot_activated", slot_id=str(slot_id))
                
            except Exception as e:
                logger.error(
                    "scheduler_slot_activation_failed",
                    slot_id=str(slot_id),
                    error=str(e),
                )
        
        # Refresh lock
        await refresh_leader_lock()
        
    except Exception as e:
        logger.error("scheduler_activate_job_failed", error=str(e))


async def expire_active_slots():
    """
    Job: Expire slots whose end time has been reached.
    
    Runs every scheduler_expiration_interval seconds.
    Only executes on the leader instance.
    """
    # Check leader status
    is_leader = await acquire_leader_lock()
    if not is_leader:
        logger.debug("scheduler_not_leader", job="expire_active_slots")
        return
    
    db = get_database()
    session_service = get_session_service()
    
    now = datetime.now(timezone.utc)
    
    try:
        # Get slots ready for expiration
        slots = await db.fetch_all(
            query=GET_SLOTS_PENDING_EXPIRATION,
            values={"now": now},
        )
        
        if not slots:
            return
        
        logger.info("scheduler_expiring_slots", count=len(slots))
        
        for slot in slots:
            slot_id = slot["id"]
            
            try:
                # Get session for this slot
                session = await session_service.get_session_for_slot(slot_id)
                
                if session:
                    await session_service.revoke_session(
                        session_id=session.id,
                        reason="slot_expired",
                        is_expiry=True,
                    )
                    logger.info("scheduler_slot_expired", slot_id=str(slot_id))
                    
            except Exception as e:
                logger.error(
                    "scheduler_slot_expiration_failed",
                    slot_id=str(slot_id),
                    error=str(e),
                )
        
        # Refresh lock
        await refresh_leader_lock()
        
    except Exception as e:
        logger.error("scheduler_expire_job_failed", error=str(e))


async def reconcile_job():
    """
    Job: Reconcile WireGuard state with database state.
    
    Runs every scheduler_reconciliation_interval seconds.
    Ensures WireGuard peers match database sessions.
    """
    # Check leader status
    is_leader = await acquire_leader_lock()
    if not is_leader:
        logger.debug("scheduler_not_leader", job="reconcile")
        return
    
    try:
        await run_reconciliation()
        
        # Refresh lock
        await refresh_leader_lock()
        
    except Exception as e:
        logger.error("scheduler_reconcile_job_failed", error=str(e))


def get_scheduler() -> AsyncIOScheduler:
    """Get the scheduler instance."""
    global _scheduler
    if _scheduler is None:
        _scheduler = AsyncIOScheduler(timezone="UTC")
    return _scheduler


async def start_scheduler():
    """Start the background scheduler with all jobs."""
    if not settings.scheduler_enabled:
        logger.info("scheduler_disabled")
        return
    
    scheduler = get_scheduler()
    
    # Add jobs
    scheduler.add_job(
        activate_pending_slots,
        trigger=IntervalTrigger(seconds=settings.scheduler_activation_interval),
        id="activate_pending_slots",
        name="Activate Pending Slots",
        replace_existing=True,
    )
    
    scheduler.add_job(
        expire_active_slots,
        trigger=IntervalTrigger(seconds=settings.scheduler_expiration_interval),
        id="expire_active_slots",
        name="Expire Active Slots",
        replace_existing=True,
    )
    
    scheduler.add_job(
        reconcile_job,
        trigger=IntervalTrigger(seconds=settings.scheduler_reconciliation_interval),
        id="reconcile",
        name="Reconcile WireGuard State",
        replace_existing=True,
    )
    
    scheduler.start()
    
    logger.info(
        "scheduler_started",
        instance_id=settings.instance_id,
        activation_interval=settings.scheduler_activation_interval,
        expiration_interval=settings.scheduler_expiration_interval,
        reconciliation_interval=settings.scheduler_reconciliation_interval,
    )


async def stop_scheduler():
    """Stop the scheduler gracefully."""
    scheduler = get_scheduler()
    
    if scheduler.running:
        scheduler.shutdown(wait=True)
        logger.info("scheduler_stopped")
