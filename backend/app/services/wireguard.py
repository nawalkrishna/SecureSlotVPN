"""
WireGuard Service

Manages WireGuard peer lifecycle via command-line interface.
Requires root/sudo access on the host Linux system.
"""

import asyncio
import base64
import io
import subprocess
from dataclasses import dataclass
from typing import Optional

import qrcode
import structlog
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.x25519 import X25519PrivateKey

from app.config import get_settings

logger = structlog.get_logger()
settings = get_settings()


@dataclass
class WireGuardKeyPair:
    """A WireGuard keypair."""
    private_key: str
    public_key: str


@dataclass
class WireGuardPeer:
    """Information about a WireGuard peer."""
    public_key: str
    allowed_ips: str
    endpoint: Optional[str] = None
    latest_handshake: Optional[int] = None
    transfer_rx: Optional[int] = None
    transfer_tx: Optional[int] = None


@dataclass
class WireGuardServer:
    """Server configuration needed for client config generation."""
    public_key: str
    endpoint: str
    internal_ip: str
    dns_servers: list[str]
    allowed_ips: str


class WireGuardService:
    """
    Service for managing WireGuard peers.
    
    All operations are performed by shelling out to the `wg` command.
    This requires appropriate permissions (root or CAP_NET_ADMIN).
    """
    
    def __init__(
        self,
        interface: str = None,
        wg_binary: str = None,
        use_sudo: bool = None,
    ):
        self.interface = interface or settings.wg_interface
        self.wg_binary = wg_binary or settings.wg_binary
        self.use_sudo = use_sudo if use_sudo is not None else settings.wg_use_sudo
    
    async def _run_command(
        self,
        args: list[str],
        check: bool = True,
    ) -> subprocess.CompletedProcess:
        """
        Run a shell command asynchronously.
        
        Args:
            args: Command arguments
            check: Raise exception on non-zero exit
            
        Returns:
            CompletedProcess result
        """
        if self.use_sudo:
            args = ["sudo"] + args
        
        logger.debug("wireguard_command", args=args)
        
        try:
            # Run command in executor to avoid blocking
            loop = asyncio.get_event_loop()
            result = await loop.run_in_executor(
                None,
                lambda: subprocess.run(
                    args,
                    capture_output=True,
                    text=True,
                    timeout=30,
                )
            )
            
            if check and result.returncode != 0:
                logger.error(
                    "wireguard_command_failed",
                    args=args,
                    returncode=result.returncode,
                    stderr=result.stderr,
                )
                raise RuntimeError(
                    f"WireGuard command failed: {result.stderr}"
                )
            
            return result
            
        except subprocess.TimeoutExpired:
            logger.error("wireguard_command_timeout", args=args)
            raise RuntimeError("WireGuard command timed out")
    
    @staticmethod
    def generate_keypair() -> WireGuardKeyPair:
        """
        Generate a new WireGuard keypair using cryptography library.
        
        This is done in pure Python without shelling out.
        
        Returns:
            WireGuardKeyPair with base64-encoded keys
        """
        # Generate X25519 private key
        private_key = X25519PrivateKey.generate()
        
        # Get raw bytes
        private_bytes = private_key.private_bytes(
            encoding=serialization.Encoding.Raw,
            format=serialization.PrivateFormat.Raw,
            encryption_algorithm=serialization.NoEncryption(),
        )
        
        public_bytes = private_key.public_key().public_bytes(
            encoding=serialization.Encoding.Raw,
            format=serialization.PublicFormat.Raw,
        )
        
        # Base64 encode (WireGuard format)
        private_b64 = base64.b64encode(private_bytes).decode("ascii")
        public_b64 = base64.b64encode(public_bytes).decode("ascii")
        
        return WireGuardKeyPair(
            private_key=private_b64,
            public_key=public_b64,
        )
    
    async def add_peer(
        self,
        public_key: str,
        allowed_ips: str,
    ) -> bool:
        """
        Add a peer to the WireGuard interface.
        
        Args:
            public_key: Client's public key
            allowed_ips: CIDR ranges allowed for this peer (e.g., "10.0.0.5/32")
            
        Returns:
            True if successful
        """
        args = [
            self.wg_binary,
            "set",
            self.interface,
            "peer",
            public_key,
            "allowed-ips",
            allowed_ips,
        ]
        
        await self._run_command(args)
        
        logger.info(
            "wireguard_peer_added",
            interface=self.interface,
            public_key=public_key[:20] + "...",
            allowed_ips=allowed_ips,
        )
        
        return True
    
    async def remove_peer(self, public_key: str) -> bool:
        """
        Remove a peer from the WireGuard interface.
        
        Args:
            public_key: Client's public key to remove
            
        Returns:
            True if successful
        """
        args = [
            self.wg_binary,
            "set",
            self.interface,
            "peer",
            public_key,
            "remove",
        ]
        
        await self._run_command(args)
        
        logger.info(
            "wireguard_peer_removed",
            interface=self.interface,
            public_key=public_key[:20] + "...",
        )
        
        return True
    
    async def list_peers(self) -> list[WireGuardPeer]:
        """
        List all peers on the WireGuard interface.
        
        Returns:
            List of WireGuardPeer objects
        """
        args = [self.wg_binary, "show", self.interface, "dump"]
        result = await self._run_command(args, check=False)
        
        if result.returncode != 0:
            logger.warning(
                "wireguard_list_peers_failed",
                stderr=result.stderr,
            )
            return []
        
        peers = []
        lines = result.stdout.strip().split("\n")
        
        # Skip first line (interface info)
        for line in lines[1:]:
            parts = line.split("\t")
            if len(parts) >= 4:
                peer = WireGuardPeer(
                    public_key=parts[0],
                    endpoint=parts[2] if parts[2] != "(none)" else None,
                    allowed_ips=parts[3],
                    latest_handshake=int(parts[4]) if len(parts) > 4 and parts[4] != "0" else None,
                    transfer_rx=int(parts[5]) if len(parts) > 5 else None,
                    transfer_tx=int(parts[6]) if len(parts) > 6 else None,
                )
                peers.append(peer)
        
        return peers
    
    async def peer_exists(self, public_key: str) -> bool:
        """Check if a peer exists on the interface."""
        peers = await self.list_peers()
        return any(p.public_key == public_key for p in peers)
    
    async def get_interface_public_key(self) -> Optional[str]:
        """Get the server's public key."""
        args = [self.wg_binary, "show", self.interface, "public-key"]
        result = await self._run_command(args, check=False)
        
        if result.returncode != 0:
            return None
        
        return result.stdout.strip()
    
    def generate_client_config(
        self,
        private_key: str,
        client_ip: str,
        server: WireGuardServer,
    ) -> str:
        """
        Generate a WireGuard client configuration file.
        
        Args:
            private_key: Client's private key
            client_ip: Assigned client IP (e.g., "10.0.0.5/32")
            server: Server configuration
            
        Returns:
            WireGuard config file content
        """
        # Ensure IP has CIDR notation
        if "/" not in client_ip:
            client_ip = f"{client_ip}/32"
        
        dns_str = ", ".join(server.dns_servers)
        
        config = f"""[Interface]
PrivateKey = {private_key}
Address = {client_ip}
DNS = {dns_str}

[Peer]
PublicKey = {server.public_key}
Endpoint = {server.endpoint}
AllowedIPs = {server.allowed_ips}
PersistentKeepalive = 25
"""
        
        return config
    
    @staticmethod
    def generate_qr_code(config: str) -> str:
        """
        Generate a QR code for the WireGuard config.
        
        Args:
            config: WireGuard configuration content
            
        Returns:
            Base64-encoded PNG image
        """
        qr = qrcode.QRCode(
            version=1,
            error_correction=qrcode.constants.ERROR_CORRECT_L,
            box_size=10,
            border=4,
        )
        qr.add_data(config)
        qr.make(fit=True)
        
        img = qr.make_image(fill_color="black", back_color="white")
        
        # Convert to base64
        buffer = io.BytesIO()
        img.save(buffer, format="PNG")
        buffer.seek(0)
        
        return base64.b64encode(buffer.read()).decode("ascii")


# Global service instance
_wireguard_service: Optional[WireGuardService] = None


def get_wireguard_service() -> WireGuardService:
    """Get the WireGuard service singleton."""
    global _wireguard_service
    if _wireguard_service is None:
        _wireguard_service = WireGuardService()
    return _wireguard_service
