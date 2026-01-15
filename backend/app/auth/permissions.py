"""
Permission Dependencies

FastAPI dependencies for role-based access control.
"""

from fastapi import Depends, HTTPException, Request, status
import structlog

from app.auth.jwt import TokenPayload, extract_token, verify_token

logger = structlog.get_logger()


async def get_current_user(request: Request) -> TokenPayload:
    """
    Dependency to get the current authenticated user.
    
    Usage:
        @router.get("/me")
        async def get_me(user: TokenPayload = Depends(get_current_user)):
            return {"user_id": user.user_id}
    """
    token = extract_token(request)
    
    if not token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Not authenticated",
            headers={"WWW-Authenticate": "Bearer"},
        )
    
    return await verify_token(token)


async def get_current_user_optional(request: Request) -> TokenPayload | None:
    """
    Optional authentication - returns None if not authenticated.
    
    Usage for endpoints that work with or without auth.
    """
    token = extract_token(request)
    
    if not token:
        return None
    
    try:
        return await verify_token(token)
    except HTTPException:
        return None


async def require_admin(user: TokenPayload = Depends(get_current_user)) -> TokenPayload:
    """
    Dependency to require admin role.
    
    Usage:
        @router.post("/admin/revoke")
        async def admin_revoke(admin: TokenPayload = Depends(require_admin)):
            ...
    """
    if not user.is_admin:
        logger.warning("admin_access_denied", user_id=user.user_id, role=user.role)
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Admin access required",
        )
    
    return user


class RoleChecker:
    """
    Flexible role checking dependency.
    
    Usage:
        @router.get("/data")
        async def get_data(user: TokenPayload = Depends(RoleChecker(["admin", "operator"]))):
            ...
    """
    
    def __init__(self, allowed_roles: list[str]):
        self.allowed_roles = allowed_roles
    
    async def __call__(self, user: TokenPayload = Depends(get_current_user)) -> TokenPayload:
        if user.role not in self.allowed_roles:
            logger.warning(
                "role_access_denied",
                user_id=user.user_id,
                role=user.role,
                required=self.allowed_roles,
            )
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Required role: {', '.join(self.allowed_roles)}",
            )
        return user
