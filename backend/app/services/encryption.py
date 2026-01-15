"""
Encryption Utilities

Handles encryption/decryption of sensitive data like private keys.
"""

import base64
import secrets
from typing import Optional

from cryptography.fernet import Fernet
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.kdf.pbkdf2 import PBKDF2HMAC

from app.config import get_settings

settings = get_settings()


def _derive_key(encryption_key: str) -> bytes:
    """
    Derive a Fernet-compatible key from the encryption key.
    
    Fernet requires exactly 32 bytes, URL-safe base64-encoded.
    """
    # Use a fixed salt (key is already high-entropy)
    salt = b"secureslot_vpn_key_derivation_v1"
    
    kdf = PBKDF2HMAC(
        algorithm=hashes.SHA256(),
        length=32,
        salt=salt,
        iterations=100000,
    )
    
    key = kdf.derive(encryption_key.encode())
    return base64.urlsafe_b64encode(key)


def get_fernet() -> Fernet:
    """Get Fernet instance with derived key."""
    key = _derive_key(settings.encryption_key)
    return Fernet(key)


def encrypt_private_key(private_key: str) -> str:
    """
    Encrypt a WireGuard private key.
    
    Args:
        private_key: Base64-encoded WireGuard private key
        
    Returns:
        Encrypted and base64-encoded string
    """
    f = get_fernet()
    encrypted = f.encrypt(private_key.encode())
    return encrypted.decode()


def decrypt_private_key(encrypted_key: str) -> str:
    """
    Decrypt a WireGuard private key.
    
    Args:
        encrypted_key: Encrypted key from encrypt_private_key
        
    Returns:
        Original base64-encoded WireGuard private key
    """
    f = get_fernet()
    decrypted = f.decrypt(encrypted_key.encode())
    return decrypted.decode()


def generate_encryption_key() -> str:
    """
    Generate a new encryption key.
    
    Use this once during setup to generate the ENCRYPTION_KEY env var.
    
    Returns:
        64-character hex string (256 bits)
    """
    return secrets.token_hex(32)
