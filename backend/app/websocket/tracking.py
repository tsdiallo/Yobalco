"""
WebSocket tracking temps réel.
- Drivers envoient leur position → broadcast aux clients concernés
- Clients suivent la position du chauffeur en live
"""
import json
from datetime import UTC, datetime
from uuid import UUID

import redis.asyncio as aioredis
from fastapi import APIRouter, WebSocket, WebSocketDisconnect, Depends
from geoalchemy2.functions import ST_GeomFromText
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.database import get_db
from app.core.security import decode_access_token
from app.models.location import LocationPing

router = APIRouter()

# Gestion des connexions WebSocket actives
class ConnectionManager:
    def __init__(self):
        # ride_id / delivery_id → list[WebSocket]
        self._subscribers: dict[str, list[WebSocket]] = {}
        # driver_id → WebSocket
        self._drivers: dict[str, WebSocket] = {}

    async def connect_driver(self, driver_id: str, ws: WebSocket):
        await ws.accept()
        self._drivers[driver_id] = ws

    async def connect_subscriber(self, ref_id: str, ws: WebSocket):
        await ws.accept()
        if ref_id not in self._subscribers:
            self._subscribers[ref_id] = []
        self._subscribers[ref_id].append(ws)

    def disconnect_driver(self, driver_id: str):
        self._drivers.pop(driver_id, None)

    def disconnect_subscriber(self, ref_id: str, ws: WebSocket):
        if ref_id in self._subscribers:
            self._subscribers[ref_id] = [
                w for w in self._subscribers[ref_id] if w != ws
            ]

    async def broadcast_location(self, ref_id: str, payload: dict):
        """Broadcast la position du driver à tous les subscribers d'un trajet."""
        dead = []
        for ws in self._subscribers.get(ref_id, []):
            try:
                await ws.send_json(payload)
            except Exception:
                dead.append(ws)
        for ws in dead:
            self.disconnect_subscriber(ref_id, ws)


manager = ConnectionManager()


@router.websocket("/ws/driver/{driver_id}")
async def driver_location_ws(
    websocket: WebSocket,
    driver_id: str,
    token: str,
    db: AsyncSession = Depends(get_db),
):
    """
    WebSocket driver : reçoit des pings GPS et les broadcast aux passagers/clients.
    Format attendu (JSON) :
    {
      "lat": 14.693, "lng": -17.447,
      "heading": 90, "speed": 40,
      "accuracy": 5,
      "reference_type": "ride",  // optionnel
      "reference_id": "uuid",    // optionnel
    }
    """
    try:
        payload = decode_access_token(token)
        if payload["sub"] != driver_id:
            await websocket.close(code=4003, reason="Unauthorized")
            return
    except Exception:
        await websocket.close(code=4001, reason="Invalid token")
        return

    await manager.connect_driver(driver_id, websocket)

    redis = await aioredis.from_url(settings.redis_url, decode_responses=True)

    try:
        while True:
            data = await websocket.receive_json()

            lat = data.get("lat")
            lng = data.get("lng")
            if lat is None or lng is None:
                continue

            now = datetime.now(UTC)
            heading = data.get("heading")
            speed = data.get("speed")
            ref_type = data.get("reference_type")
            ref_id = data.get("reference_id")

            # Mettre à jour la position driver en DB
            from app.models.driver import DriverProfile
            from sqlalchemy import update as sql_update
            await db.execute(
                sql_update(DriverProfile)
                .where(DriverProfile.id == driver_id)
                .values(
                    current_location=ST_GeomFromText(f"POINT({lng} {lat})", 4326),
                    heading=heading,
                    speed=speed,
                    last_location_at=now,
                )
            )

            # Stocker le ping historique
            ping = LocationPing(
                driver_id=UUID(driver_id),
                reference_type=ref_type,
                reference_id=UUID(ref_id) if ref_id else None,
                location=ST_GeomFromText(f"POINT({lng} {lat})", 4326),
                heading=heading,
                speed=speed,
                accuracy=data.get("accuracy"),
                recorded_at=now,
            )
            db.add(ping)
            await db.commit()

            # Cache Redis pour lecture rapide
            cache_payload = {
                "lat": lat,
                "lng": lng,
                "heading": heading,
                "speed": speed,
                "updated_at": now.isoformat(),
            }
            await redis.setex(
                f"driver_location:{driver_id}",
                300,  # TTL 5 minutes
                json.dumps(cache_payload),
            )

            # Broadcast aux subscribers (client qui suit la course/livraison)
            if ref_id:
                eta = await _compute_eta_redis(redis, driver_id, ref_id, ref_type)
                broadcast_payload = {
                    **cache_payload,
                    "eta_seconds": eta,
                    "driver_id": driver_id,
                }
                await manager.broadcast_location(ref_id, broadcast_payload)

    except WebSocketDisconnect:
        manager.disconnect_driver(driver_id)
    finally:
        await redis.aclose()


@router.websocket("/ws/track/{reference_type}/{reference_id}")
async def track_reference_ws(
    websocket: WebSocket,
    reference_type: str,
    reference_id: str,
    token: str,
    db: AsyncSession = Depends(get_db),
):
    """
    WebSocket client : reçoit les mises à jour de position du chauffeur.
    Utilisé pour suivre une course ou une livraison en temps réel.
    """
    try:
        decode_access_token(token)
    except Exception:
        await websocket.close(code=4001, reason="Invalid token")
        return

    await manager.connect_subscriber(reference_id, websocket)

    redis = await aioredis.from_url(settings.redis_url, decode_responses=True)

    try:
        # Envoyer la position actuelle immédiatement si disponible
        driver_id = await _get_driver_for_reference(reference_type, reference_id, db)
        if driver_id:
            cached = await redis.get(f"driver_location:{driver_id}")
            if cached:
                await websocket.send_text(cached)

        # Garder la connexion ouverte (client heartbeat)
        while True:
            msg = await websocket.receive_text()
            if msg == "ping":
                await websocket.send_text("pong")

    except WebSocketDisconnect:
        manager.disconnect_subscriber(reference_id, websocket)
    finally:
        await redis.aclose()


# ============================================================
# API REST tracking (polling fallback)
# ============================================================

@router.get("/tracking/rides/{ride_id}")
async def get_ride_tracking(
    ride_id: UUID,
    db: AsyncSession = Depends(get_db),
):
    redis = await aioredis.from_url(settings.redis_url, decode_responses=True)
    driver_id = await _get_driver_for_reference("ride", str(ride_id), db)

    if not driver_id:
        raise __import__("fastapi").HTTPException(status_code=404, detail="No driver assigned")

    cached = await redis.get(f"driver_location:{driver_id}")
    await redis.aclose()

    if cached:
        data = json.loads(cached)
        return {
            "driver_location": {"lat": data["lat"], "lng": data["lng"]},
            "heading": data.get("heading"),
            "speed": data.get("speed"),
            "eta_seconds": data.get("eta_seconds"),
            "updated_at": data.get("updated_at"),
        }
    return {"driver_location": None, "eta_seconds": None}


@router.get("/tracking/deliveries/{delivery_id}")
async def get_delivery_tracking(
    delivery_id: UUID,
    db: AsyncSession = Depends(get_db),
):
    redis = await aioredis.from_url(settings.redis_url, decode_responses=True)
    driver_id = await _get_driver_for_reference("delivery", str(delivery_id), db)

    if not driver_id:
        raise __import__("fastapi").HTTPException(status_code=404, detail="No courier assigned")

    cached = await redis.get(f"driver_location:{driver_id}")
    await redis.aclose()

    if cached:
        data = json.loads(cached)
        return {
            "driver_location": {"lat": data["lat"], "lng": data["lng"]},
            "heading": data.get("heading"),
            "speed": data.get("speed"),
            "eta_seconds": None,
            "updated_at": data.get("updated_at"),
        }
    return {"driver_location": None, "eta_seconds": None}


async def _get_driver_for_reference(
    ref_type: str, ref_id: str, db: AsyncSession
) -> str | None:
    if ref_type == "ride":
        from app.models.ride import Ride
        result = await db.execute(select(Ride.driver_id).where(Ride.id == UUID(ref_id)))
        row = result.scalar_one_or_none()
        return str(row) if row else None
    elif ref_type == "delivery":
        from app.models.delivery import Delivery
        result = await db.execute(select(Delivery.courier_id).where(Delivery.id == UUID(ref_id)))
        row = result.scalar_one_or_none()
        return str(row) if row else None
    return None


async def _compute_eta_redis(
    redis: aioredis.Redis, driver_id: str, dest_id: str, ref_type: str | None
) -> int | None:
    """ETA simple basé sur la dernière position connue."""
    return None  # Calculé par OSRM dans la prochaine itération
