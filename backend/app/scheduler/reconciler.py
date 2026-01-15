"""
Reconciler

Ensures WireGuard state matches database state.
Handles drift correction and recovery scenarios.

CRITICAL POLICY:
- Fail-open during active slots: Never remove peers for valid sessions
- Fail-closed after expiry: Always remove peers for expired/revoked sessions
"""

from datetime import datetime, timezone
from typing import Set

import structlog

from app.db import get_database
from app.db.queries import GET_ALL_ACTIVE_SESSIONS, GET_SESSION_BY_PUBLIC_KEY
from app.models.audit import AuditAction
from app.services.audit_service import get_audit_service
from app.services.session_service import get_session_service
from app.services.wireguard import get_wireguard_service

logger = structlog.get_logger()


async def run_reconciliation():
    """
    Reconcile WireGuard peers with database sessions.
    
    Algorithm:
    1. Get all active sessions from database (source of truth)
    2. Get all peers from WireGuard
    3. For each WireGuard peer not in active sessions → REMOVE
    4. For each active session not in WireGuard → ADD (re-sync)
    
    This ensures:
    - Stale peers are removed (expired sessions, orphaned peers)
    - Missing peers are re-added (recovery from WireGuard restart)
    - Active sessions are never interrupted
    """
    logger.info("reconciliation_started")
    
    db = get_database()
    wg = get_wireguard_service()
    session_service = get_session_service()
    audit = get_audit_service()
    
    now = datetime.now(timezone.utc)
    
    stats = {
        "peers_in_wg": 0,
        "sessions_in_db": 0,
        "peers_removed": 0,
        "peers_added": 0,
        "errors": 0,
    }
    
    try:
        # Step 1: Get active sessions from database
        active_sessions = await db.fetch_all(query=GET_ALL_ACTIVE_SESSIONS)
        stats["sessions_in_db"] = len(active_sessions)
        
        # Build set of valid public keys
        valid_public_keys: Set[str] = set()
        sessions_by_key = {}
        
        for session in active_sessions:
            # Check if session is still valid (not expired)
            expires_at = session["expires_at"]
            if isinstance(expires_at, str):
                expires_at = datetime.fromisoformat(expires_at.replace("Z", "+00:00"))
            
            if expires_at > now:
                valid_public_keys.add(session["public_key"])
                sessions_by_key[session["public_key"]] = session
        
        logger.debug(
            "reconciliation_valid_sessions",
            count=len(valid_public_keys),
        )
        
        # Step 2: Get current WireGuard peers
        wg_peers = await wg.list_peers()
        stats["peers_in_wg"] = len(wg_peers)
        wg_public_keys = {peer.public_key for peer in wg_peers}
        
        logger.debug(
            "reconciliation_wg_peers",
            count=len(wg_public_keys),
        )
        
        # Step 3: Remove stale peers (in WireGuard but not valid in DB)
        stale_keys = wg_public_keys - valid_public_keys
        
        for public_key in stale_keys:
            try:
                # Double-check: is this key in any session at all?
                session_row = await db.fetch_one(
                    query=GET_SESSION_BY_PUBLIC_KEY,
                    values={"public_key": public_key},
                )
                
                if session_row:
                    # Session exists but may be expired/revoked
                    session_state = session_row["state"]
                    if session_state == "active":
                        # This shouldn't happen, but be safe
                        logger.warning(
                            "reconciliation_skip_active_session",
                            public_key=public_key[:20] + "...",
                        )
                        continue
                
                # Remove the stale peer
                await wg.remove_peer(public_key)
                stats["peers_removed"] += 1
                
                logger.info(
                    "reconciliation_peer_removed",
                    public_key=public_key[:20] + "...",
                    reason="not_in_active_sessions",
                )
                
            except Exception as e:
                stats["errors"] += 1
                logger.error(
                    "reconciliation_remove_peer_failed",
                    public_key=public_key[:20] + "...",
                    error=str(e),
                )
        
        # Step 4: Re-add missing peers (in DB but not in WireGuard)
        missing_keys = valid_public_keys - wg_public_keys
        
        for public_key in missing_keys:
            try:
                session = sessions_by_key[public_key]
                assigned_ip = session["assigned_ip"]
                
                # Re-add the peer
                await wg.add_peer(
                    public_key=public_key,
                    allowed_ips=f"{assigned_ip}/32",
                )
                stats["peers_added"] += 1
                
                logger.info(
                    "reconciliation_peer_added",
                    public_key=public_key[:20] + "...",
                    assigned_ip=str(assigned_ip),
                    reason="missing_from_wireguard",
                )
                
            except Exception as e:
                stats["errors"] += 1
                logger.error(
                    "reconciliation_add_peer_failed",
                    public_key=public_key[:20] + "...",
                    error=str(e),
                )
        
        # Audit log (only if changes were made)
        if stats["peers_removed"] > 0 or stats["peers_added"] > 0:
            await audit.log_system_action(
                action=AuditAction.SYSTEM_RECONCILE,
                resource_type="wireguard",
                metadata=stats,
            )
        
        logger.info("reconciliation_completed", **stats)
        
    except Exception as e:
        logger.error("reconciliation_failed", error=str(e))
        raise


async def startup_reconciliation():
    """
    Run reconciliation on startup.
    
    This ensures the system state is consistent after a restart,
    without interrupting active sessions.
    """
    logger.info("startup_reconciliation_started")
    
    audit = get_audit_service()
    
    await audit.log_system_action(
        action=AuditAction.SYSTEM_STARTUP,
        resource_type="scheduler",
        metadata={"action": "startup_reconciliation"},
    )
    
    await run_reconciliation()
    
    logger.info("startup_reconciliation_completed")
