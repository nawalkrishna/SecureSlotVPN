"""
Unit Tests - Audit Models

Tests for audit logging models.
"""

import pytest
from datetime import datetime, timezone
from uuid import uuid4
import os

# Set environment variables BEFORE imports
os.environ.setdefault("SUPABASE_URL", "http://localhost:54321")
os.environ.setdefault("SUPABASE_ANON_KEY", "test-anon-key")
os.environ.setdefault("SUPABASE_SERVICE_ROLE_KEY", "test-service-key")
os.environ.setdefault("SUPABASE_JWT_SECRET", "test-jwt-secret-at-least-32-characters-long")
os.environ.setdefault("DATABASE_URL", "postgresql://test:test@localhost/test")
os.environ.setdefault("ENCRYPTION_KEY", "0" * 64)
os.environ.setdefault("WG_INTERFACE", "wg0")
os.environ.setdefault("APP_ENV", "development")
os.environ.setdefault("DEBUG", "true")

from app.models.audit import ActorType, AuditAction, AuditLogCreate, AuditLogResponse


class TestAuditModels:
    """Tests for audit log Pydantic models."""
    
    def test_actor_types(self):
        """Actor types should have correct values."""
        assert ActorType.USER.value == "user"
        assert ActorType.ADMIN.value == "admin"
        assert ActorType.SYSTEM.value == "system"
    
    def test_audit_actions(self):
        """Audit actions should include key operations."""
        assert AuditAction.SLOT_CREATED.value == "slot.created"
        assert AuditAction.SESSION_ACTIVATED.value == "session.activated"
        assert AuditAction.SESSION_REVOKED.value == "session.revoked"
    
    def test_audit_log_create(self):
        """AuditLogCreate should validate correctly."""
        log = AuditLogCreate(
            actor_type=ActorType.USER,
            actor_id=uuid4(),
            action="slot.created",  # Note: action is str, not AuditAction
            resource_type="time_slot",
            resource_id=uuid4(),
            metadata={"purpose": "testing"},
        )
        
        assert log.actor_type == ActorType.USER
        assert log.action == "slot.created"
        assert log.metadata["purpose"] == "testing"
    
    def test_audit_log_optional_fields(self):
        """Optional fields should work correctly."""
        log = AuditLogCreate(
            actor_type=ActorType.SYSTEM,
            actor_id=None,  # Explicitly set
            action="session.expired",
            resource_type="vpn_session",
            resource_id=uuid4(),
        )
        
        assert log.actor_id is None
        assert log.ip_address is None
    
    def test_audit_log_response(self):
        """AuditLogResponse should parse correctly."""
        now = datetime.now(timezone.utc)
        data = {
            "id": str(uuid4()),
            "actor_id": str(uuid4()),
            "actor_type": "user",
            "action": "slot.created",
            "resource_type": "time_slot",
            "resource_id": str(uuid4()),
            "metadata": {"key": "value"},
            "ip_address": "192.168.1.1",
            "user_agent": "TestAgent/1.0",
            "created_at": now.isoformat(),
        }
        
        log = AuditLogResponse(**data)
        
        assert log.actor_type == ActorType.USER
        assert log.action == "slot.created"
        assert log.metadata["key"] == "value"
