"""Console d'administration — RBAC strict (admin/superadmin)."""
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.deps import RequireAdmin
from app.models.delivery import Delivery, DeliveryStatus
from app.models.dispute import Dispute, DisputeStatus
from app.models.driver import DriverProfile, Vehicle, VehicleStatus
from app.models.payment import Payment
from app.models.ride import Ride, RideStatus
from app.models.user import KycStatus, User, UserStatus

router = APIRouter(prefix="/admin", tags=["admin"])


class SuspendUserBody(BaseModel):
    reason: str
    duration_days: int | None = None


class ResolveDisputeBody(BaseModel):
    resolution_note: str
    refund_amount: int = 0


# ============================================================
# USERS
# ============================================================

@router.get("/users")
async def list_users(
    _admin: RequireAdmin,
    search: str | None = None,
    role: str | None = None,
    status: str | None = None,
    page: int = 1,
    per_page: int = 20,
    db: AsyncSession = Depends(get_db),
):
    query = select(User).where(User.deleted_at.is_(None))

    if search:
        query = query.where(
            User.phone.contains(search) | User.full_name.icontains(search)
        )
    if role:
        query = query.where(User.role == role)
    if status:
        query = query.where(User.status == status)

    count_q = select(func.count()).select_from(query.subquery())
    total = (await db.execute(count_q)).scalar()

    query = query.offset((page - 1) * per_page).limit(per_page).order_by(User.created_at.desc())
    users = (await db.execute(query)).scalars().all()

    return {
        "items": [_user_to_dict(u) for u in users],
        "total": total,
        "page": page,
        "pages": (total + per_page - 1) // per_page,
    }


@router.post("/users/{user_id}/suspend")
async def suspend_user(
    user_id: UUID,
    body: SuspendUserBody,
    admin: RequireAdmin,
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(select(User).where(User.id == user_id))
    user = result.scalar_one_or_none()
    if not user:
        raise HTTPException(status_code=404, detail="User not found")

    user.status = UserStatus.suspended

    # Audit log
    from app.models.user import User as UserModel
    from app.core.database import Base
    # Insérer dans audit_logs via raw
    await db.execute(
        __import__("sqlalchemy").text(
            "INSERT INTO audit_logs (actor_id, actor_role, action, resource_type, resource_id, changes) "
            "VALUES (:actor_id, :actor_role, :action, :resource_type, :resource_id, :changes)"
        ),
        {
            "actor_id": str(admin.id),
            "actor_role": admin.role.value,
            "action": "user.suspend",
            "resource_type": "user",
            "resource_id": str(user_id),
            "changes": __import__("json").dumps({"reason": body.reason}),
        },
    )

    await db.commit()
    return {"message": f"User {user_id} suspended", "reason": body.reason}


@router.post("/users/{user_id}/activate")
async def activate_user(
    user_id: UUID,
    admin: RequireAdmin,
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(select(User).where(User.id == user_id))
    user = result.scalar_one_or_none()
    if not user:
        raise HTTPException(status_code=404, detail="User not found")
    user.status = UserStatus.active
    await db.commit()
    return {"message": "User activated"}


# ============================================================
# KYC
# ============================================================

@router.get("/kyc/pending")
async def list_pending_kyc(
    _admin: RequireAdmin,
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(
        select(User)
        .where(User.kyc_status == KycStatus.pending)
        .order_by(User.created_at)
    )
    users = result.scalars().all()
    return [
        {
            "user_id": str(u.id),
            "full_name": u.full_name,
            "phone": u.phone,
            "kyc_id_type": u.kyc_id_type,
            "submitted_at": u.updated_at.isoformat(),
        }
        for u in users
    ]


@router.post("/kyc/{user_id}/approve")
async def approve_kyc(
    user_id: UUID,
    admin: RequireAdmin,
    db: AsyncSession = Depends(get_db),
):
    from datetime import datetime, UTC
    result = await db.execute(select(User).where(User.id == user_id))
    user = result.scalar_one_or_none()
    if not user:
        raise HTTPException(status_code=404, detail="User not found")

    user.kyc_status = KycStatus.approved
    user.kyc_verified_at = datetime.now(UTC)
    user.kyc_verified_by = admin.id
    await db.commit()
    return {"message": "KYC approved"}


@router.post("/kyc/{user_id}/reject")
async def reject_kyc(
    user_id: UUID,
    body: dict,
    admin: RequireAdmin,
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(select(User).where(User.id == user_id))
    user = result.scalar_one_or_none()
    if not user:
        raise HTTPException(status_code=404, detail="User not found")

    user.kyc_status = KycStatus.rejected
    await db.commit()
    return {"message": "KYC rejected", "reason": body.get("reason")}


# ============================================================
# VEHICLES
# ============================================================

@router.get("/vehicles/pending")
async def list_pending_vehicles(
    _admin: RequireAdmin,
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(
        select(Vehicle)
        .where(Vehicle.status == VehicleStatus.pending)
        .order_by(Vehicle.created_at)
    )
    vehicles = result.scalars().all()
    return [_vehicle_to_dict(v) for v in vehicles]


@router.post("/vehicles/{vehicle_id}/approve")
async def approve_vehicle(
    vehicle_id: UUID,
    admin: RequireAdmin,
    db: AsyncSession = Depends(get_db),
):
    from datetime import datetime, UTC
    result = await db.execute(select(Vehicle).where(Vehicle.id == vehicle_id))
    vehicle = result.scalar_one_or_none()
    if not vehicle:
        raise HTTPException(status_code=404, detail="Vehicle not found")

    vehicle.status = VehicleStatus.approved
    vehicle.approved_by = admin.id
    vehicle.approved_at = datetime.now(UTC)
    await db.commit()
    return {"message": "Vehicle approved"}


@router.post("/vehicles/{vehicle_id}/reject")
async def reject_vehicle(
    vehicle_id: UUID,
    body: dict,
    admin: RequireAdmin,
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(select(Vehicle).where(Vehicle.id == vehicle_id))
    vehicle = result.scalar_one_or_none()
    if not vehicle:
        raise HTTPException(status_code=404, detail="Vehicle not found")
    vehicle.status = VehicleStatus.rejected
    await db.commit()
    return {"message": "Vehicle rejected"}


# ============================================================
# DISPUTES
# ============================================================

@router.get("/disputes")
async def list_disputes(
    _admin: RequireAdmin,
    status: str | None = None,
    page: int = 1,
    per_page: int = 20,
    db: AsyncSession = Depends(get_db),
):
    query = select(Dispute)
    if status:
        query = query.where(Dispute.status == status)

    count_q = select(func.count()).select_from(query.subquery())
    total = (await db.execute(count_q)).scalar()

    query = query.offset((page - 1) * per_page).limit(per_page).order_by(Dispute.created_at.desc())
    disputes = (await db.execute(query)).scalars().all()

    return {
        "items": [_dispute_to_dict(d) for d in disputes],
        "total": total,
        "page": page,
        "pages": (total + per_page - 1) // per_page,
    }


@router.post("/disputes/{dispute_id}/resolve")
async def resolve_dispute(
    dispute_id: UUID,
    body: ResolveDisputeBody,
    admin: RequireAdmin,
    db: AsyncSession = Depends(get_db),
):
    from datetime import datetime, UTC
    result = await db.execute(select(Dispute).where(Dispute.id == dispute_id))
    dispute = result.scalar_one_or_none()
    if not dispute:
        raise HTTPException(status_code=404, detail="Dispute not found")

    dispute.status = DisputeStatus.resolved
    dispute.resolution_note = body.resolution_note
    dispute.resolution_amount = body.refund_amount
    dispute.resolved_at = datetime.now(UTC)
    dispute.resolved_by = admin.id

    await db.commit()
    return _dispute_to_dict(dispute)


# ============================================================
# TABLEAU DE BORD
# ============================================================

@router.get("/stats/dashboard")
async def get_dashboard_stats(
    _admin: RequireAdmin,
    period: str = "today",
    db: AsyncSession = Depends(get_db),
):
    from datetime import datetime, UTC, timedelta
    now = datetime.now(UTC)

    if period == "today":
        since = now.replace(hour=0, minute=0, second=0, microsecond=0)
    elif period == "week":
        since = now - timedelta(days=7)
    elif period == "month":
        since = now - timedelta(days=30)
    else:
        since = now - timedelta(days=365)

    # Rides
    total_rides = (await db.execute(
        select(func.count(Ride.id)).where(Ride.requested_at >= since)
    )).scalar()
    completed_rides = (await db.execute(
        select(func.count(Ride.id)).where(
            Ride.requested_at >= since, Ride.status == RideStatus.completed
        )
    )).scalar()
    ride_revenue = (await db.execute(
        select(func.coalesce(func.sum(Ride.final_price), 0)).where(
            Ride.requested_at >= since, Ride.status == RideStatus.completed
        )
    )).scalar()

    # Deliveries
    total_deliveries = (await db.execute(
        select(func.count(Delivery.id)).where(Delivery.created_at >= since)
    )).scalar()
    delivered = (await db.execute(
        select(func.count(Delivery.id)).where(
            Delivery.created_at >= since, Delivery.status == DeliveryStatus.delivered
        )
    )).scalar()
    delivery_revenue = (await db.execute(
        select(func.coalesce(func.sum(Delivery.final_price), 0)).where(
            Delivery.created_at >= since, Delivery.status == DeliveryStatus.delivered
        )
    )).scalar()

    # Drivers actifs
    active_drivers = (await db.execute(
        select(func.count(DriverProfile.id)).where(
            DriverProfile.status.in_(["available", "busy"])
        )
    )).scalar()

    # Disputes ouvertes
    pending_disputes = (await db.execute(
        select(func.count(Dispute.id)).where(Dispute.status == "open")
    )).scalar()

    # KYC en attente
    from app.models.user import KycStatus
    pending_kyc = (await db.execute(
        select(func.count(User.id)).where(User.kyc_status == KycStatus.pending)
    )).scalar()

    return {
        "period": period,
        "rides": {
            "total": total_rides,
            "completed": completed_rides,
            "cancelled": total_rides - completed_rides,
            "revenue_xof": ride_revenue or 0,
        },
        "deliveries": {
            "total": total_deliveries,
            "delivered": delivered,
            "failed": total_deliveries - delivered,
            "revenue_xof": delivery_revenue or 0,
        },
        "active_drivers": active_drivers,
        "pending_disputes": pending_disputes,
        "pending_kyc": pending_kyc,
    }


# ============================================================
# HELPERS
# ============================================================

def _user_to_dict(u: User) -> dict:
    return {
        "id": str(u.id),
        "phone": u.phone,
        "email": u.email,
        "full_name": u.full_name,
        "role": u.role.value,
        "status": u.status.value,
        "kyc_status": u.kyc_status.value,
        "created_at": u.created_at.isoformat(),
    }


def _vehicle_to_dict(v: Vehicle) -> dict:
    return {
        "id": str(v.id),
        "driver_id": str(v.driver_id),
        "vehicle_type": v.vehicle_type.value,
        "make": v.make,
        "model": v.model,
        "plate_number": v.plate_number,
        "status": v.status.value,
        "created_at": v.created_at.isoformat(),
    }


def _dispute_to_dict(d: Dispute) -> dict:
    return {
        "id": str(d.id),
        "reference_type": d.reference_type,
        "reference_id": str(d.reference_id),
        "dispute_type": d.dispute_type.value,
        "description": d.description,
        "status": d.status.value,
        "resolution_note": d.resolution_note,
        "resolution_amount": d.resolution_amount,
        "created_at": d.created_at.isoformat(),
    }
