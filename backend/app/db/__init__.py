"""
Database Connection Management

Provides async database connection pool using the databases library.
"""

import asyncio
from contextlib import asynccontextmanager
from typing import AsyncGenerator, Optional

import asyncpg
from databases import Database
import structlog

from app.config import get_settings

logger = structlog.get_logger()
settings = get_settings()

# Global database instance
_database: Optional[Database] = None


def get_database() -> Database:
    """Get the database instance."""
    global _database
    if _database is None:
        _database = Database(
            settings.database_url,
            min_size=settings.db_pool_min_size,
            max_size=settings.db_pool_max_size,
            statement_cache_size=0,
        )
    return _database


async def connect_database() -> None:
    """Connect to the database."""
    db = get_database()
    if not db.is_connected:
        await db.connect()
        logger.info("database_connected", url=settings.database_url.split("@")[-1])


async def disconnect_database() -> None:
    """Disconnect from the database."""
    db = get_database()
    if db.is_connected:
        await db.disconnect()
        logger.info("database_disconnected")


@asynccontextmanager
async def get_db_connection() -> AsyncGenerator[Database, None]:
    """
    Get a database connection from the pool.
    
    Usage:
        async with get_db_connection() as db:
            result = await db.fetch_one(query)
    """
    db = get_database()
    if not db.is_connected:
        await connect_database()
    yield db


async def execute_query(query: str, values: dict = None):
    """Execute a query and return the result."""
    db = get_database()
    return await db.execute(query=query, values=values)


async def fetch_one(query: str, values: dict = None):
    """Fetch a single row."""
    db = get_database()
    return await db.fetch_one(query=query, values=values)


async def fetch_all(query: str, values: dict = None):
    """Fetch all rows."""
    db = get_database()
    return await db.fetch_all(query=query, values=values)


async def health_check() -> bool:
    """Check database connectivity."""
    try:
        db = get_database()
        result = await db.fetch_one("SELECT 1 as health")
        return result is not None
    except Exception as e:
        logger.error("database_health_check_failed", error=str(e))
        return False
