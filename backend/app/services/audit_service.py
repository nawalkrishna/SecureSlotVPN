"""
Audit Service

Append-only audit logging for all system actions.
"""

import json
from typing import Any, Optional
from uuid import UUID

from fastapi import Request
import structlog

from app.db import get_database
from app.db.queries import CREATE_AUDIT_LOG, GET_AUDIT_LOGS, GET_AUDIT_LOGS_FOR_RESOURCE
from app.models.audit import ActorType, AuditAction, AuditLogCreate

logger = structlog.get_logger()


class AuditService:
    """Service for creating audit log entries."""
    
    async def log(
        self,
        action: str | AuditAction,
        resource_type: str,
        actor_id: Optional[UUID] = None,
        actor_type: ActorType = ActorType.SYSTEM,
        resource_id: Optional[UUID] = None,
        metadata: dict[str, Any] = None,
        request: Optional[Request] = None,
    ) -> UUID:
        """
        Create an audit log entry.
        
        Args:
            action: The action being logged
            resource_type: Type of resource (e.g., "slot", "session")
            actor_id: UUID of the actor (user/admin), None for system
            actor_type: Type of actor
            resource_id: UUID of the affected resource
            metadata: Additional context
            request: FastAPI request for IP/user-agent extraction
            
        Returns:
            UUID of the created audit log entry
        """
        db = get_database()
        
        # Extract request info if available
        ip_address = None
        user_agent = None
        if request:
            # Get client IP (handle proxies)
            forwarded = request.headers.get("X-Forwarded-For")
            if forwarded:
                ip_address = forwarded.split(",")[0].strip()
            else:
                ip_address = request.client.host if request.client else None
            
            user_agent = request.headers.get("User-Agent")
        
        # Convert action enum to string if needed
        action_str = action.value if isinstance(action, AuditAction) else action
        
        # Serialize metadata to JSON
        metadata_json = json.dumps(metadata or {})
        
        result = await db.fetch_one(
            query=CREATE_AUDIT_LOG,
            values={
                "actor_id": str(actor_id) if actor_id else None,
                "actor_type": actor_type.value,
                "action": action_str,
                "resource_type": resource_type,
                "resource_id": str(resource_id) if resource_id else None,
                "metadata": metadata_json,
                "ip_address": ip_address,
                "user_agent": user_agent,
            },
        )
        
        log_id = result["id"]
        
        logger.info(
            "audit_log_created",
            log_id=str(log_id),
            action=action_str,
            resource_type=resource_type,
            resource_id=str(resource_id) if resource_id else None,
            actor_type=actor_type.value,
        )
        
        return log_id
    
    async def log_user_action(
        self,
        user_id: UUID,
        action: str | AuditAction,
        resource_type: str,
        resource_id: Optional[UUID] = None,
        metadata: dict[str, Any] = None,
        request: Optional[Request] = None,
    ) -> UUID:
        """Convenience method for user actions."""
        return await self.log(
            action=action,
            resource_type=resource_type,
            actor_id=user_id,
            actor_type=ActorType.USER,
            resource_id=resource_id,
            metadata=metadata,
            request=request,
        )
    
    async def log_admin_action(
        self,
        admin_id: UUID,
        action: str | AuditAction,
        resource_type: str,
        resource_id: Optional[UUID] = None,
        metadata: dict[str, Any] = None,
        request: Optional[Request] = None,
    ) -> UUID:
        """Convenience method for admin actions."""
        return await self.log(
            action=action,
            resource_type=resource_type,
            actor_id=admin_id,
            actor_type=ActorType.ADMIN,
            resource_id=resource_id,
            metadata=metadata,
            request=request,
        )
    
    async def log_system_action(
        self,
        action: str | AuditAction,
        resource_type: str,
        resource_id: Optional[UUID] = None,
        metadata: dict[str, Any] = None,
    ) -> UUID:
        """Convenience method for system actions."""
        return await self.log(
            action=action,
            resource_type=resource_type,
            actor_id=None,
            actor_type=ActorType.SYSTEM,
            resource_id=resource_id,
            metadata=metadata,
        )
    
    async def get_logs(
        self,
        limit: int = 100,
        offset: int = 0,
    ) -> list[dict]:
        """Get paginated audit logs (admin only)."""
        db = get_database()
        rows = await db.fetch_all(
            query=GET_AUDIT_LOGS,
            values={"limit": limit, "offset": offset},
        )
        return [dict(row) for row in rows]
    
    async def get_logs_for_resource(
        self,
        resource_type: str,
        resource_id: UUID,
    ) -> list[dict]:
        """Get all audit logs for a specific resource."""
        db = get_database()
        rows = await db.fetch_all(
            query=GET_AUDIT_LOGS_FOR_RESOURCE,
            values={
                "resource_type": resource_type,
                "resource_id": str(resource_id),
            },
        )
        return [dict(row) for row in rows]


# Global service instance
_audit_service: Optional[AuditService] = None


def get_audit_service() -> AuditService:
    """Get the audit service singleton."""
    global _audit_service
    if _audit_service is None:
        _audit_service = AuditService()
    return _audit_service
