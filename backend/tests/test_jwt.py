"""
Unit Tests - JWT Validation

Tests for JWT token validation including expired and malformed tokens.
"""

import pytest
from datetime import datetime, timedelta, timezone
import os

# MUST set environment variables BEFORE any app imports
os.environ["SUPABASE_URL"] = "http://localhost:54321"
os.environ["SUPABASE_ANON_KEY"] = "test-anon-key"
os.environ["SUPABASE_SERVICE_ROLE_KEY"] = "test-service-key"
os.environ["SUPABASE_JWT_SECRET"] = "test-jwt-secret-at-least-32-characters-long"
os.environ["DATABASE_URL"] = "postgresql://test:test@localhost/test"
os.environ["ENCRYPTION_KEY"] = "0" * 64
os.environ["WG_INTERFACE"] = "wg0"
os.environ["APP_ENV"] = "development"
os.environ["DEBUG"] = "true"

from jose import jwt
from fastapi import HTTPException

# NOW import app modules (after env vars are set)
from app.auth.jwt import verify_token, TokenPayload
from app.config import get_settings

# Get the actual secret from settings to use in tests
settings = get_settings()
JWT_SECRET = settings.supabase_jwt_secret


def create_token(payload: dict) -> str:
    """Helper to create JWT tokens for testing."""
    return jwt.encode(payload, JWT_SECRET, algorithm="HS256")


class TestJWTValidation:
    """Tests for JWT token validation."""
    
    def test_valid_token(self):
        """Valid token should be accepted."""
        payload = {
            "sub": "user-123",
            "email": "test@example.com",
            "user_metadata": {"role": "user"},
            "exp": (datetime.now(timezone.utc) + timedelta(hours=1)).timestamp(),
            "aud": "authenticated",
        }
        token = create_token(payload)
        
        result = verify_token(token)
        
        assert result.user_id == "user-123"
        assert result.email == "test@example.com"
        assert result.role == "user"
        assert not result.is_admin
    
    def test_admin_token(self):
        """Admin token should have admin role."""
        payload = {
            "sub": "admin-456",
            "email": "admin@example.com",
            "user_metadata": {"role": "admin"},
            "exp": (datetime.now(timezone.utc) + timedelta(hours=1)).timestamp(),
            "aud": "authenticated",
        }
        token = create_token(payload)
        
        result = verify_token(token)
        
        assert result.role == "admin"
        assert result.is_admin
    
    def test_expired_token(self):
        """Expired token should be rejected."""
        payload = {
            "sub": "user-123",
            "email": "test@example.com",
            "exp": (datetime.now(timezone.utc) - timedelta(hours=1)).timestamp(),
            "aud": "authenticated",
        }
        token = create_token(payload)
        
        with pytest.raises(HTTPException) as exc_info:
            verify_token(token)
        
        assert exc_info.value.status_code == 401
    
    def test_malformed_token(self):
        """Malformed token should be rejected."""
        with pytest.raises(HTTPException) as exc_info:
            verify_token("not.a.valid.jwt")
        
        assert exc_info.value.status_code == 401
    
    def test_missing_subject(self):
        """Token without subject should be rejected."""
        payload = {
            "email": "test@example.com",
            "exp": (datetime.now(timezone.utc) + timedelta(hours=1)).timestamp(),
            "aud": "authenticated",
        }
        token = create_token(payload)
        
        with pytest.raises(HTTPException) as exc_info:
            verify_token(token)
        
        assert exc_info.value.status_code == 401


class TestTokenPayload:
    """Tests for TokenPayload class."""
    
    def test_is_admin_property(self):
        """is_admin should work correctly."""
        admin = TokenPayload(sub="admin-1", role="admin")
        user = TokenPayload(sub="user-1", role="user")
        default = TokenPayload(sub="default-1")
        
        assert admin.is_admin
        assert not user.is_admin
        assert not default.is_admin
    
    def test_is_expired_property(self):
        """is_expired should work correctly."""
        future = TokenPayload(
            sub="user-1",
            exp=int((datetime.now(timezone.utc) + timedelta(hours=1)).timestamp()),
        )
        past = TokenPayload(
            sub="user-1",
            exp=int((datetime.now(timezone.utc) - timedelta(hours=1)).timestamp()),
        )
        no_exp = TokenPayload(sub="user-1")
        
        assert not future.is_expired
        assert past.is_expired
        assert no_exp.is_expired
