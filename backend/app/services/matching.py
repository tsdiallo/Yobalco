"""
Service de matching chauffeur/coursier.
Dispatch interne — sans Uber/Bolt API.
Algorithme : distance + catégorie + capacité véhicule + rating.
"""
from dataclasses import dataclass
from uuid import UUID

import httpx
from geoalchemy2.functions import ST_DWithin, ST_Distance, ST_GeomFromText
from sqlalchemy import and_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.models.driver import DriverProfile, DriverStatus, Vehicle, VehicleStatus, VehicleType
from app.models.ride import RideCategory


@dataclass
class MatchedDriver:
    driver_id: UUID
    driver_profile: DriverProfile
    vehicle: Vehicle
    distance_m: float
    eta_seconds: int
    score: float


# Mapping catégorie VTC → types de véhicules acceptés
RIDE_CATEGORY_VEHICLES: dict[RideCategory, list[VehicleType]] = {
    RideCategory.eco: [VehicleType.car, VehicleType.motorcycle],
    RideCategory.comfort: [VehicleType.car, VehicleType.minivan],
    RideCategory.van: [VehicleType.minivan, VehicleType.van],
}

# Mapping taille colis → véhicules acceptés
PARCEL_SIZE_VEHICLES = {
    "small": [VehicleType.bicycle, VehicleType.motorcycle, VehicleType.car, VehicleType.minivan, VehicleType.van],
    "medium": [VehicleType.motorcycle, VehicleType.car, VehicleType.minivan, VehicleType.van],
    "large": [VehicleType.minivan, VehicleType.van],
}


class MatchingService:
    def __init__(self, db: AsyncSession):
        self.db = db

    async def find_drivers_for_ride(
        self,
        pickup_lat: float,
        pickup_lng: float,
        category: RideCategory,
        radius_m: int = 5000,
        limit: int = 5,
    ) -> list[MatchedDriver]:
        pickup_wkt = f"POINT({pickup_lng} {pickup_lat})"
        allowed_vehicles = RIDE_CATEGORY_VEHICLES[category]

        stmt = (
            select(DriverProfile, Vehicle)
            .join(Vehicle, Vehicle.driver_id == DriverProfile.id)
            .where(
                and_(
                    DriverProfile.status == DriverStatus.available,
                    DriverProfile.current_location.isnot(None),
                    DriverProfile.active_modes.any("vtc"),
                    Vehicle.status == VehicleStatus.approved,
                    Vehicle.is_active.is_(True),
                    Vehicle.vehicle_type.in_(allowed_vehicles),
                    ST_DWithin(
                        DriverProfile.current_location,
                        ST_GeomFromText(pickup_wkt, 4326),
                        radius_m,
                    ),
                )
            )
            .order_by(
                ST_Distance(
                    DriverProfile.current_location,
                    ST_GeomFromText(pickup_wkt, 4326),
                )
            )
            .limit(limit * 2)
        )

        result = await self.db.execute(stmt)
        rows = result.all()

        matched = []
        for driver, vehicle in rows:
            distance_m = await self._get_distance_m(driver, pickup_lat, pickup_lng)
            eta = await self._get_eta(driver, pickup_lat, pickup_lng)
            score = self._compute_score(driver, distance_m)
            matched.append(MatchedDriver(
                driver_id=driver.id,
                driver_profile=driver,
                vehicle=vehicle,
                distance_m=distance_m,
                eta_seconds=eta,
                score=score,
            ))

        matched.sort(key=lambda d: -d.score)
        return matched[:limit]

    async def find_couriers_for_delivery(
        self,
        pickup_lat: float,
        pickup_lng: float,
        parcel_size: str,
        weight_kg: float | None = None,
        radius_m: int = 8000,
        limit: int = 5,
    ) -> list[MatchedDriver]:
        pickup_wkt = f"POINT({pickup_lng} {pickup_lat})"
        allowed_vehicles = PARCEL_SIZE_VEHICLES.get(parcel_size, [])

        stmt = (
            select(DriverProfile, Vehicle)
            .join(Vehicle, Vehicle.driver_id == DriverProfile.id)
            .where(
                and_(
                    DriverProfile.status == DriverStatus.available,
                    DriverProfile.current_location.isnot(None),
                    DriverProfile.active_modes.any("p2p"),
                    Vehicle.status == VehicleStatus.approved,
                    Vehicle.is_active.is_(True),
                    Vehicle.vehicle_type.in_(allowed_vehicles),
                    ST_DWithin(
                        DriverProfile.current_location,
                        ST_GeomFromText(pickup_wkt, 4326),
                        radius_m,
                    ),
                )
            )
            .order_by(
                ST_Distance(
                    DriverProfile.current_location,
                    ST_GeomFromText(pickup_wkt, 4326),
                )
            )
            .limit(limit * 2)
        )

        if weight_kg:
            stmt = stmt.where(
                (Vehicle.cargo_weight_kg.is_(None)) |
                (Vehicle.cargo_weight_kg >= weight_kg)
            )

        result = await self.db.execute(stmt)
        rows = result.all()

        matched = []
        for driver, vehicle in rows:
            distance_m = await self._get_distance_m(driver, pickup_lat, pickup_lng)
            eta = await self._get_eta(driver, pickup_lat, pickup_lng)
            score = self._compute_score(driver, distance_m)
            matched.append(MatchedDriver(
                driver_id=driver.id,
                driver_profile=driver,
                vehicle=vehicle,
                distance_m=distance_m,
                eta_seconds=eta,
                score=score,
            ))

        matched.sort(key=lambda d: -d.score)
        return matched[:limit]

    async def _get_distance_m(
        self, driver: DriverProfile, dest_lat: float, dest_lng: float
    ) -> float:
        """Distance réelle via OSRM (road distance)."""
        try:
            async with httpx.AsyncClient(timeout=3.0) as client:
                # Extract driver coords from PostGIS point
                from geoalchemy2.shape import to_shape
                point = to_shape(driver.current_location)
                url = (
                    f"{settings.osrm_base_url}/route/v1/driving/"
                    f"{point.x},{point.y};{dest_lng},{dest_lat}"
                    f"?overview=false"
                )
                resp = await client.get(url)
                data = resp.json()
                if data.get("code") == "Ok":
                    return data["routes"][0]["distance"]
        except Exception:
            pass
        # Fallback : distance euclidienne approx
        return _haversine_m(point.y, point.x, dest_lat, dest_lng)

    async def _get_eta(
        self, driver: DriverProfile, dest_lat: float, dest_lng: float
    ) -> int:
        """ETA en secondes via OSRM."""
        try:
            async with httpx.AsyncClient(timeout=3.0) as client:
                from geoalchemy2.shape import to_shape
                point = to_shape(driver.current_location)
                url = (
                    f"{settings.osrm_base_url}/route/v1/driving/"
                    f"{point.x},{point.y};{dest_lng},{dest_lat}"
                    f"?overview=false"
                )
                resp = await client.get(url)
                data = resp.json()
                if data.get("code") == "Ok":
                    return int(data["routes"][0]["duration"])
        except Exception:
            pass
        # Fallback : 30 km/h en ville
        dist = _haversine_m(driver.current_location.y if hasattr(driver.current_location, 'y') else 0,
                             driver.current_location.x if hasattr(driver.current_location, 'x') else 0,
                             dest_lat, dest_lng)
        return int(dist / (30 * 1000 / 3600))

    def _compute_score(self, driver: DriverProfile, distance_m: float) -> float:
        """Score composite : rating (50%) + proximité (40%) + expérience (10%)."""
        rating_score = float(driver.rating) / 5.0 * 50
        prox_score = max(0, 40 - (distance_m / 500))  # -1pt/500m
        exp_score = min(10, (driver.total_rides + driver.total_deliveries) / 50)
        return rating_score + prox_score + exp_score


async def get_osrm_route(
    origin_lat: float, origin_lng: float,
    dest_lat: float, dest_lng: float,
    waypoints: list[tuple[float, float]] | None = None,
) -> dict | None:
    """Récupère la route complète OSRM (GeoJSON + distance + durée)."""
    coords = [(origin_lng, origin_lat)]
    if waypoints:
        coords.extend(waypoints)
    coords.append((dest_lng, dest_lat))

    coord_str = ";".join(f"{lng},{lat}" for lng, lat in coords)
    url = f"{settings.osrm_base_url}/route/v1/driving/{coord_str}?overview=full&geometries=geojson"

    try:
        async with httpx.AsyncClient(timeout=10.0) as client:
            resp = await client.get(url)
            data = resp.json()
            if data.get("code") == "Ok":
                route = data["routes"][0]
                return {
                    "geometry": route["geometry"],
                    "distance_m": int(route["distance"]),
                    "duration_s": int(route["duration"]),
                    "legs": route.get("legs", []),
                }
    except Exception:
        pass
    return None


def _haversine_m(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Distance Haversine en mètres (fallback OSRM)."""
    import math
    R = 6_371_000
    phi1, phi2 = math.radians(lat1), math.radians(lat2)
    dphi = math.radians(lat2 - lat1)
    dlambda = math.radians(lon2 - lon1)
    a = math.sin(dphi / 2) ** 2 + math.cos(phi1) * math.cos(phi2) * math.sin(dlambda / 2) ** 2
    return R * 2 * math.atan2(math.sqrt(a), math.sqrt(1 - a))
