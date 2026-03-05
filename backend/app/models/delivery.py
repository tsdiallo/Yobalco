import enum
import uuid
from datetime import UTC, datetime

from geoalchemy2 import Geometry
from sqlalchemy import (
    Boolean, DateTime, Enum, ForeignKey, Integer,
    Numeric, SmallInteger, String, Text,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base


class ParcelSize(str, enum.Enum):
    small = "small"
    medium = "medium"
    large = "large"


class DeliveryStatus(str, enum.Enum):
    pending = "pending"
    matched = "matched"
    courier_accepted = "courier_accepted"
    pickup_otp_verified = "pickup_otp_verified"
    in_transit = "in_transit"
    dropoff_otp_verified = "dropoff_otp_verified"
    delivered = "delivered"
    failed = "failed"
    cancelled = "cancelled"


class Delivery(Base):
    __tablename__ = "deliveries"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    sender_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id"), nullable=False
    )
    courier_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("driver_profiles.id"), nullable=True
    )
    vehicle_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("vehicles.id"), nullable=True
    )

    # Addresses
    pickup_address: Mapped[str] = mapped_column(Text, nullable=False)
    pickup_location: Mapped[object] = mapped_column(
        Geometry(geometry_type="POINT", srid=4326), nullable=False
    )
    pickup_contact_name: Mapped[str] = mapped_column(Text, nullable=False)
    pickup_contact_phone: Mapped[str] = mapped_column(String(20), nullable=False)

    dropoff_address: Mapped[str] = mapped_column(Text, nullable=False)
    dropoff_location: Mapped[object] = mapped_column(
        Geometry(geometry_type="POINT", srid=4326), nullable=False
    )
    dropoff_contact_name: Mapped[str] = mapped_column(Text, nullable=False)
    dropoff_contact_phone: Mapped[str] = mapped_column(String(20), nullable=False)

    # Parcel
    parcel_size: Mapped[ParcelSize] = mapped_column(Enum(ParcelSize), nullable=False)
    parcel_weight_kg: Mapped[float | None] = mapped_column(Numeric(8, 2), nullable=True)
    parcel_volume_m3: Mapped[float | None] = mapped_column(Numeric(8, 3), nullable=True)
    parcel_category: Mapped[str | None] = mapped_column(String(100), nullable=True)
    parcel_description: Mapped[str | None] = mapped_column(Text, nullable=True)
    parcel_instructions: Mapped[str | None] = mapped_column(Text, nullable=True)
    parcel_photo_url: Mapped[str | None] = mapped_column(Text, nullable=True)
    declared_value: Mapped[int | None] = mapped_column(Integer, nullable=True)
    is_fragile: Mapped[bool] = mapped_column(Boolean, default=False)

    # Route
    osrm_route: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    estimated_distance_m: Mapped[int | None] = mapped_column(Integer, nullable=True)
    estimated_duration_s: Mapped[int | None] = mapped_column(Integer, nullable=True)

    # Pricing
    base_price: Mapped[int] = mapped_column(Integer, nullable=False)
    final_price: Mapped[int | None] = mapped_column(Integer, nullable=True)
    insurance_fee: Mapped[int] = mapped_column(Integer, default=0)
    platform_fee: Mapped[int] = mapped_column(Integer, default=0)

    # OTP security (hashed)
    pickup_otp_hash: Mapped[str] = mapped_column(Text, nullable=False)
    dropoff_otp_hash: Mapped[str] = mapped_column(Text, nullable=False)

    # Status
    status: Mapped[DeliveryStatus] = mapped_column(
        Enum(DeliveryStatus), nullable=False, default=DeliveryStatus.pending
    )

    # Timestamps
    matched_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    courier_accepted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    pickup_verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    transit_started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    delivered_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    failed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    fail_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    cancelled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    cancel_reason: Mapped[str | None] = mapped_column(Text, nullable=True)

    # Ratings
    sender_rating: Mapped[int | None] = mapped_column(SmallInteger, nullable=True)
    courier_rating: Mapped[int | None] = mapped_column(SmallInteger, nullable=True)

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(UTC)
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(UTC),
        onupdate=lambda: datetime.now(UTC),
    )

    events: Mapped[list["DeliveryEvent"]] = relationship(back_populates="delivery")


class DeliveryEvent(Base):
    __tablename__ = "delivery_events"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    delivery_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("deliveries.id"), nullable=False
    )
    event_type: Mapped[str] = mapped_column(String(50), nullable=False)
    actor_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id"), nullable=True
    )
    actor_role: Mapped[str | None] = mapped_column(String(20), nullable=True)
    payload: Mapped[dict] = mapped_column(JSONB, default=dict)
    location: Mapped[object | None] = mapped_column(
        Geometry(geometry_type="POINT", srid=4326), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(UTC)
    )

    delivery: Mapped["Delivery"] = relationship(back_populates="events")
