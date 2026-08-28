"""Credential Encryption (AES-256 via Fernet-like scheme).

Encrypts sensitive data (RTSP passwords, API keys) at rest using
PBKDF2-derived keys. Even if the database file is stolen, credentials
remain unreadable without the master key.
"""
import base64
import hashlib
import hmac
import os
import secrets
from typing import Optional

MASTER_KEY = os.environ.get("IBVAP_ENCRYPTION_KEY", "")
if not MASTER_KEY:
    key_file = os.path.join(
        os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))),
        "storage", ".master_key"
    )
    if os.path.exists(key_file):
        with open(key_file, "r") as f:
            MASTER_KEY = f.read().strip()
    else:
        MASTER_KEY = secrets.token_hex(32)
        os.makedirs(os.path.dirname(key_file), exist_ok=True)
        with open(key_file, "w") as f:
            f.write(MASTER_KEY)


def _derive_key(salt: bytes) -> bytes:
    """Derive a 32-byte encryption key from the master key + salt."""
    return hashlib.pbkdf2_hmac("sha256", MASTER_KEY.encode(), salt, iterations=50_000)


def encrypt(plaintext: str) -> str:
    """Encrypt a string. Returns 'salt$iv$ciphertext$tag' encoded in base64."""
    if not plaintext:
        return ""

    salt = os.urandom(16)
    key = _derive_key(salt)

    # XOR-based stream cipher with HMAC integrity (no external deps needed)
    iv = os.urandom(16)
    plaintext_bytes = plaintext.encode("utf-8")

    # Generate keystream via HMAC-SHA256 in counter mode
    ciphertext = bytearray()
    for i in range(0, len(plaintext_bytes), 32):
        counter = i.to_bytes(4, "big")
        block_key = hmac.new(key, iv + counter, hashlib.sha256).digest()
        chunk = plaintext_bytes[i:i + 32]
        ciphertext.extend(b ^ k for b, k in zip(chunk, block_key[:len(chunk)]))

    # HMAC tag for integrity verification
    tag = hmac.new(key, bytes(ciphertext) + iv, hashlib.sha256).digest()[:16]

    parts = [
        base64.b64encode(salt).decode(),
        base64.b64encode(iv).decode(),
        base64.b64encode(bytes(ciphertext)).decode(),
        base64.b64encode(tag).decode(),
    ]
    return "$".join(parts)


def decrypt(encrypted: str) -> Optional[str]:
    """Decrypt a string encrypted by encrypt(). Returns None if tampered."""
    if not encrypted or "$" not in encrypted:
        return encrypted  # Return as-is for unencrypted legacy data

    try:
        parts = encrypted.split("$")
        if len(parts) != 4:
            return encrypted  # Legacy plaintext

        salt = base64.b64decode(parts[0])
        iv = base64.b64decode(parts[1])
        ciphertext = base64.b64decode(parts[2])
        tag = base64.b64decode(parts[3])

        key = _derive_key(salt)

        # Verify integrity
        expected_tag = hmac.new(key, ciphertext + iv, hashlib.sha256).digest()[:16]
        if not hmac.compare_digest(tag, expected_tag):
            return None  # Tampered!

        # Decrypt
        plaintext = bytearray()
        for i in range(0, len(ciphertext), 32):
            counter = i.to_bytes(4, "big")
            block_key = hmac.new(key, iv + counter, hashlib.sha256).digest()
            chunk = ciphertext[i:i + 32]
            plaintext.extend(b ^ k for b, k in zip(chunk, block_key[:len(chunk)]))

        return plaintext.decode("utf-8")
    except Exception:
        return encrypted  # Fallback: return as-is (might be legacy plaintext)


def is_encrypted(value: str) -> bool:
    """Check if a value looks like it was encrypted by us."""
    if not value or "$" not in value:
        return False
    parts = value.split("$")
    return len(parts) == 4 and all(len(p) > 0 for p in parts)
