"""
Session Service

Core business logic for VPN session lifecycle management.
Handles activation, revocation, and config generation.
"""

from datetime import datetime, timezone
from typing import Optional
from uuid import UUID

import structlog

from app.config import get_settings
from app.db import get_database
from app.db.queries import (
    ACTIVATE_SESSION,
    ALLOCATE_IP,
    CREATE_SESSION,
    EXPIRE_SESSION,
    GET_ALL_ACTIVE_SESSIONS,
    GET_ACTIVE_SESSIONS_FOR_SERVER,
    GET_SERVER_BY_ID,
    GET_SESSION_BY_ID,
    GET_SESSION_BY_SLOT,
    GET_USER_ACTIVE_SESSION,
    RELEASE_IP,
    REVOKE_SESSION,
    UPDATE_CONFIG_DOWNLOADED,
    UPDATE_SLOT_STATUS,
)
from app.models.audit import AuditAction
from app.models.time_slot import SlotStatus
from app.models.vpn_session import SessionResponse, SessionState, SessionWithConfig
from app.services.audit_service import get_audit_service
from app.services.encryption import decrypt_private_key, encrypt_private_key
from app.services.wireguard import (
    WireGuardServer,
    WireGuardService,
    get_wireguard_service,
)

logger = structlog.get_logger()
settings = get_settings()


class SessionServiceError(Exception):
    """Base exception for session service errors."""
    pass


class SessionNotFoundError(SessionServiceError):
    """Session not found."""
    pass


class SessionActivationError(SessionServiceError):
    """Failed to activate session."""
    pass


class SessionService:
    """
    Service for VPN session lifecycle management.
    
    Responsibilities:
    - Create sessions from activated slots
    - Activate sessions (add peer to WireGuard)
    - Revoke sessions (remove peer)
    - Generate client configs
    """
    
    def __init__(self):
        self.audit = get_audit_service()
        self.wg = get_wireguard_service()
    
    async def activate_slot(self, slot_id: UUID, slot: dict) -> SessionResponse:
        """
        Activate a slot by creating and activating a VPN session.
        
        This is called by the scheduler when a slot's start time is reached.
        
        Args:
            slot_id: The slot to activate
            slot: Slot data from database
            
        Returns:
            Activated session
        """
        db = get_database()
        
        wg_server_id = slot["wg_server_id"]
        end_time = slot["end_time"]
        
        # Get server info
        server = await db.fetch_one(
            query=GET_SERVER_BY_ID,
            values={"server_id": str(wg_server_id)},
        )
        
        if not server:
            raise SessionActivationError(f"Server {wg_server_id} not found")
        
        # Generate WireGuard keypair
        keypair = WireGuardService.generate_keypair()
        
        # Encrypt private key for storage
        encrypted_private_key = encrypt_private_key(keypair.private_key)
        
        # Allocate IP from pool
        ip_result = await db.fetch_one(
            query=ALLOCATE_IP,
            values={
                "server_id": str(wg_server_id),
                "session_id": None,  # Will update after session creation
            },
        )
        
        assigned_ip = ip_result["ip_address"]
        
        logger.info(
            "session_ip_allocated",
            slot_id=str(slot_id),
            assigned_ip=str(assigned_ip),
        )
        
        # Create session record
        session_row = await db.fetch_one(
            query=CREATE_SESSION,
            values={
                "slot_id": str(slot_id),
                "wg_server_id": str(wg_server_id),
                "public_key": keypair.public_key,
                "private_key_encrypted": encrypted_private_key,
                "assigned_ip": str(assigned_ip),
                "expires_at": end_time,
            },
        )
        
        session_id = session_row["id"]
        
        # Update IP allocation with session ID
        await db.execute(
            query="UPDATE ip_allocations SET session_id = :session_id WHERE ip_address = :ip AND wg_server_id = :server_id",
            values={
                "session_id": str(session_id),
                "ip": str(assigned_ip),
                "server_id": str(wg_server_id),
            },
        )
        
        # Add peer to WireGuard
        try:
            await self.wg.add_peer(
                public_key=keypair.public_key,
                allowed_ips=f"{assigned_ip}/32",
            )
        except Exception as e:
            logger.error(
                "wireguard_add_peer_failed",
                session_id=str(session_id),
                error=str(e),
            )
            # Clean up: release IP, delete session
            await db.execute(query=RELEASE_IP, values={"session_id": str(session_id)})
            raise SessionActivationError(f"Failed to add WireGuard peer: {e}")
        
        # Activate session in database
        await db.fetch_one(
            query=ACTIVATE_SESSION,
            values={"session_id": str(session_id)},
        )
        
        # Update slot status to active
        await db.fetch_one(
            query=UPDATE_SLOT_STATUS,
            values={
                "slot_id": str(slot_id),
                "status": SlotStatus.ACTIVE.value,
            },
        )
        
        # Audit log
        await self.audit.log_system_action(
            action=AuditAction.SESSION_ACTIVATED,
            resource_type="session",
            resource_id=session_id,
            metadata={
                "slot_id": str(slot_id),
                "assigned_ip": str(assigned_ip),
                "expires_at": end_time.isoformat() if hasattr(end_time, 'isoformat') else str(end_time),
            },
        )
        
        logger.info(
            "session_activated",
            session_id=str(session_id),
            slot_id=str(slot_id),
            assigned_ip=str(assigned_ip),
        )
        
        # Return session
        session_row = await db.fetch_one(
            query=GET_SESSION_BY_ID,
            values={"session_id": str(session_id)},
        )
        
        return SessionResponse(**dict(session_row))
    
    async def revoke_session(
        self,
        session_id: UUID,
        reason: str,
        revoked_by: Optional[UUID] = None,
        is_expiry: bool = False,
    ) -> SessionResponse:
        """
        Revoke a VPN session, removing the peer from WireGuard.
        
        Args:
            session_id: Session to revoke
            reason: Reason for revocation
            revoked_by: Admin who revoked (None for system)
            is_expiry: True if this is a natural expiration
            
        Returns:
            Revoked session
        """
        db = get_database()
        
        # Get session
        session = await db.fetch_one(
            query=GET_SESSION_BY_ID,
            values={"session_id": str(session_id)},
        )
        
        if not session:
            raise SessionNotFoundError(f"Session {session_id} not found")
        
        public_key = session["public_key"]
        slot_id = session["slot_id"]
        
        # Remove peer from WireGuard
        try:
            await self.wg.remove_peer(public_key)
        except Exception as e:
            logger.warning(
                "wireguard_remove_peer_failed",
                session_id=str(session_id),
                error=str(e),
            )
            # Continue anyway - peer may already be removed
        
        # Release IP
        await db.execute(query=RELEASE_IP, values={"session_id": str(session_id)})
        
        # Update session state
        if is_expiry:
            await db.fetch_one(
                query=EXPIRE_SESSION,
                values={"session_id": str(session_id)},
            )
            slot_status = SlotStatus.EXPIRED
            action = AuditAction.SESSION_EXPIRED
        else:
            await db.fetch_one(
                query=REVOKE_SESSION,
                values={
                    "session_id": str(session_id),
                    "reason": reason,
                    "revoked_by": str(revoked_by) if revoked_by else None,
                },
            )
            slot_status = SlotStatus.REVOKED
            action = AuditAction.SESSION_REVOKED
        
        # Update slot status
        await db.fetch_one(
            query=UPDATE_SLOT_STATUS,
            values={
                "slot_id": str(slot_id),
                "status": slot_status.value,
            },
        )
        
        # Audit log
        if revoked_by:
            await self.audit.log_admin_action(
                admin_id=revoked_by,
                action=AuditAction.ADMIN_REVOKE,
                resource_type="session",
                resource_id=session_id,
                metadata={"reason": reason},
            )
        else:
            await self.audit.log_system_action(
                action=action,
                resource_type="session",
                resource_id=session_id,
                metadata={"reason": reason},
            )
        
        logger.info(
            "session_revoked",
            session_id=str(session_id),
            reason=reason,
            revoked_by=str(revoked_by) if revoked_by else "system",
        )
        
        # Return updated session
        session_row = await db.fetch_one(
            query=GET_SESSION_BY_ID,
            values={"session_id": str(session_id)},
        )
        
        return SessionResponse(**dict(session_row))
    
    async def get_session(self, session_id: UUID) -> Optional[SessionResponse]:
        """Get a session by ID."""
        db = get_database()
        row = await db.fetch_one(
            query=GET_SESSION_BY_ID,
            values={"session_id": str(session_id)},
        )
        
        if not row:
            return None
        
        return SessionResponse(**dict(row))
    
    async def get_session_for_slot(self, slot_id: UUID) -> Optional[SessionResponse]:
        """Get the session associated with a slot."""
        db = get_database()
        row = await db.fetch_one(
            query=GET_SESSION_BY_SLOT,
            values={"slot_id": str(slot_id)},
        )
        
        if not row:
            return None
        
        return SessionResponse(**dict(row))
    
    async def get_user_active_session(self, user_id: UUID) -> Optional[SessionWithConfig]:
        """Get the user's active session with config."""
        db = get_database()
        
        row = await db.fetch_one(
            query=GET_USER_ACTIVE_SESSION,
            values={"user_id": str(user_id)},
        )
        
        if not row:
            return None
        
        session_dict = dict(row)
        
        # Get server info for config generation
        server = await db.fetch_one(
            query=GET_SERVER_BY_ID,
            values={"server_id": str(session_dict["wg_server_id"])},
        )
        
        # Generate config
        private_key = decrypt_private_key(session_dict["private_key_encrypted"])
        
        wg_server = WireGuardServer(
            public_key=server["public_key"],
            endpoint=server["endpoint"],
            internal_ip=str(server["internal_ip"]),
            dns_servers=server["dns_servers"] or ["1.1.1.1"],
            allowed_ips=server["allowed_ips"] or "0.0.0.0/0, ::/0",
        )
        
        config = self.wg.generate_client_config(
            private_key=private_key,
            client_ip=str(session_dict["assigned_ip"]),
            server=wg_server,
        )
        
        qr_code = WireGuardService.generate_qr_code(config)
        
        return SessionWithConfig(
            **session_dict,
            config=config,
            qr_code=qr_code,
        )
    
    async def get_config(
        self,
        session_id: UUID,
        user_id: UUID,
    ) -> tuple[str, str]:
        """
        Get WireGuard config and QR code for a session.
        
        Args:
            session_id: Session ID
            user_id: User requesting (for authorization)
            
        Returns:
            Tuple of (config_content, qr_code_base64)
        """
        db = get_database()
        
        session = await db.fetch_one(
            query=GET_SESSION_BY_ID,
            values={"session_id": str(session_id)},
        )
        
        if not session:
            raise SessionNotFoundError("Session not found")
        
        if session["state"] != SessionState.ACTIVE.value:
            raise SessionServiceError("Session is not active")
        
        # Get server info
        server = await db.fetch_one(
            query=GET_SERVER_BY_ID,
            values={"server_id": str(session["wg_server_id"])},
        )
        
        # Decrypt private key
        private_key = decrypt_private_key(session["private_key_encrypted"])
        
        # Build server config
        wg_server = WireGuardServer(
            public_key=server["public_key"],
            endpoint=server["endpoint"],
            internal_ip=str(server["internal_ip"]),
            dns_servers=server["dns_servers"] or ["1.1.1.1"],
            allowed_ips=server["allowed_ips"] or "0.0.0.0/0, ::/0",
        )
        
        config = self.wg.generate_client_config(
            private_key=private_key,
            client_ip=str(session["assigned_ip"]),
            server=wg_server,
        )
        
        qr_code = WireGuardService.generate_qr_code(config)
        
        # Mark as downloaded
        await db.execute(
            query=UPDATE_CONFIG_DOWNLOADED,
            values={"session_id": str(session_id)},
        )
        
        # Audit
        await self.audit.log_user_action(
            user_id=user_id,
            action=AuditAction.SESSION_CONFIG_DOWNLOADED,
            resource_type="session",
            resource_id=session_id,
        )
        
        return config, qr_code
    
    async def get_all_active_sessions(self) -> list[dict]:
        """Get all active sessions (for reconciliation)."""
        db = get_database()
        rows = await db.fetch_all(query=GET_ALL_ACTIVE_SESSIONS)
        return [dict(row) for row in rows]
    
    async def get_active_sessions_for_server(self, server_id: UUID) -> list[dict]:
        """Get active sessions for a specific server."""
        db = get_database()
        rows = await db.fetch_all(
            query=GET_ACTIVE_SESSIONS_FOR_SERVER,
            values={"server_id": str(server_id)},
        )
        return [dict(row) for row in rows]


# Global service instance
_session_service: Optional[SessionService] = None


def get_session_service() -> SessionService:
    """Get the session service singleton."""
    global _session_service
    if _session_service is None:
        _session_service = SessionService()
    return _session_service
