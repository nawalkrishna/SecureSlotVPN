"""
Rate Limiting Middleware

Protects API endpoints from abuse using SlowAPI.
"""

from slowapi import Limiter, _rate_limit_exceeded_handler
from slowapi.util import get_remote_address
from slowapi.errors import RateLimitExceeded
from fastapi import Request

from app.config import get_settings

settings = get_settings()


def get_user_identifier(request: Request) -> str:
    """
    Get rate limit key based on user or IP.
    
    Authenticated users are limited by user ID.
    Anonymous requests are limited by IP.
    """
    # Try to get user from auth header
    auth_header = request.headers.get("Authorization", "")
    if auth_header.startswith("Bearer "):
        # Use a hash of the token as identifier
        # In production, you'd decode and use user_id
        return f"user:{hash(auth_header)}"
    
    # Fall back to IP address
    return get_remote_address(request)


# Create limiter instance
limiter = Limiter(
    key_func=get_user_identifier,
    default_limits=["100/minute"],
    storage_uri="memory://",  # Use Redis in production: "redis://localhost:6379"
)


# Rate limit configurations for different endpoints
RATE_LIMITS = {
    "slots_create": "10/minute",      # Slot booking
    "slots_list": "60/minute",        # Reading slots
    "sessions_config": "30/minute",   # Config download
    "admin_revoke": "20/minute",      # Admin actions
    "auth": "5/minute",               # Auth attempts (handled by Supabase)
}


def setup_rate_limiting(app):
    """Configure rate limiting on the FastAPI app."""
    app.state.limiter = limiter
    app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)
