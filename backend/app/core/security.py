import hashlib
import hmac
import secrets
from datetime import UTC, datetime, timedelta

from cryptography.fernet import Fernet
from jose import JWTError, jwt
from passlib.context import CryptContext

from app.core.config import settings

pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")

# Fernet pour chiffrement AES des données KYC
_fernet_key = settings.encryption_key.encode()[:32].ljust(32, b"=")
import base64
_fernet = Fernet(base64.urlsafe_b64encode(_fernet_key))


# ============================================================
# HASHING
# ============================================================

def hash_password(password: str) -> str:
    return pwd_context.hash(password)


def verify_password(plain: str, hashed: str) -> bool:
    return pwd_context.verify(plain, hashed)


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def hash_otp(otp: str) -> str:
    return pwd_context.hash(otp)


def verify_otp(plain: str, hashed: str) -> bool:
    return pwd_context.verify(plain, hashed)


# ============================================================
# JWT
# ============================================================

def create_access_token(
    subject: str,
    role: str,
    extra: dict | None = None,
    expires_delta: timedelta | None = None,
) -> str:
    expire = datetime.now(UTC) + (
        expires_delta or timedelta(minutes=settings.access_token_expire_minutes)
    )
    payload = {
        "sub": subject,
        "role": role,
        "exp": expire,
        "iat": datetime.now(UTC),
        "type": "access",
        **(extra or {}),
    }
    return jwt.encode(payload, settings.jwt_secret_key, algorithm=settings.jwt_algorithm)


def create_refresh_token() -> str:
    return secrets.token_urlsafe(64)


def decode_access_token(token: str) -> dict:
    try:
        payload = jwt.decode(
            token,
            settings.jwt_secret_key,
            algorithms=[settings.jwt_algorithm],
        )
        if payload.get("type") != "access":
            raise JWTError("Not an access token")
        return payload
    except JWTError as e:
        raise ValueError(f"Invalid token: {e}") from e


# ============================================================
# CHIFFREMENT KYC (AES via Fernet)
# ============================================================

def encrypt_sensitive(data: str) -> str:
    return _fernet.encrypt(data.encode()).decode()


def decrypt_sensitive(encrypted: str) -> str:
    return _fernet.decrypt(encrypted.encode()).decode()


# ============================================================
# WEBHOOK SIGNATURE VERIFICATION
# ============================================================

def verify_wave_signature(payload: bytes, signature: str) -> bool:
    expected = hmac.new(
        settings.wave_webhook_secret.encode(),
        payload,
        hashlib.sha256,
    ).hexdigest()
    return hmac.compare_digest(expected, signature)


def generate_idempotency_key(user_id: str, reference_id: str, method: str) -> str:
    raw = f"{user_id}:{reference_id}:{method}:{datetime.now(UTC).date()}"
    return hashlib.sha256(raw.encode()).hexdigest()[:32]


# ============================================================
# OTP GENERATION
# ============================================================

def generate_otp(length: int = 6) -> str:
    return "".join([str(secrets.randbelow(10)) for _ in range(length)])


def generate_share_token() -> str:
    return secrets.token_urlsafe(32)
