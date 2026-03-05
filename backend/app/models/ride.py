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


class RideCategory(str, enum.Enum):
    eco = "eco"
    comfort = "comfort"
    van = "van"


class RideStatus(str, enum.Enum):
    requested = "requested"
    accepted = "accepted"
    driver_arrived = "driver_arrived"
    started = "started"
    completed = "completed"
    cancelled = "cancelled"


class RideCancelReason(str, enum.Enum):
    client_cancelled = "client_cancelled"
    driver_cancelled = "driver_cancelled"
    no_driver_found = "no_driver_found"
    payment_failed = "payment_failed"
    admin_cancelled = "admin_cancelled"


class Ride(Base):
    __tablename__ = "rides"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    client_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id"), nullable=False
    )
    driver_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("driver_profiles.id"), nullable=True
    )
    vehicle_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("vehicles.id"), nullable=True
    )

    # Category
    category: Mapped[RideCategory] = mapped_column(
        Enum(RideCategory), nullable=False, default=RideCategory.eco
    )

    # Locations
    pickup_address: Mapped[str] = mapped_column(Text, nullable=False)
    pickup_location: Mapped[object] = mapped_column(
        Geometry(geometry_type="POINT", srid=4326), nullable=False
    )
    dropoff_address: Mapped[str] = mapped_column(Text, nullable=False)
    dropoff_location: Mapped[object] = mapped_column(
        Geometry(geometry_type="POINT", srid=4326), nullable=False
    )

    # Route
    osrm_route: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    estimated_distance_m: Mapped[int | None] = mapped_column(Integer, nullable=True)
    estimated_duration_s: Mapped[int | None] = mapped_column(Integer, nullable=True)
    actual_distance_m: Mapped[int | None] = mapped_column(Integer, nullable=True)
    actual_duration_s: Mapped[int | None] = mapped_column(Integer, nullable=True)

    # Scheduling
    is_scheduled: Mapped[bool] = mapped_column(Boolean, default=False)
    scheduled_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )

    # Pricing
    base_price: Mapped[int] = mapped_column(Integer, nullable=False)
    final_price: Mapped[int | None] = mapped_column(Integer, nullable=True)
    surge_multiplier: Mapped[float] = mapped_column(Numeric(3, 2), default=1.00)
    promo_code: Mapped[str | None] = mapped_column(String(50), nullable=True)
    promo_discount: Mapped[int] = mapped_column(Integer, default=0)

    # Status
    status: Mapped[RideStatus] = mapped_column(
        Enum(RideStatus), nullable=False, default=RideStatus.requested
    )
    cancel_reason: Mapped[RideCancelReason | None] = mapped_column(
        Enum(RideCancelReason), nullable=True
    )
    cancel_note: Mapped[str | None] = mapped_column(Text, nullable=True)

    # Sharing
    share_token: Mapped[str | None] = mapped_column(String(64), unique=True, nullable=True)

    # Timestamps
    requested_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(UTC)
    )
    accepted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    driver_arrived_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    cancelled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    # Rating
    client_rating: Mapped[int | None] = mapped_column(SmallInteger, nullable=True)
    driver_rating: Mapped[int | None] = mapped_column(SmallInteger, nullable=True)
    client_comment: Mapped[str | None] = mapped_column(Text, nullable=True)
    driver_comment: Mapped[str | None] = mapped_column(Text, nullable=True)

    events: Mapped[list["RideEvent"]] = relationship(back_populates="ride")


class RideEvent(Base):
    __tablename__ = "ride_events"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    ride_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("rides.id"), nullable=False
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

    ride: Mapped["Ride"] = relationship(back_populates="events")
