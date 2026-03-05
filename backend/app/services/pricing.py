"""
Service de tarification dynamique — YobalCo.

Architecture en deux couches :
  1. Tarifs de base (règles fixes par catégorie/distance/durée)
  2. Couche IA (Ollama/Llama) : multiplicateur dynamique basé sur trafic,
     demande, météo, événements → admin garde le dernier mot via guardrails.

Tous les montants sont en centimes XOF (1 FCFA = 100 centimes dans la BD,
mais par convention YobalCo on stocke en centimes directs : 1000 FCFA = 100000).
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

from app.core.config import settings
from app.models.ride import RideCategory
from app.services.ai_pricing import (
    AIPricingResult,
    AIPricingService,
    DEFAULT_AI_PRICING_CONFIG,
    ai_pricing_service,
)


@dataclass
class PriceBreakdown:
    base_fare: int              # centimes XOF
    distance_cost: int
    time_cost: int
    surge_multiplier: float     # multiplicateur final appliqué (IA ou règle admin)
    platform_fee: int
    insurance_fee: int
    total: int
    min_fare: int
    currency: str = "XOF"
    ai_result: AIPricingResult | None = None   # détail décision IA (pour audit admin)


# ─────────────────────────────────────────────────────────────
# Tarifs de base Dakar (centimes XOF)
# ─────────────────────────────────────────────────────────────

VTC_TARIFFS = {
    RideCategory.eco: {
        "base_fare": 100_000,     # 1 000 FCFA
        "per_km": 40_000,         # 400 FCFA/km
        "per_minute": 5_000,      # 50 FCFA/min
        "minimum_fare": 150_000,  # 1 500 FCFA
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
        "base_fare": 100_000,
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

INSURANCE_RATE = 0.02  # 2% valeur déclarée


# ─────────────────────────────────────────────────────────────
# Service principal
# ─────────────────────────────────────────────────────────────

class PricingService:
    """
    Calcul des prix YobalCo.
    Les méthodes `calculate_ride_price` et `calculate_delivery_price` restent
    synchrones pour compatibilité. Pour profiter de l'IA, utiliser les variantes
    `async` (`calculate_ride_price_ai` / `calculate_delivery_price_ai`).
    """

    def __init__(self, ai_config: dict[str, Any] | None = None):
        self._ai_svc = AIPricingService(ai_config) if ai_config else ai_pricing_service

    # ── Méthodes synchrones (tarifs fixes) ───────────────────

    def calculate_ride_price(
        self,
        category: RideCategory,
        distance_m: int,
        duration_s: int,
        surge_multiplier: float = 1.0,
        promo_discount: int = 0,
    ) -> PriceBreakdown:
        """Prix VTC avec multiplicateur pré-calculé (simple ou issu d'un cache admin)."""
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

        return PriceBreakdown(
            base_fare=base,
            distance_cost=dist_cost,
            time_cost=time_cost,
            surge_multiplier=surge_multiplier,
            platform_fee=platform_fee,
            insurance_fee=0,
            total=subtotal,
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

    # ── Méthodes asynchrones avec couche IA ──────────────────

    async def calculate_ride_price_ai(
        self,
        category: RideCategory,
        distance_m: int,
        duration_s: int,
        *,
        # Contexte trafic (depuis OSRM ou proxy)
        free_flow_duration_s: int | None = None,
        # Contexte offre/demande (depuis Redis counters)
        active_drivers_nearby: int = 5,
        active_rides_last_5min: int = 3,
        weather_proxy: str = "clear",
        special_event: str | None = None,
        promo_discount: int = 0,
        # Config admin (si None → config globale)
        admin_config: dict[str, Any] | None = None,
    ) -> PriceBreakdown:
        """
        Prix VTC calculé avec multiplicateur IA Ollama.
        Le prix de base (sans IA) est calculé en premier pour ancrer l'IA.
        """
        tariff = VTC_TARIFFS[category]
        distance_km = distance_m / 1000
        duration_min = duration_s / 60

        base = tariff["base_fare"]
        dist_cost = int(distance_km * tariff["per_km"])
        time_cost = int(duration_min * tariff["per_minute"])
        base_subtotal = base + dist_cost + time_cost  # sans surge
        base_price_fcfa = base_subtotal // 100  # centimes → FCFA pour le prompt

        # Appel IA
        ctx = self._ai_svc.build_context(
            service_type="vtc",
            category=category.value,
            distance_km=distance_km,
            base_price_fcfa=base_price_fcfa,
            osrm_duration_s=duration_s,
            free_flow_duration_s=free_flow_duration_s or int(duration_s * 0.7),
            active_drivers_nearby=active_drivers_nearby,
            active_rides_last_5min=active_rides_last_5min,
            weather_proxy=weather_proxy,
            special_event=special_event,
            admin_config=admin_config,
        )
        ai_result = await self._ai_svc.compute_multiplier(ctx)
        multiplier = ai_result.final_multiplier

        subtotal = int(base_subtotal * multiplier)
        subtotal = max(subtotal, tariff["minimum_fare"])
        subtotal -= promo_discount

        platform_fee = int(subtotal * settings.platform_fee_vtc / 100)

        return PriceBreakdown(
            base_fare=base,
            distance_cost=dist_cost,
            time_cost=time_cost,
            surge_multiplier=multiplier,
            platform_fee=platform_fee,
            insurance_fee=0,
            total=subtotal,
            min_fare=tariff["minimum_fare"],
            ai_result=ai_result,
        )

    async def calculate_delivery_price_ai(
        self,
        parcel_size: str,
        distance_m: int,
        declared_value: int = 0,
        *,
        free_flow_duration_s: int | None = None,
        osrm_duration_s: int = 600,
        active_drivers_nearby: int = 3,
        active_rides_last_5min: int = 2,
        weather_proxy: str = "clear",
        special_event: str | None = None,
        admin_config: dict[str, Any] | None = None,
    ) -> PriceBreakdown:
        """Prix livraison calculé avec multiplicateur IA Ollama."""
        tariff = DELIVERY_TARIFFS.get(parcel_size, DELIVERY_TARIFFS["medium"])
        distance_km = distance_m / 1000

        base = tariff["base_fare"]
        dist_cost = int(distance_km * tariff["per_km"])
        base_subtotal = base + dist_cost
        base_price_fcfa = base_subtotal // 100

        ctx = self._ai_svc.build_context(
            service_type="delivery",
            category=parcel_size,
            distance_km=distance_km,
            base_price_fcfa=base_price_fcfa,
            osrm_duration_s=osrm_duration_s,
            free_flow_duration_s=free_flow_duration_s or int(osrm_duration_s * 0.7),
            active_drivers_nearby=active_drivers_nearby,
            active_rides_last_5min=active_rides_last_5min,
            weather_proxy=weather_proxy,
            special_event=special_event,
            admin_config=admin_config,
        )
        ai_result = await self._ai_svc.compute_multiplier(ctx)
        multiplier = ai_result.final_multiplier

        subtotal = int(base_subtotal * multiplier)
        subtotal = max(subtotal, tariff["minimum_fare"])

        insurance_fee = int(declared_value * INSURANCE_RATE) if declared_value > 0 else 0
        platform_fee = int(subtotal * settings.platform_fee_delivery / 100)
        total = subtotal + insurance_fee

        return PriceBreakdown(
            base_fare=base,
            distance_cost=dist_cost,
            time_cost=0,
            surge_multiplier=multiplier,
            platform_fee=platform_fee,
            insurance_fee=insurance_fee,
            total=total,
            min_fare=tariff["minimum_fare"],
            ai_result=ai_result,
        )

    # ── Utilitaires ───────────────────────────────────────────

    def calculate_carpool_price(self, price_per_seat: int, seats: int) -> int:
        return price_per_seat * seats

    def get_driver_share(self, total: int, service_type: str) -> int:
        fee_pct = {
            "vtc": settings.platform_fee_vtc,
            "delivery": settings.platform_fee_delivery,
            "carpool": settings.platform_fee_carpool,
        }.get(service_type, 15)
        return int(total * (100 - fee_pct) / 100)

    def get_current_surge(self, lat: float, lng: float) -> float:
        """
        Surge synchrone (utilisé comme fallback quand l'IA n'est pas disponible
        ou pour les appels legacy qui ne passent pas de contexte complet).
        """
        now = datetime.now(UTC)
        hour = now.hour
        is_peak = (7 <= hour <= 9) or (17 <= hour <= 20)
        is_night = hour >= 22 or hour <= 5

        if is_peak:
            return 1.5
        if is_night:
            return 1.3
        return 1.0
