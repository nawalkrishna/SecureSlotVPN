"""
Unit Tests - Slot Model Validation

Tests for Pydantic slot model validation rules.
These tests don't require app imports that need environment variables.
"""

import pytest
from datetime import datetime, timedelta, timezone
from pydantic import ValidationError

# Set environment variables BEFORE imports
import os
os.environ.setdefault("SUPABASE_URL", "http://localhost:54321")
os.environ.setdefault("SUPABASE_ANON_KEY", "test-anon-key")
os.environ.setdefault("SUPABASE_SERVICE_ROLE_KEY", "test-service-key")
os.environ.setdefault("SUPABASE_JWT_SECRET", "test-jwt-secret-at-least-32-characters")
os.environ.setdefault("DATABASE_URL", "postgresql://test:test@localhost/test")
os.environ.setdefault("ENCRYPTION_KEY", "0" * 64)
os.environ.setdefault("WG_INTERFACE", "wg0")
os.environ.setdefault("APP_ENV", "development")
os.environ.setdefault("DEBUG", "true")

from app.models.time_slot import SlotCreate


class TestSlotCreateValidation:
    """Tests for slot creation model validation."""
    
    def test_valid_slot(self):
        """Valid slot data should pass validation."""
        now = datetime.now(timezone.utc)
        slot = SlotCreate(
            start_time=now + timedelta(hours=1),
            end_time=now + timedelta(hours=2),
            purpose="Test access",
        )
        assert slot.start_time < slot.end_time
        assert slot.purpose == "Test access"
    
    def test_end_before_start_fails(self):
        """End time before start time should fail."""
        now = datetime.now(timezone.utc)
        with pytest.raises(ValueError, match="end_time must be after start_time"):
            SlotCreate(
                start_time=now + timedelta(hours=2),
                end_time=now + timedelta(hours=1),
            )
    
    def test_duration_too_short(self):
        """Duration less than 15 minutes should fail."""
        now = datetime.now(timezone.utc)
        with pytest.raises(ValueError, match="at least 15 minutes"):
            SlotCreate(
                start_time=now + timedelta(hours=1),
                end_time=now + timedelta(hours=1, minutes=10),
            )
    
    def test_duration_too_long(self):
        """Duration more than 24 hours should fail."""
        now = datetime.now(timezone.utc)
        with pytest.raises(ValueError, match="cannot exceed 24 hours"):
            SlotCreate(
                start_time=now + timedelta(hours=1),
                end_time=now + timedelta(hours=26),
            )
    
    def test_past_start_time(self):
        """Start time in the past should fail."""
        now = datetime.now(timezone.utc)
        with pytest.raises(ValueError, match="past"):
            SlotCreate(
                start_time=now - timedelta(hours=1),
                end_time=now + timedelta(hours=1),
            )
    
    def test_same_start_and_end(self):
        """Same start and end time should fail."""
        now = datetime.now(timezone.utc)
        time = now + timedelta(hours=1)
        with pytest.raises(ValueError, match="end_time must be after start_time"):
            SlotCreate(
                start_time=time,
                end_time=time,
            )
    
    def test_optional_purpose(self):
        """Purpose field should be optional."""
        now = datetime.now(timezone.utc)
        slot = SlotCreate(
            start_time=now + timedelta(hours=1),
            end_time=now + timedelta(hours=2),
        )
        assert slot.purpose is None
