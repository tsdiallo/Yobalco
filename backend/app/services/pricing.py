"""
Service de tarification dynamique.
Calcule le prix de course/livraison basé sur : distance, durée, catégorie, surge, zone.
Tous les montants sont en centimes XOF (1 FCFA = 1 centime dans notre modèle).
"""
from dataclasses import dataclass
from datetime import UTC, datetime

from app.core.config import settings
from app.models.ride import RideCategory


@dataclass
class PriceBreakdown:
    base_fare: int          # centimes XOF
    distance_cost: int
    time_cost: int
    surge_multiplier: float
    platform_fee: int
    insurance_fee: int
    total: int
    min_fare: int
    currency: str = "XOF"


# Tarifs de base Dakar (centimes XOF)
VTC_TARIFFS = {
    RideCategory.eco: {
        "base_fare": 100_000,     # 1000 FCFA
        "per_km": 40_000,         # 400 FCFA/km
        "per_minute": 5_000,      # 50 FCFA/min
        "minimum_fare": 150_000,  # 1500 FCFA
    },
    RideCategory.comfort: {
        "base_fare": 150_000,
        "per_km": 60_000,
        "per_minute": 8_000,
        "minimum_fare": 250_000,
    },
    RideCategory.van: {
        "base_fare": 200_000,
        "per_km": 80_000,
        "per_minute": 10_000,
        "minimum_fare": 350_000,
    },
}

DELIVERY_TARIFFS = {
    "small": {
        "base_fare": 100_000,     # 1000 FCFA
        "per_km": 25_000,
        "minimum_fare": 100_000,
    },
    "medium": {
        "base_fare": 150_000,
        "per_km": 35_000,
        "minimum_fare": 150_000,
    },
    "large": {
        "base_fare": 250_000,
        "per_km": 50_000,
        "minimum_fare": 250_000,
    },
}

# Frais d'assurance (% valeur déclarée)
INSURANCE_RATE = 0.02  # 2%


class PricingService:

    def calculate_ride_price(
        self,
        category: RideCategory,
        distance_m: int,
        duration_s: int,
        surge_multiplier: float = 1.0,
        promo_discount: int = 0,
    ) -> PriceBreakdown:
        tariff = VTC_TARIFFS[category]
        distance_km = distance_m / 1000
        duration_min = duration_s / 60

        base = tariff["base_fare"]
        dist_cost = int(distance_km * tariff["per_km"])
        time_cost = int(duration_min * tariff["per_minute"])
        subtotal = int((base + dist_cost + time_cost) * surge_multiplier)
        subtotal = max(subtotal, tariff["minimum_fare"])
        subtotal -= promo_discount

        platform_fee = int(subtotal * settings.platform_fee_vtc / 100)
        total = subtotal

        return PriceBreakdown(
            base_fare=base,
            distance_cost=dist_cost,
            time_cost=time_cost,
            surge_multiplier=surge_multiplier,
            platform_fee=platform_fee,
            insurance_fee=0,
            total=total,
            min_fare=tariff["minimum_fare"],
        )

    def calculate_delivery_price(
        self,
        parcel_size: str,
        distance_m: int,
        declared_value: int = 0,
        surge_multiplier: float = 1.0,
    ) -> PriceBreakdown:
        tariff = DELIVERY_TARIFFS.get(parcel_size, DELIVERY_TARIFFS["medium"])
        distance_km = distance_m / 1000

        base = tariff["base_fare"]
        dist_cost = int(distance_km * tariff["per_km"])
        subtotal = int((base + dist_cost) * surge_multiplier)
        subtotal = max(subtotal, tariff["minimum_fare"])

        insurance_fee = int(declared_value * INSURANCE_RATE) if declared_value > 0 else 0
        platform_fee = int(subtotal * settings.platform_fee_delivery / 100)
        total = subtotal + insurance_fee

        return PriceBreakdown(
            base_fare=base,
            distance_cost=dist_cost,
            time_cost=0,
            surge_multiplier=surge_multiplier,
            platform_fee=platform_fee,
            insurance_fee=insurance_fee,
            total=total,
            min_fare=tariff["minimum_fare"],
        )

    def calculate_carpool_price(
        self,
        price_per_seat: int,
        seats: int,
    ) -> int:
        """Prix total pour une réservation covoiturage."""
        return price_per_seat * seats

    def get_driver_share(self, total: int, service_type: str) -> int:
        """Calcule la part chauffeur après commission plateforme."""
        fee_pct = {
            "vtc": settings.platform_fee_vtc,
            "delivery": settings.platform_fee_delivery,
            "carpool": settings.platform_fee_carpool,
        }.get(service_type, 15)
        return int(total * (100 - fee_pct) / 100)

    def get_current_surge(self, lat: float, lng: float) -> float:
        """
        Surge pricing basé sur l'offre/demande.
        V0 : règles simples (heures de pointe, météo).
        V1 : ML model.
        """
        now = datetime.now(UTC)
        hour = now.hour  # UTC → Dakar = UTC+0 (pas de décalage en hiver)

        # Heures de pointe Dakar
        is_peak = (7 <= hour <= 9) or (17 <= hour <= 20)
        is_night = hour >= 22 or hour <= 5

        if is_peak:
            return 1.5
        if is_night:
            return 1.3
        return 1.0
