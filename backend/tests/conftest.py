"""Configuration des tests — fixtures partagées."""
import asyncio
from collections.abc import AsyncGenerator
from unittest.mock import AsyncMock, patch
import uuid

import pytest
import pytest_asyncio
from httpx import AsyncClient, ASGITransport
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.core.database import Base, get_db
from app.core.security import create_access_token, hash_otp
from app.main import app
from app.models.delivery import Delivery, DeliveryStatus, ParcelSize
from app.models.driver import DriverProfile, DriverStatus, Vehicle, VehicleStatus, VehicleType
from app.models.payment import Payment, PaymentMethod, PaymentStatus
from app.models.ride import Ride, RideCategory, RideStatus
from app.models.user import User, UserRole, UserStatus

# ============================================================
# Base de données de test (SQLite en mémoire pour rapidité)
# ============================================================

TEST_DATABASE_URL = "sqlite+aiosqlite:///:memory:"

test_engine = create_async_engine(
    TEST_DATABASE_URL,
    connect_args={"check_same_thread": False},
)
TestSessionLocal = async_sessionmaker(
    bind=test_engine,
    class_=AsyncSession,
    expire_on_commit=False,
)


@pytest.fixture(scope="session")
def event_loop():
    loop = asyncio.new_event_loop()
    yield loop
    loop.close()


@pytest_asyncio.fixture(scope="session", autouse=True)
async def create_tables():
    async with test_engine.begin() as conn:
        # SQLite ne supporte pas PostGIS — on mock les colonnes géographiques
        await conn.run_sync(Base.metadata.create_all)
    yield
    async with test_engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)


@pytest_asyncio.fixture
async def db() -> AsyncGenerator[AsyncSession, None]:
    async with TestSessionLocal() as session:
        yield session
        await session.rollback()


@pytest_asyncio.fixture
async def client(db: AsyncSession) -> AsyncGenerator[AsyncClient, None]:
    async def override_get_db():
        yield db

    app.dependency_overrides[get_db] = override_get_db

    async with AsyncClient(
        transport=ASGITransport(app=app),
        base_url="http://test",
    ) as c:
        yield c

    app.dependency_overrides.clear()


# ============================================================
# FIXTURES MÉTIER
# ============================================================

@pytest_asyncio.fixture
async def client_user(db: AsyncSession) -> User:
    user = User(
        id=uuid.uuid4(),
        phone="+221771111111",
        full_name="Aminata Diallo",
        role=UserRole.client,
        status=UserStatus.active,
    )
    db.add(user)
    await db.commit()
    return user


@pytest_asyncio.fixture
async def driver_user(db: AsyncSession) -> tuple[User, DriverProfile, Vehicle]:
    user = User(
        id=uuid.uuid4(),
        phone="+221770000001",
        full_name="Moussa Fall",
        role=UserRole.driver,
        status=UserStatus.active,
    )
    db.add(user)
    await db.flush()

    driver = DriverProfile(
        id=uuid.uuid4(),
        user_id=user.id,
        status=DriverStatus.available,
        rating=4.8,
        wallet_balance=0,
        active_modes=["vtc", "p2p"],
    )
    db.add(driver)
    await db.flush()

    vehicle = Vehicle(
        id=uuid.uuid4(),
        driver_id=driver.id,
        vehicle_type=VehicleType.car,
        make="Toyota",
        model="Corolla",
        year=2020,
        plate_number="DK-1234-AB",
        passenger_capacity=4,
        status=VehicleStatus.approved,
        is_active=True,
        cargo_weight_kg=50.0,
    )
    db.add(vehicle)
    await db.commit()
    return user, driver, vehicle


@pytest_asyncio.fixture
async def admin_user(db: AsyncSession) -> User:
    user = User(
        id=uuid.uuid4(),
        phone="+221780000001",
        full_name="Admin YobalCo",
        role=UserRole.admin,
        status=UserStatus.active,
    )
    db.add(user)
    await db.commit()
    return user


def make_token(user: User) -> str:
    return create_access_token(subject=str(user.id), role=user.role.value)


def auth_headers(user: User) -> dict:
    return {"Authorization": f"Bearer {make_token(user)}"}


@pytest_asyncio.fixture
async def pending_delivery(
    db: AsyncSession, client_user: User, driver_user: tuple
) -> Delivery:
    _, driver, vehicle = driver_user
    pickup_otp = "1234"
    dropoff_otp = "5678"

    delivery = Delivery(
        id=uuid.uuid4(),
        sender_id=client_user.id,
        pickup_address="Plateau, Dakar",
        pickup_contact_name="Aminata",
        pickup_contact_phone="+221771111111",
        dropoff_address="Sacré-Cœur, Dakar",
        dropoff_contact_name="Mariama",
        dropoff_contact_phone="+221772222222",
        parcel_size=ParcelSize.small,
        base_price=250_000,  # 2500 FCFA
        pickup_otp_hash=hash_otp(pickup_otp),
        dropoff_otp_hash=hash_otp(dropoff_otp),
        status=DeliveryStatus.pending,
    )
    db.add(delivery)
    await db.commit()
    # Stocker les OTPs en clair pour les tests
    delivery._test_pickup_otp = pickup_otp
    delivery._test_dropoff_otp = dropoff_otp
    return delivery


@pytest_asyncio.fixture
async def escrow_payment(
    db: AsyncSession, pending_delivery: Delivery, client_user: User
) -> Payment:
    payment = Payment(
        id=uuid.uuid4(),
        idempotency_key=f"test-{uuid.uuid4()}",
        reference_type="delivery",
        reference_id=pending_delivery.id,
        payer_id=client_user.id,
        amount=250_000,
        currency="XOF",
        payment_method=PaymentMethod.wave,
        provider="wave",
        provider_tx_id="wave_test_123",
        status=PaymentStatus.captured,
        is_escrow=True,
        driver_share=200_000,
        platform_fee=50_000,
    )
    db.add(payment)
    await db.commit()
    return payment
