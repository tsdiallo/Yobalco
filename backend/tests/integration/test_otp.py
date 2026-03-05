"""Tests OTP — pickup/dropoff livraison."""
import uuid
from unittest.mock import AsyncMock, patch

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import generate_otp, hash_otp, verify_otp
from app.models.delivery import Delivery, DeliveryStatus, ParcelSize
from app.models.user import User
from app.services.otp import OtpExpiredError, OtpInvalidError, OtpMaxAttemptsError, OtpService
from tests.conftest import auth_headers, pending_delivery


@pytest.mark.asyncio
class TestOtpService:
    async def test_generate_otp_length(self):
        otp = generate_otp(6)
        assert len(otp) == 6
        assert otp.isdigit()

    async def test_generate_otp_4_digits(self):
        otp = generate_otp(4)
        assert len(otp) == 4
        assert otp.isdigit()

    async def test_hash_and_verify_otp(self):
        otp = "123456"
        hashed = hash_otp(otp)
        assert verify_otp(otp, hashed)
        assert not verify_otp("wrong", hashed)

    async def test_create_otp_stores_in_db(self, db: AsyncSession, client_user: User):
        with patch.object(OtpService, "_send_sms", new_callable=AsyncMock):
            service = OtpService(db)
            code = await service.create_and_send_otp(
                phone=client_user.phone,
                purpose="login",
            )
        assert len(code) == 6
        assert code.isdigit()

    async def test_verify_otp_success(self, db: AsyncSession, client_user: User):
        with patch.object(OtpService, "_send_sms", new_callable=AsyncMock):
            service = OtpService(db)
            code = await service.create_and_send_otp(
                phone=client_user.phone,
                purpose="login",
            )
            result = await service.verify_otp(
                phone=client_user.phone,
                purpose="login",
                code=code,
            )
        assert result is True

    async def test_verify_wrong_otp_raises(self, db: AsyncSession, client_user: User):
        with patch.object(OtpService, "_send_sms", new_callable=AsyncMock):
            service = OtpService(db)
            await service.create_and_send_otp(
                phone=client_user.phone,
                purpose="login",
            )
            with pytest.raises(OtpInvalidError):
                await service.verify_otp(
                    phone=client_user.phone,
                    purpose="login",
                    code="000000",
                )

    async def test_otp_invalid_after_used(self, db: AsyncSession, client_user: User):
        """Un OTP ne peut être utilisé qu'une seule fois."""
        with patch.object(OtpService, "_send_sms", new_callable=AsyncMock):
            service = OtpService(db)
            code = await service.create_and_send_otp(
                phone=client_user.phone,
                purpose="login",
            )
            # Première utilisation : OK
            await service.verify_otp(phone=client_user.phone, purpose="login", code=code)

            # Deuxième utilisation : doit échouer
            with pytest.raises((OtpInvalidError, OtpExpiredError)):
                await service.verify_otp(
                    phone=client_user.phone, purpose="login", code=code
                )


@pytest.mark.asyncio
class TestDeliveryOtp:
    async def test_verify_pickup_otp_correct(self, db: AsyncSession):
        """Vérification OTP pickup avec le bon code."""
        from app.services.otp import OtpService
        pickup_otp = "4321"
        service = OtpService(db)
        result = await service.verify_delivery_otp(
            delivery_id=uuid.uuid4(),
            otp_hash=hash_otp(pickup_otp),
            provided_code=pickup_otp,
        )
        assert result is True

    async def test_verify_pickup_otp_wrong(self, db: AsyncSession):
        """Mauvais code OTP pickup → exception."""
        from app.services.otp import OtpService, OtpInvalidError
        service = OtpService(db)
        with pytest.raises(OtpInvalidError):
            await service.verify_delivery_otp(
                delivery_id=uuid.uuid4(),
                otp_hash=hash_otp("4321"),
                provided_code="9999",
            )

    async def test_delivery_pickup_otp_via_api(
        self,
        client,
        pending_delivery: Delivery,
        driver_user,
    ):
        """Test de bout en bout : le coursier vérifie l'OTP pickup via l'API."""
        driver_u, driver, vehicle = driver_user

        # Simuler que le coursier a accepté la livraison
        from sqlalchemy import select
        from app.core.database import AsyncSessionLocal
        async with AsyncSessionLocal() as s:
            result = await s.execute(
                select(Delivery).where(Delivery.id == pending_delivery.id)
            )
            d = result.scalar_one()
            d.courier_id = driver.id
            d.status = DeliveryStatus.courier_accepted
            await s.commit()

        response = await client.post(
            f"/v1/deliveries/{pending_delivery.id}/verify-pickup-otp",
            json={"otp": pending_delivery._test_pickup_otp},
            headers=auth_headers(driver_u),
        )
        assert response.status_code == 200
        data = response.json()
        assert data["status"] == DeliveryStatus.in_transit.value

    async def test_delivery_dropoff_otp_wrong_via_api(
        self,
        client,
        pending_delivery: Delivery,
        driver_user,
    ):
        """Mauvais OTP dropoff → 400 OTP_INVALID."""
        driver_u, driver, vehicle = driver_user

        async with __import__("app.core.database", fromlist=["AsyncSessionLocal"]).AsyncSessionLocal() as s:
            from sqlalchemy import select
            result = await s.execute(select(Delivery).where(Delivery.id == pending_delivery.id))
            d = result.scalar_one()
            d.courier_id = driver.id
            d.status = DeliveryStatus.in_transit
            await s.commit()

        response = await client.post(
            f"/v1/deliveries/{pending_delivery.id}/verify-dropoff-otp",
            json={"otp": "0000"},  # Mauvais OTP
            headers=auth_headers(driver_u),
        )
        assert response.status_code == 400
        assert response.json()["detail"]["error_code"] == "OTP_INVALID"
