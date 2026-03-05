"""Routes d'authentification — OTP SMS + JWT."""
from datetime import UTC, datetime, timedelta
from typing import Annotated

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Request, status
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.database import get_db
from app.core.deps import CurrentUser, get_redis
from app.core.security import (
    create_access_token, create_refresh_token, hash_token, decode_access_token
)
from app.models.user import OtpCode, RefreshToken, User, UserRole, UserStatus
from app.services.otp import OtpService

router = APIRouter(prefix="/auth", tags=["auth"])


class RequestOtpBody(BaseModel):
    phone: str = Field(..., pattern=r"^\+\d{10,15}$")


class VerifyOtpBody(BaseModel):
    phone: str
    code: str
    device_id: str
    device_info: dict | None = None
    role: UserRole = UserRole.client


class RefreshBody(BaseModel):
    refresh_token: str
    device_id: str


@router.post("/request-otp", status_code=200)
async def request_otp(
    body: RequestOtpBody,
    db: AsyncSession = Depends(get_db),
    redis=Depends(get_redis),
):
    # Rate limiting : max 3 OTPs par téléphone par minute
    rate_key = f"otp_rate:{body.phone}"
    count = await redis.incr(rate_key)
    if count == 1:
        await redis.expire(rate_key, 60)
    if count > 3:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Trop de tentatives. Réessayez dans 1 minute.",
            headers={"Retry-After": "60"},
        )

    otp_service = OtpService(db)
    await otp_service.create_and_send_otp(
        phone=body.phone,
        purpose="login",
    )
    await db.commit()

    return {
        "message": "Code OTP envoyé par SMS",
        "expires_in": settings.otp_expire_minutes * 60,
    }


@router.post("/verify-otp", status_code=200)
async def verify_otp(
    body: VerifyOtpBody,
    request: Request,
    db: AsyncSession = Depends(get_db),
):
    otp_service = OtpService(db)
    try:
        await otp_service.verify_otp(
            phone=body.phone,
            purpose="login",
            code=body.code,
        )
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e)) from e

    # Créer ou récupérer l'utilisateur
    result = await db.execute(select(User).where(User.phone == body.phone))
    user = result.scalar_one_or_none()

    if user is None:
        user = User(
            phone=body.phone,
            full_name="",  # À compléter lors du setup profil
            role=body.role,
            status=UserStatus.active,
        )
        db.add(user)
        await db.flush()
    else:
        user.last_login_at = datetime.now(UTC)

    # Révoquer les anciens tokens du device
    await db.execute(
        RefreshToken.__table__.update()
        .where(
            RefreshToken.user_id == user.id,
            RefreshToken.device_id == body.device_id,
            RefreshToken.is_revoked.is_(False),
        )
        .values(is_revoked=True)
    )

    # Créer les nouveaux tokens
    access_token = create_access_token(
        subject=str(user.id),
        role=user.role.value,
    )
    raw_refresh = create_refresh_token()
    refresh_record = RefreshToken(
        user_id=user.id,
        token_hash=hash_token(raw_refresh),
        device_id=body.device_id,
        device_info=body.device_info,
        ip_address=request.client.host if request.client else None,
        expires_at=datetime.now(UTC) + timedelta(days=settings.refresh_token_expire_days),
    )
    db.add(refresh_record)
    await db.commit()

    return {
        "access_token": access_token,
        "refresh_token": raw_refresh,
        "token_type": "bearer",
        "expires_in": settings.access_token_expire_minutes * 60,
        "user": {
            "id": str(user.id),
            "phone": user.phone,
            "full_name": user.full_name,
            "role": user.role.value,
            "status": user.status.value,
            "kyc_status": user.kyc_status.value,
        },
    }


@router.post("/refresh", status_code=200)
async def refresh_token(
    body: RefreshBody,
    db: AsyncSession = Depends(get_db),
):
    token_hash = hash_token(body.refresh_token)
    result = await db.execute(
        select(RefreshToken).where(
            RefreshToken.token_hash == token_hash,
            RefreshToken.device_id == body.device_id,
            RefreshToken.is_revoked.is_(False),
            RefreshToken.expires_at > datetime.now(UTC),
        )
    )
    token_record = result.scalar_one_or_none()

    if not token_record:
        raise HTTPException(status_code=401, detail="Invalid or expired refresh token")

    # Rotation : invalider l'ancien, créer un nouveau
    token_record.is_revoked = True

    result = await db.execute(select(User).where(User.id == token_record.user_id))
    user = result.scalar_one()

    new_access = create_access_token(subject=str(user.id), role=user.role.value)
    new_raw_refresh = create_refresh_token()
    new_refresh_record = RefreshToken(
        user_id=user.id,
        token_hash=hash_token(new_raw_refresh),
        device_id=body.device_id,
        expires_at=datetime.now(UTC) + timedelta(days=settings.refresh_token_expire_days),
    )
    db.add(new_refresh_record)
    await db.commit()

    return {
        "access_token": new_access,
        "refresh_token": new_raw_refresh,
        "token_type": "bearer",
        "expires_in": settings.access_token_expire_minutes * 60,
    }


@router.post("/logout", status_code=204)
async def logout(
    body: RefreshBody,
    db: AsyncSession = Depends(get_db),
):
    token_hash = hash_token(body.refresh_token)
    result = await db.execute(
        select(RefreshToken).where(RefreshToken.token_hash == token_hash)
    )
    record = result.scalar_one_or_none()
    if record:
        record.is_revoked = True
        await db.commit()
