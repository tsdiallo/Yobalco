"""
Service de tarification IA — YobalCo
Utilise Ollama/Llama pour calculer dynamiquement les prix selon :
  - Distance & durée estimée (OSRM)
  - Trafic (ratio durée réelle / durée libre)
  - Heure, jour, météo proxy
  - Offre (chauffeurs disponibles) / demande (rides actifs)
  - Événements locaux (saison, jours fériés sénégalais)
  - Paramètres admin (guardrails, modèle, poids)

L'admin garde le dernier mot : multiplicateur min/max, kill-switch, override manuel.
"""

from __future__ import annotations

import json
import logging
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any

import httpx

from app.core.config import settings

log = logging.getLogger(__name__)

# ─────────────────────────────────────────────────────────────
# Configuration IA pricing (stockée en Redis ou par défaut ici)
# L'admin peut modifier ces valeurs via l'API
# ─────────────────────────────────────────────────────────────

DEFAULT_AI_PRICING_CONFIG: dict[str, Any] = {
    "enabled": True,
    "model": "llama3.2:3b",          # modèle Ollama
    "min_multiplier": 0.8,            # jamais < 80% du prix de base
    "max_multiplier": 3.0,            # jamais > 3× le prix de base
    "timeout_seconds": 8,             # fallback rapide si Ollama lent
    "factors": {
        "traffic_weight": 0.30,       # 30% du score final
        "demand_weight": 0.25,        # 25%
        "time_weight": 0.20,          # 20%
        "weather_weight": 0.10,       # 10%
        "event_weight": 0.15,         # 15%
    },
    "log_decisions": True,            # enregistrer chaque décision IA
}


@dataclass
class TrafficContext:
    """Contexte trafic calculé depuis OSRM (comparaison durée réelle vs route libre)."""
    osrm_duration_s: int          # durée OSRM actuelle (avec trafic approximé)
    free_flow_duration_s: int     # durée idéale à vide (estimation)
    congestion_ratio: float       # > 1 = embouteillages (ex : 1.8 = 80% plus lent)
    congestion_label: str         # "free" | "light" | "moderate" | "heavy" | "standstill"


@dataclass
class DemandContext:
    """Contexte offre/demande en temps réel."""
    active_drivers_nearby: int    # chauffeurs disponibles dans un rayon de 3 km
    active_rides_last_5min: int   # demandes récentes dans la zone
    demand_ratio: float           # rides / drivers (> 1 = surdemande)


@dataclass
class AIPricingContext:
    """Agrégation complète des facteurs pour le prompt Ollama."""
    service_type: str             # "vtc" | "delivery"
    category: str                 # "eco" | "comfort" | "van" | "small" | "medium" | "large"
    distance_km: float
    base_price_fcfa: int          # prix de base sans IA (en FCFA)
    traffic: TrafficContext
    demand: DemandContext
    hour_of_day: int              # heure locale Dakar (UTC+0)
    day_of_week: int              # 0=lundi, 6=dimanche
    is_public_holiday: bool
    weather_proxy: str            # "clear" | "rain" | "harmattan"
    special_event: str | None     # "Tabaski" | "Magal" | "match_football" | None
    admin_config: dict[str, Any]  # config IA courante (depuis Redis/DB)


@dataclass
class AIPricingResult:
    """Résultat de la décision IA, après application des guardrails admin."""
    suggested_multiplier: float   # entre min_multiplier et max_multiplier
    final_multiplier: float       # après enforcement guardrails
    clamped: bool                 # True si guardrail appliqué
    reasoning: str                # explication brève de l'IA
    factors_used: dict[str, float]
    model_used: str
    duration_ms: int
    fallback_used: bool = False   # True si Ollama a échoué, règles simples utilisées


# ─────────────────────────────────────────────────────────────
# Jours fériés sénégalais (dates fixes)
# ─────────────────────────────────────────────────────────────

SENEGAL_FIXED_HOLIDAYS = {
    (1, 1): "Jour de l'An",
    (4, 4): "Journée de l'Indépendance",
    (5, 1): "Fête du Travail",
    (8, 15): "Assomption",
    (11, 1): "Toussaint",
    (12, 25): "Noël",
}


def _is_senegal_holiday(dt: datetime) -> bool:
    return (dt.month, dt.day) in SENEGAL_FIXED_HOLIDAYS


def _traffic_label(ratio: float) -> str:
    if ratio < 1.15:
        return "free"
    if ratio < 1.4:
        return "light"
    if ratio < 1.8:
        return "moderate"
    if ratio < 2.5:
        return "heavy"
    return "standstill"


# ─────────────────────────────────────────────────────────────
# Prompt Ollama
# ─────────────────────────────────────────────────────────────

_SYSTEM_PROMPT = """Tu es un moteur de tarification dynamique pour YobalCo,
une super-app de mobilité à Dakar, Sénégal. Tu analyses les facteurs de contexte
et proposes un multiplicateur de prix PRÉCIS entre {min_mult} et {max_mult}.

RÈGLES ABSOLUES :
1. Réponds UNIQUEMENT en JSON valide, aucun texte autour.
2. Le multiplicateur doit être entre {min_mult} et {max_mult}.
3. Tiens compte des réalités de Dakar (trafic Plateau, Sacré-Cœur, Almadies,
   fêtes musulmanes Tabaski/Korité/Gamou, match CAN/équipe nationale).
4. Un multiplicateur de 1.0 = prix standard. 1.5 = +50%. 0.9 = -10%.
5. Justifie en max 2 phrases concises en français.

Format de réponse :
{{"multiplier": 1.35, "reasoning": "Trafic modéré heure de pointe, forte demande zone Plateau.", "factors": {{"traffic": 0.4, "demand": 0.3, "time": 0.2, "weather": 0.0, "event": 0.1}}}}
"""

_USER_PROMPT_TEMPLATE = """Contexte de la course :
- Service : {service_type} ({category})
- Distance : {distance_km:.1f} km
- Prix de base (règles fixes) : {base_price_fcfa} FCFA
- Trafic : {congestion_label} (ratio {congestion_ratio:.2f}x)
- Chauffeurs disponibles (3 km) : {active_drivers}
- Courses récentes (5 min) : {active_rides}
- Ratio demande/offre : {demand_ratio:.2f}
- Heure : {hour:02d}h (Dakar), {day_name}
- Jour férié : {is_holiday}
- Météo : {weather}
- Événement spécial : {event}
- Multiplicateur min autorisé : {min_mult}
- Multiplicateur max autorisé : {max_mult}

Propose le multiplicateur optimal."""

_DAY_NAMES = ["lundi", "mardi", "mercredi", "jeudi", "vendredi", "samedi", "dimanche"]


class AIPricingService:
    """
    Service de tarification dynamique basé sur Ollama/Llama.
    Utilisé par PricingService comme couche IA par-dessus les tarifs de base.
    """

    def __init__(self, config: dict[str, Any] | None = None):
        self._config = config or DEFAULT_AI_PRICING_CONFIG.copy()

    # ── Public API ──────────────────────────────────────────

    async def compute_multiplier(self, ctx: AIPricingContext) -> AIPricingResult:
        """
        Calcule le multiplicateur de prix via Ollama.
        Si Ollama est indisponible (timeout / erreur), repli sur les règles simples.
        """
        if not self._config.get("enabled", True):
            return self._rule_based_fallback(ctx, reason="AI pricing disabled by admin")

        start = datetime.now(UTC)
        try:
            result = await self._call_ollama(ctx)
            duration_ms = int((datetime.now(UTC) - start).total_seconds() * 1000)
            result.duration_ms = duration_ms
            return result
        except Exception as exc:
            log.warning("Ollama AI pricing failed, using rule-based fallback", error=str(exc))
            return self._rule_based_fallback(ctx, reason=f"Ollama error: {exc}")

    def build_context(
        self,
        service_type: str,
        category: str,
        distance_km: float,
        base_price_fcfa: int,
        osrm_duration_s: int,
        free_flow_duration_s: int,
        active_drivers_nearby: int,
        active_rides_last_5min: int,
        weather_proxy: str = "clear",
        special_event: str | None = None,
        admin_config: dict[str, Any] | None = None,
    ) -> AIPricingContext:
        now = datetime.now(UTC)
        congestion_ratio = (
            osrm_duration_s / free_flow_duration_s if free_flow_duration_s > 0 else 1.0
        )
        demand_ratio = (
            active_rides_last_5min / active_drivers_nearby
            if active_drivers_nearby > 0
            else float(active_rides_last_5min) if active_rides_last_5min > 0 else 0.5
        )
        return AIPricingContext(
            service_type=service_type,
            category=category,
            distance_km=distance_km,
            base_price_fcfa=base_price_fcfa,
            traffic=TrafficContext(
                osrm_duration_s=osrm_duration_s,
                free_flow_duration_s=free_flow_duration_s,
                congestion_ratio=congestion_ratio,
                congestion_label=_traffic_label(congestion_ratio),
            ),
            demand=DemandContext(
                active_drivers_nearby=active_drivers_nearby,
                active_rides_last_5min=active_rides_last_5min,
                demand_ratio=demand_ratio,
            ),
            hour_of_day=now.hour,
            day_of_week=now.weekday(),
            is_public_holiday=_is_senegal_holiday(now),
            weather_proxy=weather_proxy,
            special_event=special_event,
            admin_config=admin_config or self._config,
        )

    # ── Private: Ollama call ────────────────────────────────

    async def _call_ollama(self, ctx: AIPricingContext) -> AIPricingResult:
        cfg = ctx.admin_config
        min_mult = cfg.get("min_multiplier", DEFAULT_AI_PRICING_CONFIG["min_multiplier"])
        max_mult = cfg.get("max_multiplier", DEFAULT_AI_PRICING_CONFIG["max_multiplier"])
        model = cfg.get("model", DEFAULT_AI_PRICING_CONFIG["model"])
        timeout = cfg.get("timeout_seconds", DEFAULT_AI_PRICING_CONFIG["timeout_seconds"])

        system_prompt = _SYSTEM_PROMPT.format(min_mult=min_mult, max_mult=max_mult)
        user_prompt = _USER_PROMPT_TEMPLATE.format(
            service_type=ctx.service_type,
            category=ctx.category,
            distance_km=ctx.distance_km,
            base_price_fcfa=ctx.base_price_fcfa,
            congestion_label=ctx.traffic.congestion_label,
            congestion_ratio=ctx.traffic.congestion_ratio,
            active_drivers=ctx.demand.active_drivers_nearby,
            active_rides=ctx.demand.active_rides_last_5min,
            demand_ratio=ctx.demand.demand_ratio,
            hour=ctx.hour_of_day,
            day_name=_DAY_NAMES[ctx.day_of_week],
            is_holiday="oui" if ctx.is_public_holiday else "non",
            weather=ctx.weather_proxy,
            event=ctx.special_event or "aucun",
            min_mult=min_mult,
            max_mult=max_mult,
        )

        payload = {
            "model": model,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
            "stream": False,
            "format": "json",
            "options": {"temperature": 0.2, "num_predict": 256},
        }

        async with httpx.AsyncClient(timeout=timeout) as client:
            resp = await client.post(
                f"{settings.ollama_base_url}/api/chat",
                json=payload,
            )
            resp.raise_for_status()

        raw = resp.json()
        content = raw["message"]["content"]
        parsed = json.loads(content)

        suggested = float(parsed.get("multiplier", 1.0))
        reasoning = parsed.get("reasoning", "")
        factors = parsed.get("factors", {})

        # Enforce guardrails
        clamped = suggested < min_mult or suggested > max_mult
        final = max(min_mult, min(max_mult, suggested))

        return AIPricingResult(
            suggested_multiplier=suggested,
            final_multiplier=final,
            clamped=clamped,
            reasoning=reasoning,
            factors_used=factors,
            model_used=model,
            duration_ms=0,  # set by caller
            fallback_used=False,
        )

    # ── Private: rule-based fallback ────────────────────────

    def _rule_based_fallback(self, ctx: AIPricingContext, reason: str) -> AIPricingResult:
        """
        Règles simples déterministes si Ollama est indisponible.
        Miroir de l'ancienne logique get_current_surge().
        """
        cfg = ctx.admin_config
        min_mult = cfg.get("min_multiplier", DEFAULT_AI_PRICING_CONFIG["min_multiplier"])
        max_mult = cfg.get("max_multiplier", DEFAULT_AI_PRICING_CONFIG["max_multiplier"])

        score = 1.0

        # Trafic
        cr = ctx.traffic.congestion_ratio
        if cr >= 2.0:
            score += 0.4
        elif cr >= 1.5:
            score += 0.25
        elif cr >= 1.2:
            score += 0.1

        # Heure de pointe Dakar
        h = ctx.hour_of_day
        if 7 <= h <= 9 or 17 <= h <= 20:
            score += 0.3
        elif h >= 22 or h <= 5:
            score += 0.2

        # Demande > offre
        dr = ctx.demand.demand_ratio
        if dr > 2.0:
            score += 0.3
        elif dr > 1.2:
            score += 0.15

        # Jour férié / événement
        if ctx.is_public_holiday or ctx.special_event:
            score += 0.2

        # Météo
        if ctx.weather_proxy == "rain":
            score += 0.25

        final = max(min_mult, min(max_mult, score))

        return AIPricingResult(
            suggested_multiplier=score,
            final_multiplier=final,
            clamped=score != final,
            reasoning=f"Règles déterministes ({reason}). Trafic={ctx.traffic.congestion_label}, "
                      f"demande={ctx.demand.demand_ratio:.1f}x.",
            factors_used={
                "traffic": min(cr - 1, 0.5),
                "demand": min(dr - 0.5, 0.5),
                "time": 0.3 if (7 <= h <= 9 or 17 <= h <= 20) else 0.0,
                "weather": 0.25 if ctx.weather_proxy == "rain" else 0.0,
                "event": 0.2 if (ctx.is_public_holiday or ctx.special_event) else 0.0,
            },
            model_used="rule-based-fallback",
            duration_ms=0,
            fallback_used=True,
        )


# Singleton
ai_pricing_service = AIPricingService()
