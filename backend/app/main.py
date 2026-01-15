"""
SecureSlotVPN Backend - Main Application

FastAPI application with lifespan events for startup/shutdown.
"""

from contextlib import asynccontextmanager
from typing import AsyncGenerator

from fastapi import FastAPI, Request, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
import structlog

from app.api.router import api_router, api_v1_router
from app.config import get_settings
from app.db import connect_database, disconnect_database, health_check
from app.middleware.rate_limit import setup_rate_limiting
from app.middleware.metrics import setup_metrics
from app.scheduler.jobs import start_scheduler, stop_scheduler
from app.scheduler.reconciler import startup_reconciliation

# Configure structured logging
structlog.configure(
    processors=[
        structlog.stdlib.filter_by_level,
        structlog.stdlib.add_logger_name,
        structlog.stdlib.add_log_level,
        structlog.processors.TimeStamper(fmt="iso"),
        structlog.processors.JSONRenderer(),
    ],
    wrapper_class=structlog.stdlib.BoundLogger,
    context_class=dict,
    logger_factory=structlog.stdlib.LoggerFactory(),
    cache_logger_on_first_use=True,
)

logger = structlog.get_logger()
settings = get_settings()


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncGenerator[None, None]:
    """
    Application lifespan events.
    
    Startup:
    1. Connect to database
    2. Run startup reconciliation (ensure WireGuard state matches DB)
    3. Start scheduler
    
    Shutdown:
    1. Stop scheduler
    2. Disconnect from database
    """
    # Startup
    logger.info(
        "application_starting",
        app_name=settings.app_name,
        env=settings.app_env,
        instance_id=settings.instance_id,
    )
    
    # Connect to database
    await connect_database()
    
    # Run startup reconciliation
    # This ensures WireGuard peers match database state after a restart
    try:
        await startup_reconciliation()
    except Exception as e:
        logger.error("startup_reconciliation_failed", error=str(e))
        # Continue anyway - scheduler will reconcile later
    
    # Start scheduler
    await start_scheduler()
    
    logger.info("application_started")
    
    yield
    
    # Shutdown
    logger.info("application_stopping")
    
    await stop_scheduler()
    await disconnect_database()
    
    logger.info("application_stopped")


# Create FastAPI application
app = FastAPI(
    title=settings.app_name,
    description="Time-based VPN access control system with WireGuard",
    version="1.0.0",
    docs_url="/docs" if settings.debug else None,
    redoc_url="/redoc" if settings.debug else None,
    lifespan=lifespan,
)

# Setup rate limiting
setup_rate_limiting(app)

# Setup Prometheus metrics
if settings.is_production or settings.debug:
    setup_metrics(app)

# CORS middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# Include API routers (both versioned and unversioned for backward compatibility)
app.include_router(api_router)      # /api/...
app.include_router(api_v1_router)   # /api/v1/...


# Health check endpoint
@app.get("/health", tags=["Health"])
async def health():
    """Health check endpoint."""
    db_healthy = await health_check()
    
    if not db_healthy:
        return JSONResponse(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            content={
                "status": "unhealthy",
                "database": "disconnected",
            },
        )
    
    return {
        "status": "healthy",
        "database": "connected",
        "instance_id": settings.instance_id,
        "version": "1.0.0",
    }


# Root endpoint
@app.get("/", tags=["Root"])
async def root():
    """Root endpoint with API info."""
    return {
        "name": settings.app_name,
        "version": "1.0.0",
        "docs": "/docs" if settings.debug else "disabled",
        "api_versions": ["v1"],
    }


# Global exception handler
@app.exception_handler(Exception)
async def global_exception_handler(request: Request, exc: Exception):
    """Handle unhandled exceptions."""
    logger.error(
        "unhandled_exception",
        path=request.url.path,
        method=request.method,
        error=str(exc),
        exc_info=True,
    )
    
    # Don't expose internal errors in production
    if settings.is_production:
        return JSONResponse(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            content={"detail": "Internal server error"},
        )
    else:
        return JSONResponse(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            content={"detail": str(exc)},
        )


if __name__ == "__main__":
    import uvicorn
    
    uvicorn.run(
        "app.main:app",
        host=settings.host,
        port=settings.port,
        reload=settings.debug,
    )
