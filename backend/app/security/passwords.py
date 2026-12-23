import hashlib
import secrets
import bcrypt


def hash_password(password: str) -> str:
    """Hash a plain-text password using bcrypt."""
    salt = bcrypt.gensalt(rounds=12)
    return bcrypt.hashpw(password.encode("utf-8"), salt).decode("utf-8")


def verify_password(plain_password: str, hashed_password: str) -> bool:
    """Verify a plain-text password against a stored bcrypt hash."""
    try:
        return bcrypt.checkpw(
            plain_password.encode("utf-8"),
            hashed_password.encode("utf-8"),
        )
    except ValueError:
        return False


def generate_secure_token(prefix: str = "bg") -> str:
    """Generate a high-entropy random token (used for device auth and resets)."""
    return f"{prefix}_{secrets.token_urlsafe(32)}"


def hash_token(raw_token: str) -> str:
    """Return a SHA-256 hex digest of a token so raw tokens are never stored."""
    return hashlib.sha256(raw_token.encode("utf-8")).hexdigest()
