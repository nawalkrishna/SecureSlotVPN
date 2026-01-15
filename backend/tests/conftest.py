"""
Test Configuration

Set up test environment variables BEFORE importing app modules.
"""

import os
import pytest
import asyncio
from typing import Generator

# Set environment variables BEFORE any app imports
os.environ["SUPABASE_URL"] = "http://localhost:54321"
os.environ["SUPABASE_ANON_KEY"] = "test-anon-key"
os.environ["SUPABASE_SERVICE_ROLE_KEY"] = "test-service-key"
os.environ["SUPABASE_JWT_SECRET"] = "test-jwt-secret-at-least-32-characters"
os.environ["DATABASE_URL"] = "postgresql://test:test@localhost/test"
os.environ["ENCRYPTION_KEY"] = "0" * 64
os.environ["WG_INTERFACE"] = "wg0"
os.environ["APP_ENV"] = "development"
os.environ["DEBUG"] = "true"


@pytest.fixture(scope="session")
def event_loop() -> Generator:
    """Create an event loop for the test session."""
    loop = asyncio.get_event_loop_policy().new_event_loop()
    yield loop
    loop.close()
