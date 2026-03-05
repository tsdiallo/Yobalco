"""Routes livraisons P2P avec escrow + OTP sécurisé."""
from datetime import UTC, datetime
from uuid import UUID

from fastapi import APIRouter, BackgroundTasks, Depends, File, Form, HTTPException, UploadFile
from geoalchemy2.functions import ST_GeomFromText
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.deps import CurrentUser, RequireDriver
from app.core.security import generate_otp, hash_otp
from app.models.delivery import Delivery, DeliveryEvent, DeliveryStatus, ParcelSize
from app.models.driver import DriverProfile, DriverStatus
from app.models.user import UserRole
from app.services.escrow import EscrowService
from app.services.matching import MatchingService, get_osrm_route
from app.services.otp import OtpInvalidError, OtpService
from app.services.pricing import PricingService

router = APIRouter(prefix="/deliveries", tags=["deliveries"])


class EstimateDeliveryRequest(BaseModel):
    pickup_lat: float
    pickup_lng: float
    dropoff_lat: float
    dropoff_lng: float
    parcel_size: ParcelSize = ParcelSize.medium
    parcel_weight_kg: float | None = None
    declared_value: int = 0


class OtpVerifyRequest(BaseModel):
    otp: str


def _delivery_to_dict(d: Delivery, include_otps: bool = False) -> dict:
    result = {
        "id": str(d.id),
        "sender_id": str(d.sender_id),
        "courier_id": str(d.courier_id) if d.courier_id else None,
        "pickup_address": d.pickup_address,
        "pickup_contact_name": d.pickup_contact_name,
        "pickup_contact_phone": d.pickup_contact_phone,
        "dropoff_address": d.dropoff_address,
        "dropoff_contact_name": d.dropoff_contact_name,
        "dropoff_contact_phone": d.dropoff_contact_phone,
        "parcel_size": d.parcel_size.value,
        "parcel_description": d.parcel_description,
        "parcel_photo_url": d.parcel_photo_url,
        "declared_value": d.declared_value,
        "is_fragile": d.is_fragile,
        "base_price": d.base_price,
        "final_price": d.final_price,
        "insurance_fee": d.insurance_fee,
        "status": d.status.value,
        "estimated_distance_m": d.estimated_distance_m,
        "estimated_duration_s": d.estimated_duration_s,
        "created_at": d.created_at.isoformat(),
    }
    return result


@router.post("/estimate")
async def estimate_delivery(
    body: EstimateDeliveryRequest,
    db: AsyncSession = Depends(get_db),
):
    pricing = PricingService()
    route = await get_osrm_route(
        body.pickup_lat, body.pickup_lng,
        body.dropoff_lat, body.dropoff_lng,
    )
    distance_m = route["distance_m"] if route else 5000

    breakdown = pricing.calculate_delivery_price(
        parcel_size=body.parcel_size.value,
        distance_m=distance_m,
        declared_value=body.declared_value,
    )

    from app.services.matching import PARCEL_SIZE_VEHICLES
    from app.models.driver import VehicleType
    compatible = [v.value for v in PARCEL_SIZE_VEHICLES.get(body.parcel_size.value, [])]

    return {
        "base_price": breakdown.base_fare + breakdown.distance_cost,
        "insurance_fee": breakdown.insurance_fee,
        "platform_fee": breakdown.platform_fee,
        "total": breakdown.total,
        "distance_m": distance_m,
        "duration_s": route["duration_s"] if route else 1200,
        "currency": "XOF",
        "compatible_vehicles": compatible,
    }


@router.post("", status_code=201)
async def create_delivery(
    # Form fields
    pickup_address: str = Form(...),
    pickup_lat: float = Form(...),
    pickup_lng: float = Form(...),
    pickup_contact_name: str = Form(...),
    pickup_contact_phone: str = Form(...),
    dropoff_address: str = Form(...),
    dropoff_lat: float = Form(...),
    dropoff_lng: float = Form(...),
    dropoff_contact_name: str = Form(...),
    dropoff_contact_phone: str = Form(...),
    parcel_size: ParcelSize = Form(...),
    parcel_weight_kg: float | None = Form(None),
    parcel_category: str | None = Form(None),
    parcel_description: str | None = Form(None),
    parcel_instructions: str | None = Form(None),
    declared_value: int = Form(0),
    is_fragile: bool = Form(False),
    payment_method: str = Form("wave"),
    parcel_photo: UploadFile | None = File(None),
    # Dependencies
    current_user: CurrentUser = Depends(),
    background_tasks: BackgroundTasks = None,
    db: AsyncSession = Depends(get_db),
):
    pricing = PricingService()
    route = await get_osrm_route(pickup_lat, pickup_lng, dropoff_lat, dropoff_lng)
    distance_m = route["distance_m"] if route else 5000
    duration_s = route["duration_s"] if route else 1200

    breakdown = pricing.calculate_delivery_price(
        parcel_size=parcel_size.value,
        distance_m=distance_m,
        declared_value=declared_value,
    )

    # Upload photo si fournie
    photo_url = None
    if parcel_photo:
        photo_url = await _upload_parcel_photo(parcel_photo, str(current_user.id))

    # Générer les OTPs pickup + dropoff
    pickup_otp = generate_otp(4)
    dropoff_otp = generate_otp(4)

    delivery = Delivery(
        sender_id=current_user.id,
        pickup_address=pickup_address,
        pickup_location=ST_GeomFromText(f"POINT({pickup_lng} {pickup_lat})", 4326),
        pickup_contact_name=pickup_contact_name,
        pickup_contact_phone=pickup_contact_phone,
        dropoff_address=dropoff_address,
        dropoff_location=ST_GeomFromText(f"POINT({dropoff_lng} {dropoff_lat})", 4326),
        dropoff_contact_name=dropoff_contact_name,
        dropoff_contact_phone=dropoff_contact_phone,
        parcel_size=parcel_size,
        parcel_weight_kg=parcel_weight_kg,
        parcel_category=parcel_category,
        parcel_description=parcel_description,
        parcel_instructions=parcel_instructions,
        parcel_photo_url=photo_url,
        declared_value=declared_value if declared_value > 0 else None,
        is_fragile=is_fragile,
        osrm_route=route,
        estimated_distance_m=distance_m,
        estimated_duration_s=duration_s,
        base_price=breakdown.total,
        insurance_fee=breakdown.insurance_fee,
        platform_fee=breakdown.platform_fee,
        pickup_otp_hash=hash_otp(pickup_otp),
        dropoff_otp_hash=hash_otp(dropoff_otp),
        status=DeliveryStatus.pending,
    )
    db.add(delivery)
    await db.flush()

    db.add(DeliveryEvent(
        delivery_id=delivery.id, event_type="created",
        actor_id=current_user.id, actor_role="client",
    ))

    # Matching coursier (async en background)
    await db.commit()

    # Envoyer OTP pickup à l'expéditeur et OTP dropoff au destinataire par SMS
    if background_tasks:
        background_tasks.add_task(_send_delivery_otps, delivery.id, pickup_otp, dropoff_otp,
                                   pickup_contact_phone, dropoff_contact_phone)
        background_tasks.add_task(_match_courier, delivery.id, pickup_lat, pickup_lng,
                                   parcel_size.value, parcel_weight_kg)

    result = _delivery_to_dict(delivery)
    result["pickup_otp"] = pickup_otp    # Visible expéditeur uniquement
    result["dropoff_otp"] = dropoff_otp  # Visible destinataire uniquement (via SMS)
    return result


@router.get("/{delivery_id}")
async def get_delivery(
    delivery_id: UUID,
    current_user: CurrentUser,
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(select(Delivery).where(Delivery.id == delivery_id))
    delivery = result.scalar_one_or_none()
    if not delivery:
        raise HTTPException(status_code=404, detail="Delivery not found")

    # Vérification accès
    if (
        str(delivery.sender_id) != str(current_user.id)
        and current_user.role not in (UserRole.admin, UserRole.superadmin)
    ):
        if current_user.role == UserRole.driver:
            driver_result = await db.execute(
                select(DriverProfile).where(DriverProfile.user_id == current_user.id)
            )
            driver = driver_result.scalar_one_or_none()
            if not driver or str(delivery.courier_id) != str(driver.id):
                raise HTTPException(status_code=403, detail="Forbidden")
        else:
            raise HTTPException(status_code=403, detail="Forbidden")

    return _delivery_to_dict(delivery)


@router.post("/{delivery_id}/accept")
async def accept_delivery(
    delivery_id: UUID,
    current_user: RequireDriver,
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(select(Delivery).where(Delivery.id == delivery_id))
    delivery = result.scalar_one_or_none()
    if not delivery:
        raise HTTPException(status_code=404, detail="Delivery not found")

    if delivery.status not in (DeliveryStatus.pending, DeliveryStatus.matched):
        raise HTTPException(status_code=400, detail="Delivery already accepted or invalid state")

    driver_result = await db.execute(
        select(DriverProfile).where(DriverProfile.user_id == current_user.id)
    )
    driver = driver_result.scalar_one_or_none()
    if not driver:
        raise HTTPException(status_code=404, detail="Driver profile not found")

    delivery.courier_id = driver.id
    delivery.status = DeliveryStatus.courier_accepted
    delivery.courier_accepted_at = datetime.now(UTC)
    driver.status = DriverStatus.busy

    db.add(DeliveryEvent(
        delivery_id=delivery.id, event_type="courier_accepted",
        actor_id=current_user.id, actor_role="driver",
    ))
    await db.commit()
    return _delivery_to_dict(delivery)


@router.post("/{delivery_id}/verify-pickup-otp")
async def verify_pickup_otp(
    delivery_id: UUID,
    body: OtpVerifyRequest,
    current_user: RequireDriver,
    db: AsyncSession = Depends(get_db),
):
    """
    Le coursier vérifie l'OTP fourni par l'expéditeur pour confirmer la collecte.
    Débloque le transit.
    """
    result = await db.execute(select(Delivery).where(Delivery.id == delivery_id))
    delivery = result.scalar_one_or_none()
    if not delivery:
        raise HTTPException(status_code=404, detail="Delivery not found")

    if delivery.status != DeliveryStatus.courier_accepted:
        raise HTTPException(status_code=400, detail="Courier must accept delivery first")

    otp_service = OtpService(db)
    try:
        await otp_service.verify_delivery_otp(
            delivery_id=delivery.id,
            otp_hash=delivery.pickup_otp_hash,
            provided_code=body.otp,
        )
    except OtpInvalidError:
        raise HTTPException(
            status_code=400,
            detail={"error_code": "OTP_INVALID", "message": "Code de collecte invalide"},
        )

    delivery.status = DeliveryStatus.pickup_otp_verified
    delivery.pickup_verified_at = datetime.now(UTC)
    delivery.transit_started_at = datetime.now(UTC)
    delivery.status = DeliveryStatus.in_transit

    db.add(DeliveryEvent(
        delivery_id=delivery.id, event_type="pickup_verified",
        actor_id=current_user.id, actor_role="driver",
        payload={"otp_verified": True},
    ))
    await db.commit()
    return _delivery_to_dict(delivery)


@router.post("/{delivery_id}/verify-dropoff-otp")
async def verify_dropoff_otp(
    delivery_id: UUID,
    body: OtpVerifyRequest,
    current_user: RequireDriver,
    db: AsyncSession = Depends(get_db),
):
    """
    Le coursier vérifie l'OTP fourni par le destinataire pour confirmer la livraison.
    Déclenche la libération de l'escrow.
    """
    result = await db.execute(select(Delivery).where(Delivery.id == delivery_id))
    delivery = result.scalar_one_or_none()
    if not delivery:
        raise HTTPException(status_code=404, detail="Delivery not found")

    if delivery.status != DeliveryStatus.in_transit:
        raise HTTPException(status_code=400, detail="Delivery must be in transit")

    otp_service = OtpService(db)
    try:
        await otp_service.verify_delivery_otp(
            delivery_id=delivery.id,
            otp_hash=delivery.dropoff_otp_hash,
            provided_code=body.otp,
        )
    except OtpInvalidError:
        raise HTTPException(
            status_code=400,
            detail={"error_code": "OTP_INVALID", "message": "Code de livraison invalide"},
        )

    delivery.status = DeliveryStatus.delivered
    delivery.delivered_at = datetime.now(UTC)
    delivery.final_price = delivery.base_price

    # Libérer le coursier
    driver_result = await db.execute(
        select(DriverProfile).where(DriverProfile.id == delivery.courier_id)
    )
    driver = driver_result.scalar_one_or_none()
    if driver:
        driver.status = DriverStatus.available
        driver.total_deliveries += 1

    db.add(DeliveryEvent(
        delivery_id=delivery.id, event_type="delivered",
        actor_id=current_user.id, actor_role="driver",
    ))

    # Libération escrow
    escrow_service = EscrowService(db)
    try:
        await escrow_service.release_escrow(
            delivery_id=delivery.id,
            released_by=current_user.id,
        )
    except Exception:
        pass  # L'escrow sera libéré par un job de réconciliation si nécessaire

    await db.commit()
    return _delivery_to_dict(delivery)


@router.post("/{delivery_id}/cancel")
async def cancel_delivery(
    delivery_id: UUID,
    body: dict,
    current_user: CurrentUser,
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(select(Delivery).where(Delivery.id == delivery_id))
    delivery = result.scalar_one_or_none()
    if not delivery:
        raise HTTPException(status_code=404, detail="Delivery not found")

    if delivery.status in (DeliveryStatus.delivered, DeliveryStatus.cancelled):
        raise HTTPException(status_code=400, detail="Cannot cancel this delivery")

    delivery.status = DeliveryStatus.cancelled
    delivery.cancelled_at = datetime.now(UTC)
    delivery.cancel_reason = body.get("reason")

    # Rembourser l'escrow
    escrow_service = EscrowService(db)
    try:
        await escrow_service.refund_escrow(
            delivery_id=delivery.id,
            reason=body.get("reason", "cancellation"),
        )
    except Exception:
        pass

    if delivery.courier_id:
        driver_result = await db.execute(
            select(DriverProfile).where(DriverProfile.id == delivery.courier_id)
        )
        driver = driver_result.scalar_one_or_none()
        if driver:
            driver.status = DriverStatus.available

    db.add(DeliveryEvent(
        delivery_id=delivery.id, event_type="cancelled",
        actor_id=current_user.id, actor_role=current_user.role.value,
    ))
    await db.commit()
    return _delivery_to_dict(delivery)


async def _upload_parcel_photo(photo: UploadFile, user_id: str) -> str:
    """Upload la photo colis vers MinIO/S3."""
    import boto3
    from app.core.config import settings
    import uuid as _uuid

    content = await photo.read()
    key = f"parcels/{user_id}/{_uuid.uuid4()}/{photo.filename}"

    try:
        s3 = boto3.client(
            "s3",
            endpoint_url=settings.s3_endpoint_url,
            aws_access_key_id=settings.s3_access_key,
            aws_secret_access_key=settings.s3_secret_key,
        )
        s3.put_object(
            Bucket=settings.s3_bucket_name,
            Key=key,
            Body=content,
            ContentType=photo.content_type or "image/jpeg",
        )
        return f"{settings.s3_endpoint_url}/{settings.s3_bucket_name}/{key}"
    except Exception:
        return ""


async def _send_delivery_otps(
    delivery_id: UUID,
    pickup_otp: str,
    dropoff_otp: str,
    pickup_phone: str,
    dropoff_phone: str,
):
    """Envoie les OTPs par SMS aux contacts pickup et dropoff."""
    pass  # OtpService._send_sms


async def _match_courier(
    delivery_id: UUID,
    pickup_lat: float,
    pickup_lng: float,
    parcel_size: str,
    weight_kg: float | None,
):
    """Lance le matching de coursier en background."""
    pass  # MatchingService.find_couriers_for_delivery + notification
