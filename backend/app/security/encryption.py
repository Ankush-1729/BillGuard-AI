import json
from cryptography.fernet import Fernet, InvalidToken
from app.core.config import get_settings


def _get_fernet() -> Fernet:
    key = get_settings().CREDENTIALS_ENCRYPTION_KEY.encode("utf-8")
    return Fernet(key)


def encrypt_secret(plaintext: str) -> str:
    """Encrypt a sensitive string (RTSP URL or POS API credential) at rest."""
    return _get_fernet().encrypt(plaintext.encode("utf-8")).decode("utf-8")


def decrypt_secret(ciphertext: str) -> str:
    """Decrypt a stored Fernet ciphertext; raises ValueError if invalid."""
    try:
        return _get_fernet().decrypt(ciphertext.encode("utf-8")).decode("utf-8")
    except InvalidToken as exc:
        raise ValueError("Unable to decrypt stored credential.") from exc


def encrypt_json(payload: dict) -> str:
    return encrypt_secret(json.dumps(payload))


def decrypt_json(ciphertext: str) -> dict:
    return json.loads(decrypt_secret(ciphertext))


def encrypt_bytes(plaintext_bytes: bytes) -> bytes:
    """Encrypt binary data (visitor photo JPEG bytes) using Fernet at rest."""
    return _get_fernet().encrypt(plaintext_bytes)


def decrypt_bytes(ciphertext_bytes: bytes) -> bytes:
    """Decrypt Fernet-encrypted binary data; raises ValueError if invalid or tampered."""
    try:
        return _get_fernet().decrypt(ciphertext_bytes)
    except InvalidToken as exc:
        raise ValueError("Unable to decrypt stored binary artifact.") from exc
