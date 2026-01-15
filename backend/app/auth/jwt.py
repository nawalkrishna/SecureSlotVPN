"""
JWT Validation for Supabase Auth

Validates JWT tokens issued by Supabase and extracts user claims.
"""

from datetime import datetime, timezone
from typing import Optional

from fastapi import HTTPException, Request, status
from jose import JWTError, jwt
import structlog

from app.config import get_settings

logger = structlog.get_logger()
settings = get_settings()


class TokenPayload:
    """Parsed JWT token payload."""
    
    def __init__(
        self,
        sub: str,
        email: Optional[str] = None,
        role: Optional[str] = None,
        exp: Optional[int] = None,
        aud: Optional[str] = None,
        iat: Optional[int] = None,
    ):
        self.sub = sub  # User ID
        self.user_id = sub
        self.email = email
        self.role = role or "user"
        self.exp = exp
        self.aud = aud
        self.iat = iat
    
    @property
    def is_admin(self) -> bool:
        """Check if user has admin role."""
        return self.role == "admin"
    
    @property
    def is_expired(self) -> bool:
        """Check if token is expired."""
        if self.exp is None:
            return True
        return datetime.now(timezone.utc).timestamp() > self.exp


def extract_token(request: Request) -> Optional[str]:
    """
    Extract JWT token from Authorization header.
    
    Expects: Authorization: Bearer <token>
    """
    auth_header = request.headers.get("Authorization")
    if not auth_header:
        return None
    
    parts = auth_header.split()
    if len(parts) != 2 or parts[0].lower() != "bearer":
        return None
    
    return parts[1]


# Caching JWKS
_jwks: Optional[dict] = None
_jwks_last_fetch: float = 0
JWKS_CACHE_TTL = 3600  # 1 hour

async def get_jwks() -> dict:
    """Fetch JWKS from Supabase."""
    global _jwks, _jwks_last_fetch
    
    now = time.time()
    if _jwks is None or now - _jwks_last_fetch > JWKS_CACHE_TTL:
        jwks_url = f"{settings.supabase_url}/auth/v1/jwks.json"
        try:
            async with httpx.AsyncClient() as client:
                response = await client.get(jwks_url)
                response.raise_for_status()
                _jwks = response.json()
                _jwks_last_fetch = now
                logger.info("jwks_fetched", url=jwks_url)
        except Exception as e:
            logger.error("jwks_fetch_failed", error=str(e))
            if _jwks is None:
                return {"keys": []}
    return _jwks


async def verify_token(token: str) -> TokenPayload:
    """
    Verify and decode a Supabase JWT token.
    
    Supports both HS256 (symmetric secret) and RS256 (JWKS public key).
    
    Args:
        token: JWT token string
        
    Returns:
        TokenPayload: Decoded and verified token payload
        
    Raises:
        HTTPException: If token is invalid or expired
    """
    try:
        # Debugging: Try to get header and payload manually
        import base64
        import json
        header = {}
        payload_unsafe = {}
        try:
            parts = token.split('.')
            if len(parts) > 1:
                header_json = base64.b64decode(parts[0] + '==').decode('utf-8')
                header = json.loads(header_json)
                payload_json = base64.b64decode(parts[1] + '==').decode('utf-8')
                payload_unsafe = json.loads(payload_json)
        except Exception:
            pass
            
        header_alg = header.get("alg", "HS256")
        
        # Verify based on algorithm
        if header_alg.startswith("HS"):
            # Symmetric verification
            payload = jwt.decode(
                token,
                settings.supabase_jwt_secret,
                algorithms=["HS256", "HS384", "HS512"],
                audience="authenticated",
            )
        elif header_alg.startswith("RS"):
            # Asymmetric verification (JWKS)
            jwks_data = await get_jwks()
            
            # Find the correct key in JWKS
            kid = header.get("kid")
            public_key = None
            if kid and "keys" in jwks_data:
                for key in jwks_data["keys"]:
                    if key.get("kid") == kid:
                        public_key = key
                        break
            
            if not public_key:
                logger.warning("jwks_key_not_found", kid=kid)
                # Try with full JWKS as fallback if jose supports it, or raise
                payload = jwt.decode(
                    token,
                    jwks_data,
                    algorithms=["RS256", "RS384", "RS512"],
                    audience="authenticated",
                )
            else:
                payload = jwt.decode(
                    token,
                    public_key,
                    algorithms=["RS256", "RS384", "RS512"],
                    audience="authenticated",
                )
        else:
            # Fallback/Unknown
            payload = jwt.decode(
                token,
                settings.supabase_jwt_secret,
                algorithms=["HS256", "HS384", "HS512", "RS256", "RS384", "RS512", "none"],
                audience="authenticated",
            )
        
        # Extract claims
        sub = payload.get("sub")
        if not sub:
            logger.warning("jwt_missing_sub", payload=payload)
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid token: missing subject",
            )
        
        # Get role from user_metadata or app_metadata
        user_metadata = payload.get("user_metadata", {})
        app_metadata = payload.get("app_metadata", {})
        role = user_metadata.get("role") or app_metadata.get("role") or "user"
        
        token_payload = TokenPayload(
            sub=sub,
            email=payload.get("email"),
            role=role,
            exp=payload.get("exp"),
            aud=payload.get("aud"),
            iat=payload.get("iat"),
        )
        
        # Check expiration
        if token_payload.is_expired:
            logger.warning("jwt_expired", user_id=sub)
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Token has expired",
            )
        
        return token_payload
        
    except JWTError as e:
        # Re-fetch header for logging if decode failed
        import base64
        import json
        header = {}
        try:
            parts = token.split('.')
            if len(parts) > 0:
                header_json = base64.b64decode(parts[0] + '==').decode('utf-8')
                header = json.loads(header_json)
        except Exception:
            pass
            
        logger.warning("jwt_verification_failed", error=str(e), header=header)
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=f"Invalid token: {str(e)}",
        )


def decode_token_unsafe(token: str) -> dict:
    """
    Decode token without verification (for debugging only).
    """
    try:
        import base64
        import json
        parts = token.split('.')
        if len(parts) > 1:
            payload_json = base64.b64decode(parts[1] + '==').decode('utf-8')
            return json.loads(payload_json)
        return {}
    except Exception:
        return {}
