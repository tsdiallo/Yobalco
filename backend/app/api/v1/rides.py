"""Routes VTC — courses voiture."""
from datetime import UTC, datetime
from uuid import UUID

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException
from geoalchemy2.functions import ST_GeomFromText
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.deps import CurrentUser, RequireDriver, get_redis
from app.core.security import generate_share_token
from app.models.driver import DriverProfile, DriverStatus
from app.models.ride import Ride, RideCategory, RideCancelReason, RideEvent, RideStatus
from app.models.user import UserRole
from app.services.matching import MatchingService, get_osrm_route
from app.services.pricing import PricingService

router = APIRouter(prefix="/rides", tags=["rides"])


class EstimateRequest(BaseModel):
    pickup_lat: float
    pickup_lng: float
    dropoff_lat: float
    dropoff_lng: float
    category: RideCategory = RideCategory.eco


class CreateRideRequest(BaseModel):
    pickup_address: str
    pickup_lat: float
    pickup_lng: float
    dropoff_address: str
    dropoff_lat: float
    dropoff_lng: float
    category: RideCategory = RideCategory.eco
    payment_method: str = "wave"
    promo_code: str | None = None
    is_scheduled: bool = False
    scheduled_at: datetime | None = None
    notes: str | None = None


class RatingRequest(BaseModel):
    score: int
    comment: str | None = None
    tags: list[str] = []


def _ride_to_dict(ride: Ride) -> dict:
    return {
        "id": str(ride.id),
        "client_id": str(ride.client_id),
        "driver_id": str(ride.driver_id) if ride.driver_id else None,
        "category": ride.category.value,
        "pickup_address": ride.pickup_address,
        "dropoff_address": ride.dropoff_address,
        "status": ride.status.value,
        "base_price": ride.base_price,
        "final_price": ride.final_price,
        "surge_multiplier": float(ride.surge_multiplier),
        "estimated_distance_m": ride.estimated_distance_m,
        "estimated_duration_s": ride.estimated_duration_s,
        "is_scheduled": ride.is_scheduled,
        "scheduled_at": ride.scheduled_at.isoformat() if ride.scheduled_at else None,
        "requested_at": ride.requested_at.isoformat(),
        "accepted_at": ride.accepted_at.isoformat() if ride.accepted_at else None,
        "started_at": ride.started_at.isoformat() if ride.started_at else None,
        "completed_at": ride.completed_at.isoformat() if ride.completed_at else None,
        "share_token": ride.share_token,
    }


@router.post("/estimate")
async def estimate_ride(
    body: EstimateRequest,
    db: AsyncSession = Depends(get_db),
):
    pricing = PricingService()
    surge = pricing.get_current_surge(body.pickup_lat, body.pickup_lng)

    route = await get_osrm_route(
        body.pickup_lat, body.pickup_lng,
        body.dropoff_lat, body.dropoff_lng,
    )
    if not route:
        # Fallback : estimation 5km / 15min
        distance_m, duration_s = 5000, 900
    else:
        distance_m = route["distance_m"]
        duration_s = route["duration_s"]

    breakdown = pricing.calculate_ride_price(
        category=body.category,
        distance_m=distance_m,
        duration_s=duration_s,
        surge_multiplier=surge,
    )

    return {
        "category": body.category.value,
        "estimated_price": breakdown.total,
        "min_price": int(breakdown.total * 0.9),
        "max_price": int(breakdown.total * 1.15),
        "surge_multiplier": surge,
        "distance_m": distance_m,
        "duration_s": duration_s,
        "currency": "XOF",
    }


@router.post("", status_code=201)
async def create_ride(
    body: CreateRideRequest,
    current_user: CurrentUser,
    background_tasks: BackgroundTasks,
    db: AsyncSession = Depends(get_db),
):
    if current_user.role != UserRole.client:
        raise HTTPException(status_code=403, detail="Clients only")

    pricing = PricingService()
    surge = pricing.get_current_surge(body.pickup_lat, body.pickup_lng)

    # Matching chauffeur
    matching = MatchingService(db)
    drivers = await matching.find_drivers_for_ride(
        body.pickup_lat, body.pickup_lng, body.category
    )
    if not drivers:
        raise HTTPException(
            status_code=404,
            detail={"error_code": "DRIVER_NOT_FOUND", "message": "Aucun chauffeur disponible"},
        )

    best_driver = drivers[0]

    # Route OSRM
    route = await get_osrm_route(
        body.pickup_lat, body.pickup_lng,
        body.dropoff_lat, body.dropoff_lng,
    )
    distance_m = route["distance_m"] if route else 5000
    duration_s = route["duration_s"] if route else 900

    breakdown = pricing.calculate_ride_price(
        category=body.category,
        distance_m=distance_m,
        duration_s=duration_s,
        surge_multiplier=surge,
    )

    ride = Ride(
        client_id=current_user.id,
        driver_id=best_driver.driver_id,
        vehicle_id=best_driver.vehicle.id,
        category=body.category,
        pickup_address=body.pickup_address,
        pickup_location=ST_GeomFromText(
            f"POINT({body.pickup_lng} {body.pickup_lat})", 4326
        ),
        dropoff_address=body.dropoff_address,
        dropoff_location=ST_GeomFromText(
            f"POINT({body.dropoff_lng} {body.dropoff_lat})", 4326
        ),
        osrm_route=route,
        estimated_distance_m=distance_m,
        estimated_duration_s=duration_s,
        base_price=breakdown.total,
        surge_multiplier=surge,
        is_scheduled=body.is_scheduled,
        scheduled_at=body.scheduled_at,
        status=RideStatus.requested,
    )
    db.add(ride)
    await db.flush()

    # Marquer le driver comme busy
    best_driver.driver_profile.status = DriverStatus.busy

    # Événement
    event = RideEvent(
        ride_id=ride.id,
        event_type="requested",
        actor_id=current_user.id,
        actor_role="client",
        payload={"driver_id": str(best_driver.driver_id), "eta_s": best_driver.eta_seconds},
    )
    db.add(event)
    await db.commit()

    # Notification driver (background)
    background_tasks.add_task(
        _notify_driver_new_ride,
        driver_user_id=best_driver.driver_profile.user_id,
        ride_id=ride.id,
    )

    return _ride_to_dict(ride)


async def _notify_driver_new_ride(driver_user_id: UUID, ride_id: UUID):
    """Notification push asynchrone au chauffeur."""
    pass  # FCM push via NotificationService


@router.get("/{ride_id}")
async def get_ride(
    ride_id: UUID,
    current_user: CurrentUser,
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(select(Ride).where(Ride.id == ride_id))
    ride = result.scalar_one_or_none()
    if not ride:
        raise HTTPException(status_code=404, detail="Ride not found")

    # Autorisation : client ou driver de la course, ou admin
    if (
        str(ride.client_id) != str(current_user.id)
        and current_user.role not in (UserRole.admin, UserRole.superadmin)
    ):
        # Check driver
        if current_user.role == UserRole.driver:
            driver_result = await db.execute(
                select(DriverProfile).where(DriverProfile.user_id == current_user.id)
            )
            driver = driver_result.scalar_one_or_none()
            if not driver or str(ride.driver_id) != str(driver.id):
                raise HTTPException(status_code=403, detail="Forbidden")
        else:
            raise HTTPException(status_code=403, detail="Forbidden")

    return _ride_to_dict(ride)


@router.post("/{ride_id}/accept")
async def accept_ride(
    ride_id: UUID,
    current_user: RequireDriver,
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(select(Ride).where(Ride.id == ride_id))
    ride = result.scalar_one_or_none()
    if not ride:
        raise HTTPException(status_code=404, detail="Ride not found")

    driver_result = await db.execute(
        select(DriverProfile).where(DriverProfile.user_id == current_user.id)
    )
    driver = driver_result.scalar_one_or_none()
    if not driver or str(ride.driver_id) != str(driver.id):
        raise HTTPException(status_code=403, detail="Not your ride")

    if ride.status != RideStatus.requested:
        raise HTTPException(status_code=400, detail=f"Cannot accept ride in status {ride.status}")

    ride.status = RideStatus.accepted
    ride.accepted_at = datetime.now(UTC)

    db.add(RideEvent(
        ride_id=ride.id, event_type="accepted",
        actor_id=current_user.id, actor_role="driver",
    ))
    await db.commit()
    return _ride_to_dict(ride)


@router.post("/{ride_id}/arrived")
async def driver_arrived(
    ride_id: UUID,
    current_user: RequireDriver,
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(select(Ride).where(Ride.id == ride_id))
    ride = result.scalar_one_or_none()
    if not ride or ride.status != RideStatus.accepted:
        raise HTTPException(status_code=400, detail="Invalid ride state")

    ride.status = RideStatus.driver_arrived
    ride.driver_arrived_at = datetime.now(UTC)
    db.add(RideEvent(ride_id=ride.id, event_type="driver_arrived", actor_id=current_user.id, actor_role="driver"))
    await db.commit()
    return _ride_to_dict(ride)


@router.post("/{ride_id}/start")
async def start_ride(
    ride_id: UUID,
    current_user: RequireDriver,
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(select(Ride).where(Ride.id == ride_id))
    ride = result.scalar_one_or_none()
    if not ride or ride.status != RideStatus.driver_arrived:
        raise HTTPException(status_code=400, detail="Driver must arrive before starting")

    ride.status = RideStatus.started
    ride.started_at = datetime.now(UTC)
    db.add(RideEvent(ride_id=ride.id, event_type="started", actor_id=current_user.id, actor_role="driver"))
    await db.commit()
    return _ride_to_dict(ride)


@router.post("/{ride_id}/complete")
async def complete_ride(
    ride_id: UUID,
    current_user: RequireDriver,
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(select(Ride).where(Ride.id == ride_id))
    ride = result.scalar_one_or_none()
    if not ride or ride.status != RideStatus.started:
        raise HTTPException(status_code=400, detail="Cannot complete ride in current state")

    ride.status = RideStatus.completed
    ride.completed_at = datetime.now(UTC)
    ride.final_price = ride.base_price

    # Libérer le driver
    driver_result = await db.execute(
        select(DriverProfile).where(DriverProfile.user_id == current_user.id)
    )
    driver = driver_result.scalar_one_or_none()
    if driver:
        driver.status = DriverStatus.available
        driver.total_rides += 1

    db.add(RideEvent(ride_id=ride.id, event_type="completed", actor_id=current_user.id, actor_role="driver"))
    await db.commit()
    return _ride_to_dict(ride)


@router.post("/{ride_id}/cancel")
async def cancel_ride(
    ride_id: UUID,
    current_user: CurrentUser,
    body: dict,
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(select(Ride).where(Ride.id == ride_id))
    ride = result.scalar_one_or_none()
    if not ride:
        raise HTTPException(status_code=404, detail="Ride not found")

    if ride.status in (RideStatus.completed, RideStatus.cancelled):
        raise HTTPException(status_code=400, detail="Cannot cancel completed/already cancelled ride")

    ride.status = RideStatus.cancelled
    ride.cancelled_at = datetime.now(UTC)
    ride.cancel_note = body.get("note")

    reason_str = body.get("reason", "client_cancelled")
    try:
        ride.cancel_reason = RideCancelReason(reason_str)
    except ValueError:
        ride.cancel_reason = RideCancelReason.client_cancelled

    # Libérer le chauffeur si assigné
    if ride.driver_id:
        driver_result = await db.execute(
            select(DriverProfile).where(DriverProfile.id == ride.driver_id)
        )
        driver = driver_result.scalar_one_or_none()
        if driver:
            driver.status = DriverStatus.available

    db.add(RideEvent(
        ride_id=ride.id, event_type="cancelled",
        actor_id=current_user.id, actor_role=current_user.role.value,
        payload={"reason": reason_str},
    ))
    await db.commit()
    return _ride_to_dict(ride)


@router.post("/{ride_id}/rate", status_code=201)
async def rate_ride(
    ride_id: UUID,
    body: RatingRequest,
    current_user: CurrentUser,
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(select(Ride).where(Ride.id == ride_id))
    ride = result.scalar_one_or_none()
    if not ride or ride.status != RideStatus.completed:
        raise HTTPException(status_code=400, detail="Can only rate completed rides")

    if str(ride.client_id) == str(current_user.id):
        ride.client_rating = body.score
        ride.client_comment = body.comment
    elif current_user.role == UserRole.driver:
        ride.driver_rating = body.score
        ride.driver_comment = body.comment
    else:
        raise HTTPException(status_code=403, detail="Not your ride")

    await db.commit()
    return {"message": "Évaluation enregistrée"}


@router.post("/{ride_id}/share-token")
async def generate_share_token_route(
    ride_id: UUID,
    current_user: CurrentUser,
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(select(Ride).where(Ride.id == ride_id))
    ride = result.scalar_one_or_none()
    if not ride or str(ride.client_id) != str(current_user.id):
        raise HTTPException(status_code=403, detail="Forbidden")

    if not ride.share_token:
        ride.share_token = generate_share_token()
        await db.commit()

    return {
        "share_url": f"https://yobalco.sn/track/{ride.share_token}",
        "expires_at": ride.completed_at.isoformat() if ride.completed_at else None,
    }
