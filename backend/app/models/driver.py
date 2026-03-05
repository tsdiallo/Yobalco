import enum
import uuid
from datetime import UTC, datetime

from geoalchemy2 import Geometry
from sqlalchemy import (
    ARRAY, Boolean, DateTime, Enum, Float, ForeignKey,
    Integer, Numeric, SmallInteger, String, Text,
)
from sqlalchemy.dialects.postgresql import INET, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base


class DriverStatus(str, enum.Enum):
    offline = "offline"
    available = "available"
    busy = "busy"
    on_break = "on_break"


class VehicleType(str, enum.Enum):
    bicycle = "bicycle"
    motorcycle = "motorcycle"
    car = "car"
    minivan = "minivan"
    van = "van"


class VehicleStatus(str, enum.Enum):
    pending = "pending"
    approved = "approved"
    rejected = "rejected"
    suspended = "suspended"


class DriverProfile(Base):
    __tablename__ = "driver_profiles"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id"), unique=True, nullable=False
    )
    status: Mapped[DriverStatus] = mapped_column(
        Enum(DriverStatus), nullable=False, default=DriverStatus.offline
    )
    current_location: Mapped[object | None] = mapped_column(
        Geometry(geometry_type="POINT", srid=4326), nullable=True
    )
    last_location_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    heading: Mapped[float | None] = mapped_column(Float, nullable=True)
    speed: Mapped[float | None] = mapped_column(Float, nullable=True)

    # Ratings
    rating: Mapped[float] = mapped_column(Numeric(3, 2), default=5.00)
    total_ratings: Mapped[int] = mapped_column(Integer, default=0)
    total_rides: Mapped[int] = mapped_column(Integer, default=0)
    total_deliveries: Mapped[int] = mapped_column(Integer, default=0)

    # Financial
    wallet_balance: Mapped[int] = mapped_column(Integer, default=0)
    total_earned: Mapped[int] = mapped_column(Integer, default=0)

    # Availability
    active_modes: Mapped[list[str]] = mapped_column(
        ARRAY(String), default=["vtc"]
    )

    # Anti-fraud
    device_id: Mapped[str | None] = mapped_column(String(255), nullable=True)
    last_known_ip: Mapped[str | None] = mapped_column(INET, nullable=True)

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(UTC)
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(UTC),
        onupdate=lambda: datetime.now(UTC),
    )

    # Relations
    user: Mapped["User"] = relationship("User", back_populates="driver_profile")
    vehicles: Mapped[list["Vehicle"]] = relationship(
        back_populates="driver", cascade="all, delete-orphan"
    )


class Vehicle(Base):
    __tablename__ = "vehicles"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    driver_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("driver_profiles.id"), nullable=False
    )
    vehicle_type: Mapped[VehicleType] = mapped_column(Enum(VehicleType), nullable=False)
    make: Mapped[str] = mapped_column(String(100), nullable=False)
    model: Mapped[str] = mapped_column(String(100), nullable=False)
    year: Mapped[int | None] = mapped_column(Integer, nullable=True)
    color: Mapped[str | None] = mapped_column(String(50), nullable=True)
    plate_number: Mapped[str] = mapped_column(String(20), nullable=False)

    # Documents (encrypted S3 paths)
    registration_doc_enc: Mapped[str | None] = mapped_column(Text, nullable=True)
    insurance_doc_enc: Mapped[str | None] = mapped_column(Text, nullable=True)
    inspection_doc_enc: Mapped[str | None] = mapped_column(Text, nullable=True)

    # Capacity
    passenger_capacity: Mapped[int] = mapped_column(Integer, default=4)
    cargo_weight_kg: Mapped[float | None] = mapped_column(Numeric(8, 2), nullable=True)
    cargo_volume_m3: Mapped[float | None] = mapped_column(Numeric(8, 3), nullable=True)

    status: Mapped[VehicleStatus] = mapped_column(
        Enum(VehicleStatus), nullable=False, default=VehicleStatus.pending
    )
    approved_by: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id"), nullable=True
    )
    approved_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(UTC)
    )

    driver: Mapped["DriverProfile"] = relationship(back_populates="vehicles")


from app.models.user import User  # noqa: E402
