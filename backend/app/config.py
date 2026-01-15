"""
Application Configuration

Loads settings from environment variables with validation.
"""

from functools import lru_cache
from typing import List
from pydantic import field_validator
from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    """Application settings loaded from environment."""
    
    # Application
    app_name: str = "SecureSlotVPN"
    app_env: str = "development"
    debug: bool = False
    log_level: str = "INFO"
    instance_id: str = "backend-1"
    
    # Server
    host: str = "0.0.0.0"
    port: int = 8000
    cors_origins: str = "http://localhost:3000,http://localhost:5173"
    
    # Supabase
    supabase_url: str
    supabase_anon_key: str
    supabase_service_role_key: str
    supabase_jwt_secret: str
    
    # Database
    database_url: str
    db_pool_min_size: int = 5
    db_pool_max_size: int = 20
    
    # WireGuard
    wg_interface: str = "wg0"
    wg_server_id: str = ""
    wg_binary: str = "/usr/bin/wg"
    wg_quick_binary: str = "/usr/bin/wg-quick"
    wg_use_sudo: bool = True
    
    # Security
    encryption_key: str
    jwt_algorithm: str = "HS256"
    
    # Scheduler
    scheduler_enabled: bool = True
    scheduler_activation_interval: int = 30
    scheduler_expiration_interval: int = 30
    scheduler_reconciliation_interval: int = 300
    scheduler_lock_ttl: int = 60
    
    # Rate Limiting
    max_slots_per_user_per_day: int = 5
    max_active_sessions_per_user: int = 1
    max_slot_duration_hours: int = 24
    min_slot_duration_minutes: int = 15
    
    @field_validator("cors_origins", mode="before")
    @classmethod
    def parse_cors_origins(cls, v: str) -> str:
        """Keep as string, will be parsed when needed."""
        return v
    
    @property
    def cors_origins_list(self) -> List[str]:
        """Parse CORS origins into a list."""
        return [origin.strip() for origin in self.cors_origins.split(",")]
    
    @property
    def is_production(self) -> bool:
        """Check if running in production mode."""
        return self.app_env.lower() == "production"
    
    class Config:
        env_file = ".env"
        env_file_encoding = "utf-8"
        case_sensitive = False


@lru_cache()
def get_settings() -> Settings:
    """
    Get cached settings instance.
    
    Uses lru_cache to ensure settings are only loaded once.
    """
    return Settings()
