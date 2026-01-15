"""
WireGuard Server Models

Pydantic models for WireGuard server management.
"""

from datetime import datetime
from typing import Optional
from uuid import UUID

from pydantic import BaseModel, Field


class WGServerResponse(BaseModel):
    """Response model for WireGuard server info (public data only)."""
    id: UUID
    name: str
    hostname: str
    public_key: str
    endpoint: str
    dns_servers: list[str] = Field(default_factory=lambda: ["1.1.1.1", "8.8.8.8"])
    allowed_ips: str = "0.0.0.0/0, ::/0"
    is_active: bool
    
    class Config:
        from_attributes = True


class WGServerCreate(BaseModel):
    """Admin model for creating a WireGuard server."""
    name: str = Field(..., min_length=1, max_length=100)
    hostname: str
    public_key: str
    endpoint: str
    internal_ip: str
    ip_pool_cidr: str
    ip_pool_start: str
    ip_pool_end: str
    dns_servers: list[str] = Field(default_factory=lambda: ["1.1.1.1", "8.8.8.8"])
    allowed_ips: str = "0.0.0.0/0, ::/0"
    max_peers: int = 250


class WGServerStats(BaseModel):
    """Server statistics for admin dashboard."""
    id: UUID
    name: str
    hostname: str
    is_active: bool
    max_peers: int
    current_peer_count: int
    available_slots: int
    
    @property
    def utilization_percent(self) -> float:
        if self.max_peers == 0:
            return 0
        return (self.current_peer_count / self.max_peers) * 100
