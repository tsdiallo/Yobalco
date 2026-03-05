import enum
import uuid
from datetime import UTC, datetime

from geoalchemy2 import Geometry
from sqlalchemy import (
    Boolean, DateTime, Enum, ForeignKey, Integer, SmallInteger, String, Text,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base


class CarpoolStatus(str, enum.Enum):
    open = "open"
    full = "full"
    departed = "departed"
    completed = "completed"
    cancelled = "cancelled"


class BookingStatus(str, enum.Enum):
    confirmed = "confirmed"
    cancelled = "cancelled"
    completed = "completed"
    no_show = "no_show"


class Carpool(Base):
    __tablename__ = "carpools"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    driver_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("driver_profiles.id"), nullable=False
    )
    vehicle_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("vehicles.id"), nullable=False
    )

    # Route
    origin_address: Mapped[str] = mapped_column(Text, nullable=False)
    origin_location: Mapped[object] = mapped_column(
        Geometry(geometry_type="POINT", srid=4326), nullable=False
    )
    destination_address: Mapped[str] = mapped_column(Text, nullable=False)
    destination_location: Mapped[object] = mapped_column(
        Geometry(geometry_type="POINT", srid=4326), nullable=False
    )
    waypoints: Mapped[list] = mapped_column(JSONB, default=list)
    osrm_route: Mapped[dict | None] = mapped_column(JSONB, nullable=True)

    # Timing
    departure_time: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    estimated_arrival: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    # Seats & pricing
    total_seats: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    available_seats: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    price_per_seat: Mapped[int] = mapped_column(Integer, nullable=False)

    # Rules
    luggage_allowed: Mapped[bool] = mapped_column(Boolean, default=True)
    pets_allowed: Mapped[bool] = mapped_column(Boolean, default=False)
    smoking_allowed: Mapped[bool] = mapped_column(Boolean, default=False)
    max_detour_minutes: Mapped[int] = mapped_column(Integer, default=15)

    # Status
    status: Mapped[CarpoolStatus] = mapped_column(
        Enum(CarpoolStatus), nullable=False, default=CarpoolStatus.open
    )
    departure_otp_hash: Mapped[str | None] = mapped_column(Text, nullable=True)

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(UTC)
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(UTC),
        onupdate=lambda: datetime.now(UTC),
    )

    bookings: Mapped[list["CarpoolBooking"]] = relationship(back_populates="carpool")


class CarpoolBooking(Base):
    __tablename__ = "carpool_bookings"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    carpool_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("carpools.id"), nullable=False
    )
    passenger_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id"), nullable=False
    )
    seats_booked: Mapped[int] = mapped_column(SmallInteger, nullable=False, default=1)

    pickup_address: Mapped[str | None] = mapped_column(Text, nullable=True)
    pickup_location: Mapped[object | None] = mapped_column(
        Geometry(geometry_type="POINT", srid=4326), nullable=True
    )
    dropoff_address: Mapped[str | None] = mapped_column(Text, nullable=True)
    dropoff_location: Mapped[object | None] = mapped_column(
        Geometry(geometry_type="POINT", srid=4326), nullable=True
    )

    total_amount: Mapped[int] = mapped_column(Integer, nullable=False)
    status: Mapped[BookingStatus] = mapped_column(
        Enum(BookingStatus), nullable=False, default=BookingStatus.confirmed
    )
    otp_hash: Mapped[str | None] = mapped_column(Text, nullable=True)
    boarded_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    cancel_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    cancelled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(UTC)
    )

    carpool: Mapped["Carpool"] = relationship(back_populates="bookings")
