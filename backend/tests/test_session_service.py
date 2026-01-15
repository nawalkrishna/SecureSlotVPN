"""
Unit Tests - Session Service

Tests for VPN session activation and revocation.
"""

import pytest
from datetime import datetime, timedelta, timezone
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

from app.models.vpn_session import SessionState, SessionResponse


class TestSessionModels:
    """Tests for VPN session Pydantic models."""
    
    def test_session_state_values(self):
        """Session states should have correct values."""
        assert SessionState.PENDING.value == "pending"
        assert SessionState.ACTIVE.value == "active"
        assert SessionState.EXPIRED.value == "expired"
        assert SessionState.REVOKED.value == "revoked"
    
    def test_session_response_model(self):
        """SessionResponse should parse correctly."""
        now = datetime.now(timezone.utc)
        data = {
            "id": str(uuid4()),
            "slot_id": str(uuid4()),
            "wg_server_id": str(uuid4()),
            "public_key": "test_public_key",
            "assigned_ip": "10.0.0.5",
            "state": "active",
            "created_at": now.isoformat(),
            "activated_at": now.isoformat(),
            "expires_at": (now + timedelta(hours=1)).isoformat(),
            "revoked_at": None,
            "revoke_reason": None,
            "config_downloaded_at": None,
        }
        
        session = SessionResponse(**data)
        
        assert session.state == SessionState.ACTIVE
        assert session.public_key == "test_public_key"
        assert session.assigned_ip == "10.0.0.5"
    
    def test_active_session_state(self):
        """Active state should parse correctly."""
        now = datetime.now(timezone.utc)
        
        # Active session
        active_data = {
            "id": str(uuid4()),
            "slot_id": str(uuid4()),
            "wg_server_id": str(uuid4()),
            "public_key": "test_key",
            "assigned_ip": "10.0.0.5",
            "state": "active",
            "created_at": now.isoformat(),
            "activated_at": now.isoformat(),
            "expires_at": (now + timedelta(hours=1)).isoformat(),
            "revoked_at": None,
            "revoke_reason": None,
            "config_downloaded_at": None,
        }
        active_session = SessionResponse(**active_data)
        assert active_session.state == SessionState.ACTIVE
        
    def test_expired_session_state(self):
        """Expired state should parse correctly."""
        now = datetime.now(timezone.utc)
        expired_data = {
            "id": str(uuid4()),
            "slot_id": str(uuid4()),
            "wg_server_id": str(uuid4()),
            "public_key": "test_key",
            "assigned_ip": "10.0.0.5",
            "state": "expired",
            "created_at": now.isoformat(),
            "activated_at": now.isoformat(),
            "expires_at": (now - timedelta(hours=1)).isoformat(),
            "revoked_at": None,
            "revoke_reason": None,
            "config_downloaded_at": None,
        }
        expired_session = SessionResponse(**expired_data)
        assert expired_session.state == SessionState.EXPIRED
        
    def test_revoked_session_state(self):
        """Revoked state should parse correctly."""
        now = datetime.now(timezone.utc)
        revoked_data = {
            "id": str(uuid4()),
            "slot_id": str(uuid4()),
            "wg_server_id": str(uuid4()),
            "public_key": "test_key",
            "assigned_ip": "10.0.0.5",
            "state": "revoked",
            "created_at": now.isoformat(),
            "activated_at": now.isoformat(),
            "expires_at": (now + timedelta(hours=1)).isoformat(),
            "revoked_at": now.isoformat(),
            "revoke_reason": "Admin override",
            "config_downloaded_at": None,
        }
        revoked_session = SessionResponse(**revoked_data)
        assert revoked_session.state == SessionState.REVOKED
        assert revoked_session.revoke_reason == "Admin override"
