"""
Service OTP : génération, stockage, vérification.
Utilisé pour : login, pickup livraison, dropoff livraison, covoiturage embarquement.
"""
from datetime import UTC, datetime, timedelta
from uuid import UUID

import httpx
from sqlalchemy import and_, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.security import generate_otp, hash_otp, verify_otp
from app.models.user import OtpCode


class OtpError(Exception):
    pass


class OtpInvalidError(OtpError):
    pass


class OtpExpiredError(OtpError):
    pass


class OtpMaxAttemptsError(OtpError):
    pass


class OtpService:
    def __init__(self, db: AsyncSession):
        self.db = db

    async def create_and_send_otp(
        self,
        phone: str,
        purpose: str,
        reference_id: UUID | None = None,
        length: int = 6,
    ) -> str:
        """Crée un OTP, le hash et l'envoie par SMS. Retourne le code (pour tests)."""
        # Invalider les OTPs précédents pour ce téléphone/purpose
        await self.db.execute(
            update(OtpCode)
            .where(
                and_(
                    OtpCode.phone == phone,
                    OtpCode.purpose == purpose,
                    OtpCode.is_used.is_(False),
                )
            )
            .values(is_used=True)
        )

        code = generate_otp(length)
        expires_at = datetime.now(UTC) + timedelta(minutes=settings.otp_expire_minutes)

        otp_record = OtpCode(
            phone=phone,
            purpose=purpose,
            reference_id=reference_id,
            code_hash=hash_otp(code),
            max_attempts=settings.otp_max_attempts,
            expires_at=expires_at,
        )
        self.db.add(otp_record)
        await self.db.flush()

        # Envoi SMS
        await self._send_sms(phone, code, purpose)

        return code  # Retourné uniquement pour les tests/dev

    async def verify_otp(
        self,
        phone: str,
        purpose: str,
        code: str,
        reference_id: UUID | None = None,
    ) -> bool:
        """Vérifie un OTP. Lève une exception si invalide/expiré/max attempts."""
        stmt = select(OtpCode).where(
            and_(
                OtpCode.phone == phone,
                OtpCode.purpose == purpose,
                OtpCode.is_used.is_(False),
                OtpCode.expires_at > datetime.now(UTC),
            )
        )
        if reference_id:
            stmt = stmt.where(OtpCode.reference_id == reference_id)

        result = await self.db.execute(stmt.order_by(OtpCode.created_at.desc()).limit(1))
        otp_record = result.scalar_one_or_none()

        if otp_record is None:
            raise OtpExpiredError("OTP expired or not found")

        if otp_record.attempts >= otp_record.max_attempts:
            raise OtpMaxAttemptsError("Maximum OTP attempts exceeded")

        # Incrémenter attempts
        otp_record.attempts += 1

        if not verify_otp(code, otp_record.code_hash):
            await self.db.flush()
            raise OtpInvalidError("Invalid OTP code")

        otp_record.is_used = True
        await self.db.flush()
        return True

    async def verify_delivery_otp(
        self,
        delivery_id: UUID,
        otp_hash: str,
        provided_code: str,
    ) -> bool:
        """Vérifie l'OTP pickup/dropoff d'une livraison (hash stocké sur la livraison)."""
        from app.core.security import verify_otp as _verify
        if not _verify(provided_code, otp_hash):
            raise OtpInvalidError("Invalid delivery OTP")
        return True

    async def _send_sms(self, phone: str, code: str, purpose: str) -> None:
        """Envoie le SMS via le provider configuré."""
        message = self._format_message(code, purpose)

        if settings.sms_provider == "termii":
            await self._send_via_termii(phone, message)
        else:
            # Log en dev
            import structlog
            log = structlog.get_logger()
            log.info("SMS OTP (dev)", phone=phone, code=code, purpose=purpose)

    def _format_message(self, code: str, purpose: str) -> str:
        messages = {
            "login": f"YobalCo: Votre code de connexion est {code}. Valide {settings.otp_expire_minutes} min.",
            "pickup": f"YobalCo: Code de collecte colis: {code}. Donnez-le au coursier.",
            "dropoff": f"YobalCo: Code de livraison: {code}. Donnez-le pour recevoir votre colis.",
            "carpool": f"YobalCo: Code embarquement covoiturage: {code}.",
        }
        return messages.get(purpose, f"YobalCo: Code: {code}")

    async def _send_via_termii(self, phone: str, message: str) -> None:
        payload = {
            "to": phone,
            "from": settings.sms_sender_id,
            "sms": message,
            "type": "plain",
            "channel": "generic",
            "api_key": settings.sms_api_key,
        }
        try:
            async with httpx.AsyncClient(timeout=10.0) as client:
                await client.post("https://api.ng.termii.com/api/sms/send", json=payload)
        except Exception:
            pass  # SMS best-effort, ne pas bloquer le flux
