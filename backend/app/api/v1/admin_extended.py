"""
Admin étendu — fonctionnalités supplémentaires :
  - Gestion tarification + surge
  - Codes promo
  - Payout manuel chauffeurs
  - Audit logs
  - Statistiques avancées
  - Gestion zones géographiques
  - Configuration IA pricing (Ollama/Llama)
"""
import json
from datetime import UTC, datetime
from typing import Any
from uuid import UUID

import redis.asyncio as aioredis
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import func, select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.database import get_db
from app.core.deps import RequireAdmin
from app.models.driver import DriverProfile
from app.models.payment import LedgerEntryType, Payment, PaymentStatus, WalletLedger
from app.models.user import User
from app.services.ai_pricing import DEFAULT_AI_PRICING_CONFIG, AIPricingService
from app.services.pricing import PricingService

router = APIRouter(prefix="/admin", tags=["admin"])


# ============================================================
# TARIFICATION DYNAMIQUE
# ============================================================

class UpdatePricingBody(BaseModel):
    service_type: str              # 'vtc', 'delivery', 'carpool'
    category: str | None = None   # 'eco', 'comfort', 'van', 'small', 'medium', 'large'
    base_fare: int                 # centimes XOF
    per_km: int
    per_minute: int = 0
    minimum_fare: int
    platform_fee_pct: float


class CreateSurgeBody(BaseModel):
    multiplier: float              # ex: 1.5
    reason: str                    # "Pluie", "Match football", "Heure de pointe"
    duration_minutes: int          # durée du surge
    zone: str | None = None        # GeoJSON polygon (optionnel)


@router.get("/pricing")
async def list_pricing_rules(
    _admin: RequireAdmin,
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(text("""
        SELECT id, name, service_type, category, base_fare, per_km, per_minute,
               minimum_fare, platform_fee_pct, is_active, effective_from
        FROM pricing_rules
        ORDER BY service_type, category
    """))
    rows = result.mappings().all()
    return [dict(r) for r in rows]


@router.post("/pricing", status_code=201)
async def create_pricing_rule(
    body: UpdatePricingBody,
    admin: RequireAdmin,
    db: AsyncSession = Depends(get_db),
):
    """Crée une nouvelle règle tarifaire (désactive les anciennes du même type/catégorie)."""
    # Désactiver les règles actives existantes pour ce type/catégorie
    await db.execute(text("""
        UPDATE pricing_rules SET is_active = false
        WHERE service_type = :service_type
          AND (category = :category OR (:category IS NULL AND category IS NULL))
          AND is_active = true
    """), {"service_type": body.service_type, "category": body.category})

    name = f"{body.service_type}_{body.category or 'default'}_{datetime.now(UTC).strftime('%Y%m%d')}"
    result = await db.execute(text("""
        INSERT INTO pricing_rules
          (name, service_type, category, base_fare, per_km, per_minute,
           minimum_fare, platform_fee_pct, is_active, effective_from)
        VALUES (:name, :service_type, :category, :base_fare, :per_km, :per_minute,
                :minimum_fare, :platform_fee_pct, true, NOW())
        RETURNING id
    """), {
        "name": name,
        "service_type": body.service_type,
        "category": body.category,
        "base_fare": body.base_fare,
        "per_km": body.per_km,
        "per_minute": body.per_minute,
        "minimum_fare": body.minimum_fare,
        "platform_fee_pct": body.platform_fee_pct,
    })
    await db.commit()
    row = result.first()
    return {"id": str(row[0]), "message": "Règle tarifaire créée"}


@router.post("/pricing/surge")
async def create_surge(
    body: CreateSurgeBody,
    admin: RequireAdmin,
    db: AsyncSession = Depends(get_db),
):
    """Déclenche un surge pricing (ex: événement, météo)."""
    from datetime import timedelta
    ends_at = datetime.now(UTC) + timedelta(minutes=body.duration_minutes)

    await db.execute(text("""
        INSERT INTO surge_events (multiplier, reason, starts_at, ends_at)
        VALUES (:multiplier, :reason, NOW(), :ends_at)
    """), {"multiplier": body.multiplier, "reason": body.reason, "ends_at": ends_at})
    await db.commit()

    # Invalider le cache surge Redis
    import redis.asyncio as aioredis
    from app.core.config import settings
    r = await aioredis.from_url(settings.redis_url)
    await r.delete("surge:dakar:current")
    await r.aclose()

    return {
        "message": f"Surge x{body.multiplier} activé pendant {body.duration_minutes} minutes",
        "reason": body.reason,
        "ends_at": ends_at.isoformat(),
    }


@router.get("/pricing/surge/active")
async def get_active_surge(
    _admin: RequireAdmin,
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(text("""
        SELECT id, multiplier, reason, starts_at, ends_at
        FROM surge_events
        WHERE ends_at > NOW()
        ORDER BY starts_at DESC
    """))
    rows = result.mappings().all()
    return [dict(r) for r in rows]


# ============================================================
# CODES PROMO
# ============================================================

class CreatePromoBody(BaseModel):
    code: str
    description: str | None = None
    discount_type: str          # 'percent' ou 'fixed'
    discount_value: int         # % ou centimes XOF
    max_uses: int | None = None
    min_order_amount: int = 0
    service_types: list[str] = []  # [] = tous
    valid_from: datetime
    valid_until: datetime


@router.get("/promo-codes")
async def list_promo_codes(
    _admin: RequireAdmin,
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(text("""
        SELECT id, code, description, discount_type, discount_value,
               max_uses, used_count, min_order_amount, service_types,
               valid_from, valid_until, is_active
        FROM promo_codes
        ORDER BY created_at DESC
    """))
    return [dict(r) for r in result.mappings().all()]


@router.post("/promo-codes", status_code=201)
async def create_promo_code(
    body: CreatePromoBody,
    admin: RequireAdmin,
    db: AsyncSession = Depends(get_db),
):
    # Vérifier unicité du code
    existing = await db.execute(
        text("SELECT id FROM promo_codes WHERE code = :code"),
        {"code": body.code.upper()},
    )
    if existing.first():
        raise HTTPException(status_code=400, detail=f"Code '{body.code}' déjà existant")

    import json
    result = await db.execute(text("""
        INSERT INTO promo_codes
          (code, description, discount_type, discount_value, max_uses,
           min_order_amount, service_types, valid_from, valid_until, is_active)
        VALUES (:code, :desc, :dtype, :dvalue, :max_uses,
                :min_order, :stypes::text[], :valid_from, :valid_until, true)
        RETURNING id
    """), {
        "code": body.code.upper(),
        "desc": body.description,
        "dtype": body.discount_type,
        "dvalue": body.discount_value,
        "max_uses": body.max_uses,
        "min_order": body.min_order_amount,
        "stypes": "{" + ",".join(body.service_types) + "}" if body.service_types else "{}",
        "valid_from": body.valid_from,
        "valid_until": body.valid_until,
    })
    await db.commit()
    row = result.first()
    return {"id": str(row[0]), "code": body.code.upper(), "message": "Code promo créé"}


@router.delete("/promo-codes/{code}")
async def deactivate_promo(
    code: str,
    admin: RequireAdmin,
    db: AsyncSession = Depends(get_db),
):
    await db.execute(
        text("UPDATE promo_codes SET is_active = false WHERE code = :code"),
        {"code": code.upper()},
    )
    await db.commit()
    return {"message": f"Code '{code}' désactivé"}


@router.get("/promo-codes/{code}/stats")
async def promo_stats(
    code: str,
    _admin: RequireAdmin,
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(text("""
        SELECT code, discount_type, discount_value, max_uses, used_count,
               valid_from, valid_until, is_active,
               (max_uses - used_count) as remaining_uses
        FROM promo_codes WHERE code = :code
    """), {"code": code.upper()})
    row = result.mappings().first()
    if not row:
        raise HTTPException(status_code=404, detail="Code introuvable")
    return dict(row)


# ============================================================
# PAYOUT CHAUFFEURS
# ============================================================

class PayoutBody(BaseModel):
    driver_id: UUID
    amount: int          # centimes XOF
    note: str | None = None


@router.get("/drivers/{driver_id}/earnings")
async def get_driver_earnings(
    driver_id: UUID,
    _admin: RequireAdmin,
    db: AsyncSession = Depends(get_db),
):
    """Résumé des gains d'un chauffeur + historique ledger."""
    driver_result = await db.execute(
        select(DriverProfile).where(DriverProfile.id == driver_id)
    )
    driver = driver_result.scalar_one_or_none()
    if not driver:
        raise HTTPException(status_code=404, detail="Driver not found")

    # Résumé
    ledger_result = await db.execute(
        select(
            func.sum(WalletLedger.amount).filter(WalletLedger.amount > 0).label("total_earned"),
            func.sum(WalletLedger.amount).filter(WalletLedger.amount < 0).label("total_paid_out"),
            func.count().label("tx_count"),
        ).where(WalletLedger.user_id == driver.user_id)
    )
    stats = ledger_result.one()

    # Dernières transactions
    recent_result = await db.execute(
        select(WalletLedger)
        .where(WalletLedger.user_id == driver.user_id)
        .order_by(WalletLedger.created_at.desc())
        .limit(20)
    )
    recent = recent_result.scalars().all()

    return {
        "driver_id": str(driver_id),
        "wallet_balance": driver.wallet_balance,
        "total_earned": stats.total_earned or 0,
        "total_paid_out": abs(stats.total_paid_out or 0),
        "transaction_count": stats.tx_count,
        "recent_transactions": [
            {
                "id": e.id,
                "type": e.entry_type.value,
                "amount": e.amount,
                "balance_after": e.balance_after,
                "description": e.description,
                "created_at": e.created_at.isoformat(),
            }
            for e in recent
        ],
    }


@router.post("/drivers/payout")
async def manual_payout(
    body: PayoutBody,
    admin: RequireAdmin,
    db: AsyncSession = Depends(get_db),
):
    """
    Paiement manuel vers un chauffeur (wave/OM).
    En pratique : intègre l'API Wave Business pour payout.
    """
    driver_result = await db.execute(
        select(DriverProfile).where(DriverProfile.id == body.driver_id)
    )
    driver = driver_result.scalar_one_or_none()
    if not driver:
        raise HTTPException(status_code=404, detail="Driver not found")

    if driver.wallet_balance < body.amount:
        raise HTTPException(
            status_code=400,
            detail=f"Solde insuffisant: {driver.wallet_balance} < {body.amount}",
        )

    # Déduire du wallet
    balance_before = driver.wallet_balance
    driver.wallet_balance -= body.amount

    # Ledger payout
    ledger = WalletLedger(
        user_id=driver.user_id,
        entry_type=LedgerEntryType.driver_payout,
        amount=-body.amount,
        balance_before=balance_before,
        balance_after=driver.wallet_balance,
        description=body.note or f"Payout manuel par admin {admin.id}",
    )
    db.add(ledger)

    # Audit log
    await db.execute(text("""
        INSERT INTO audit_logs (actor_id, actor_role, action, resource_type, resource_id, changes)
        VALUES (:actor, :role, 'driver.payout', 'driver_profile', :res_id, :changes::jsonb)
    """), {
        "actor": str(admin.id),
        "role": admin.role.value,
        "res_id": str(body.driver_id),
        "changes": __import__("json").dumps({
            "amount": body.amount,
            "note": body.note,
            "balance_before": balance_before,
            "balance_after": driver.wallet_balance,
        }),
    })

    await db.commit()

    # TODO: déclencher le vrai paiement Wave Business API
    # wave_payout(driver.phone, body.amount)

    return {
        "message": f"Payout de {body.amount // 100} FCFA enregistré pour le driver",
        "new_balance": driver.wallet_balance,
    }


@router.get("/drivers/pending-payouts")
async def pending_payouts(
    _admin: RequireAdmin,
    min_balance: int = 500_000,  # 5 000 FCFA minimum
    db: AsyncSession = Depends(get_db),
):
    """Liste les chauffeurs éligibles à un payout automatique."""
    result = await db.execute(
        select(DriverProfile, User)
        .join(User, User.id == DriverProfile.user_id)
        .where(DriverProfile.wallet_balance >= min_balance)
        .order_by(DriverProfile.wallet_balance.desc())
    )
    rows = result.all()
    return [
        {
            "driver_id": str(d.id),
            "name": u.full_name,
            "phone": u.phone,
            "wallet_balance": d.wallet_balance,
            "formatted": f"{d.wallet_balance // 100:,} FCFA".replace(",", " "),
        }
        for d, u in rows
    ]


# ============================================================
# AUDIT LOGS
# ============================================================

@router.get("/audit-logs")
async def get_audit_logs(
    _admin: RequireAdmin,
    actor_id: UUID | None = None,
    action: str | None = None,
    resource_type: str | None = None,
    page: int = 1,
    per_page: int = 50,
    db: AsyncSession = Depends(get_db),
):
    filters = ["1=1"]
    params: dict = {}

    if actor_id:
        filters.append("actor_id = :actor_id")
        params["actor_id"] = str(actor_id)
    if action:
        filters.append("action ILIKE :action")
        params["action"] = f"%{action}%"
    if resource_type:
        filters.append("resource_type = :resource_type")
        params["resource_type"] = resource_type

    where = " AND ".join(filters)
    offset = (page - 1) * per_page

    result = await db.execute(text(f"""
        SELECT al.id, al.actor_id, u.full_name as actor_name, al.actor_role,
               al.action, al.resource_type, al.resource_id, al.changes,
               al.ip_address, al.created_at
        FROM audit_logs al
        LEFT JOIN users u ON u.id = al.actor_id
        WHERE {where}
        ORDER BY al.created_at DESC
        LIMIT :limit OFFSET :offset
    """), {**params, "limit": per_page, "offset": offset})

    count_result = await db.execute(
        text(f"SELECT COUNT(*) FROM audit_logs WHERE {where}"), params
    )
    total = count_result.scalar()

    rows = result.mappings().all()
    return {
        "items": [dict(r) for r in rows],
        "total": total,
        "page": page,
        "pages": (total + per_page - 1) // per_page,
    }


# ============================================================
# STATISTIQUES AVANCÉES
# ============================================================

@router.get("/stats/revenue")
async def revenue_breakdown(
    _admin: RequireAdmin,
    period: str = "month",
    db: AsyncSession = Depends(get_db),
):
    """Revenus détaillés par source + commission plateforme."""
    from datetime import timedelta
    periods = {"today": 1, "week": 7, "month": 30, "year": 365}
    days = periods.get(period, 30)

    result = await db.execute(text(f"""
        SELECT
            reference_type,
            COUNT(*) as transactions,
            SUM(amount) as gross_revenue,
            SUM(platform_fee) as platform_revenue,
            SUM(driver_share) as driver_revenue,
            AVG(amount) as avg_transaction
        FROM payments
        WHERE status = 'captured'
          AND created_at >= NOW() - INTERVAL '{days} days'
        GROUP BY reference_type
        ORDER BY gross_revenue DESC
    """))

    rows = result.mappings().all()
    total_gross = sum(r["gross_revenue"] or 0 for r in rows)
    total_platform = sum(r["platform_revenue"] or 0 for r in rows)

    return {
        "period": period,
        "by_service": [dict(r) for r in rows],
        "totals": {
            "gross_revenue": total_gross,
            "platform_revenue": total_platform,
            "driver_revenue": total_gross - total_platform,
            "formatted_gross": f"{total_gross // 100:,} FCFA".replace(",", " "),
        },
    }


@router.get("/stats/drivers")
async def driver_stats(
    _admin: RequireAdmin,
    db: AsyncSession = Depends(get_db),
):
    """Statistiques chauffeurs : actifs, revenus, performance."""
    result = await db.execute(text("""
        SELECT
            dp.status,
            COUNT(*) as count,
            AVG(dp.rating) as avg_rating,
            SUM(dp.total_rides) as total_rides,
            SUM(dp.total_deliveries) as total_deliveries,
            SUM(dp.wallet_balance) as total_wallet_balance
        FROM driver_profiles dp
        GROUP BY dp.status
    """))
    by_status = [dict(r) for r in result.mappings().all()]

    # Top 10 drivers
    top_result = await db.execute(text("""
        SELECT dp.id, u.full_name, dp.rating, dp.total_rides, dp.total_deliveries,
               dp.total_earned, dp.status
        FROM driver_profiles dp
        JOIN users u ON u.id = dp.user_id
        ORDER BY dp.total_earned DESC
        LIMIT 10
    """))
    top_drivers = [dict(r) for r in top_result.mappings().all()]

    return {"by_status": by_status, "top_drivers": top_drivers}


@router.get("/stats/map/active-drivers")
async def active_drivers_map(
    _admin: RequireAdmin,
    db: AsyncSession = Depends(get_db),
):
    """Positions actuelles des chauffeurs disponibles (pour carte admin)."""
    result = await db.execute(text("""
        SELECT
            dp.id,
            u.full_name,
            dp.status,
            dp.rating,
            dp.active_modes,
            ST_X(dp.current_location::geometry) as lng,
            ST_Y(dp.current_location::geometry) as lat,
            dp.last_location_at
        FROM driver_profiles dp
        JOIN users u ON u.id = dp.user_id
        WHERE dp.current_location IS NOT NULL
          AND dp.status IN ('available', 'busy')
          AND dp.last_location_at > NOW() - INTERVAL '5 minutes'
    """))
    drivers = result.mappings().all()
    return {
        "type": "FeatureCollection",
        "features": [
            {
                "type": "Feature",
                "geometry": {"type": "Point", "coordinates": [d["lng"], d["lat"]]},
                "properties": {
                    "driver_id": str(d["id"]),
                    "name": d["full_name"],
                    "status": d["status"],
                    "rating": float(d["rating"]),
                    "modes": d["active_modes"],
                    "last_seen": d["last_location_at"].isoformat() if d["last_location_at"] else None,
                },
            }
            for d in drivers
        ],
    }


@router.get("/stats/retention")
async def user_retention(
    _admin: RequireAdmin,
    db: AsyncSession = Depends(get_db),
):
    """Métriques de rétention clients (DAU/WAU/MAU)."""
    result = await db.execute(text("""
        SELECT
            COUNT(DISTINCT CASE WHEN last_login_at >= NOW() - INTERVAL '1 day'
                THEN id END) as dau,
            COUNT(DISTINCT CASE WHEN last_login_at >= NOW() - INTERVAL '7 days'
                THEN id END) as wau,
            COUNT(DISTINCT CASE WHEN last_login_at >= NOW() - INTERVAL '30 days'
                THEN id END) as mau,
            COUNT(*) as total_users,
            COUNT(CASE WHEN status = 'active' THEN 1 END) as active_users,
            COUNT(CASE WHEN kyc_status = 'approved' THEN 1 END) as kyc_verified
        FROM users
        WHERE role = 'client'
    """))
    row = result.mappings().first()
    data = dict(row)
    mau = data.get("mau") or 1
    data["stickiness_dau_mau"] = round((data.get("dau") or 0) / mau * 100, 1)
    return data


# ============================================================
# IA PRICING — CONFIGURATION & CONTRÔLE ADMIN
# ============================================================

# Clé Redis pour la config IA pricing (partagée avec ai_pricing_service)
_AI_PRICING_CONFIG_KEY = "yobalco:ai_pricing:config"


async def _get_redis() -> aioredis.Redis:
    return aioredis.from_url(settings.redis_url, decode_responses=True)


async def _load_ai_config() -> dict[str, Any]:
    """Charge la config IA depuis Redis ou retourne les défauts."""
    try:
        r = await _get_redis()
        raw = await r.get(_AI_PRICING_CONFIG_KEY)
        await r.aclose()
        if raw:
            return json.loads(raw)
    except Exception:
        pass
    return DEFAULT_AI_PRICING_CONFIG.copy()


async def _save_ai_config(config: dict[str, Any]) -> None:
    r = await _get_redis()
    await r.set(_AI_PRICING_CONFIG_KEY, json.dumps(config))
    await r.aclose()


class AIPricingConfigBody(BaseModel):
    enabled: bool | None = None
    model: str | None = None
    min_multiplier: float | None = Field(None, ge=0.5, le=1.0)
    max_multiplier: float | None = Field(None, ge=1.0, le=5.0)
    timeout_seconds: int | None = Field(None, ge=2, le=30)
    log_decisions: bool | None = None
    factors: dict[str, float] | None = None


class AIPricingSimulateBody(BaseModel):
    service_type: str = "vtc"                 # 'vtc' | 'delivery'
    category: str = "eco"                     # 'eco'|'comfort'|'van'|'small'|...
    distance_km: float = Field(..., gt=0)
    base_price_fcfa: int = Field(..., gt=0)
    osrm_duration_s: int = 600
    free_flow_duration_s: int = 420
    active_drivers_nearby: int = 5
    active_rides_last_5min: int = 3
    weather_proxy: str = "clear"              # 'clear'|'rain'|'harmattan'
    special_event: str | None = None


@router.get("/ai-pricing/config")
async def get_ai_pricing_config(_admin: RequireAdmin):
    """Retourne la configuration actuelle du moteur IA de tarification."""
    config = await _load_ai_config()
    return {
        "config": config,
        "description": {
            "enabled": "Active/désactive la tarification IA (fallback = règles fixes)",
            "model": "Modèle Ollama utilisé (ex: llama3.2:3b, mistral:7b)",
            "min_multiplier": "Plancher du multiplicateur (ex: 0.8 = -20% max)",
            "max_multiplier": "Plafond du multiplicateur (ex: 3.0 = +200% max)",
            "timeout_seconds": "Timeout Ollama avant fallback règles déterministes",
            "log_decisions": "Enregistre chaque décision IA dans les logs",
            "factors": "Poids relatifs des facteurs (traffic, demand, time, weather, event)",
        },
    }


@router.put("/ai-pricing/config")
async def update_ai_pricing_config(
    body: AIPricingConfigBody,
    _admin: RequireAdmin,
):
    """
    Met à jour la configuration du moteur IA pricing.
    Les champs non fournis conservent leur valeur actuelle.
    Prise d'effet immédiate (Redis).
    """
    config = await _load_ai_config()

    if body.enabled is not None:
        config["enabled"] = body.enabled
    if body.model is not None:
        config["model"] = body.model
    if body.min_multiplier is not None:
        config["min_multiplier"] = body.min_multiplier
    if body.max_multiplier is not None:
        config["max_multiplier"] = body.max_multiplier
    if body.timeout_seconds is not None:
        config["timeout_seconds"] = body.timeout_seconds
    if body.log_decisions is not None:
        config["log_decisions"] = body.log_decisions
    if body.factors is not None:
        # Valider que les poids somment à ~1.0
        total_weight = sum(body.factors.values())
        if not (0.95 <= total_weight <= 1.05):
            raise HTTPException(
                status_code=422,
                detail=f"La somme des poids des facteurs doit être ≈ 1.0 (reçu: {total_weight:.2f})",
            )
        config["factors"] = body.factors

    # Valider la cohérence min/max
    if config["min_multiplier"] >= config["max_multiplier"]:
        raise HTTPException(
            status_code=422,
            detail="min_multiplier doit être strictement inférieur à max_multiplier",
        )

    await _save_ai_config(config)
    return {"status": "updated", "config": config}


@router.post("/ai-pricing/config/reset")
async def reset_ai_pricing_config(_admin: RequireAdmin):
    """Réinitialise la configuration IA aux valeurs par défaut."""
    await _save_ai_config(DEFAULT_AI_PRICING_CONFIG.copy())
    return {"status": "reset", "config": DEFAULT_AI_PRICING_CONFIG}


@router.post("/ai-pricing/simulate")
async def simulate_ai_pricing(
    body: AIPricingSimulateBody,
    _admin: RequireAdmin,
):
    """
    Simule une décision IA de tarification sans créer de course réelle.
    Permet à l'admin de tester différents scénarios (pluie, match, heure de pointe…).
    """
    config = await _load_ai_config()
    svc = AIPricingService(config)

    ctx = svc.build_context(
        service_type=body.service_type,
        category=body.category,
        distance_km=body.distance_km,
        base_price_fcfa=body.base_price_fcfa,
        osrm_duration_s=body.osrm_duration_s,
        free_flow_duration_s=body.free_flow_duration_s,
        active_drivers_nearby=body.active_drivers_nearby,
        active_rides_last_5min=body.active_rides_last_5min,
        weather_proxy=body.weather_proxy,
        special_event=body.special_event,
        admin_config=config,
    )

    result = await svc.compute_multiplier(ctx)

    estimated_price_fcfa = int(body.base_price_fcfa * result.final_multiplier)

    return {
        "simulation": {
            "input": {
                "service_type": body.service_type,
                "category": body.category,
                "distance_km": body.distance_km,
                "base_price_fcfa": body.base_price_fcfa,
                "traffic_ratio": ctx.traffic.congestion_ratio,
                "traffic_label": ctx.traffic.congestion_label,
                "demand_ratio": ctx.demand.demand_ratio,
                "hour_of_day": ctx.hour_of_day,
                "day_of_week": ctx.day_of_week,
                "is_public_holiday": ctx.is_public_holiday,
                "weather": body.weather_proxy,
                "special_event": body.special_event,
            },
            "ai_decision": {
                "suggested_multiplier": result.suggested_multiplier,
                "final_multiplier": result.final_multiplier,
                "guardrail_applied": result.clamped,
                "reasoning": result.reasoning,
                "factors_used": result.factors_used,
                "model_used": result.model_used,
                "duration_ms": result.duration_ms,
                "fallback_used": result.fallback_used,
            },
            "pricing": {
                "base_price_fcfa": body.base_price_fcfa,
                "estimated_price_fcfa": estimated_price_fcfa,
                "price_delta_fcfa": estimated_price_fcfa - body.base_price_fcfa,
                "price_delta_pct": round(
                    (result.final_multiplier - 1.0) * 100, 1
                ),
            },
        }
    }


@router.post("/ai-pricing/override")
async def create_price_override(
    body: dict,
    _admin: RequireAdmin,
):
    """
    Override manuel du prix pour une course/livraison spécifique.
    Utile pour corriger un prix IA jugé incohérent avant que le client ne paie.

    Body :
      - reference_type: 'ride' | 'delivery'
      - reference_id: UUID
      - override_price_fcfa: int (prix final en FCFA)
      - reason: str (obligatoire pour l'audit)
    """
    reference_type = body.get("reference_type")
    reference_id = body.get("reference_id")
    override_price = body.get("override_price_fcfa")
    reason = body.get("reason", "")

    if not all([reference_type, reference_id, override_price, reason]):
        raise HTTPException(
            status_code=422,
            detail="Champs requis : reference_type, reference_id, override_price_fcfa, reason",
        )

    if reference_type not in ("ride", "delivery"):
        raise HTTPException(status_code=422, detail="reference_type doit être 'ride' ou 'delivery'")

    if int(override_price) <= 0:
        raise HTTPException(status_code=422, detail="override_price_fcfa doit être > 0")

    # Stocker l'override dans Redis (courte durée — 30 min)
    r = await _get_redis()
    key = f"yobalco:price_override:{reference_type}:{reference_id}"
    await r.setex(
        key,
        1800,  # 30 minutes TTL
        json.dumps({
            "override_price_fcfa": int(override_price),
            "reason": reason,
            "set_at": datetime.now(UTC).isoformat(),
        }),
    )
    await r.aclose()

    return {
        "status": "override_set",
        "reference_type": reference_type,
        "reference_id": reference_id,
        "override_price_fcfa": int(override_price),
        "expires_in_seconds": 1800,
        "reason": reason,
    }


@router.get("/ai-pricing/override/{reference_type}/{reference_id}")
async def get_price_override(
    reference_type: str,
    reference_id: str,
    _admin: RequireAdmin,
):
    """Retourne l'override de prix actif pour une course/livraison (si existant)."""
    r = await _get_redis()
    key = f"yobalco:price_override:{reference_type}:{reference_id}"
    raw = await r.get(key)
    ttl = await r.ttl(key)
    await r.aclose()

    if not raw:
        return {"active": False}

    data = json.loads(raw)
    data["active"] = True
    data["ttl_seconds"] = ttl
    return data


@router.delete("/ai-pricing/override/{reference_type}/{reference_id}")
async def delete_price_override(
    reference_type: str,
    reference_id: str,
    _admin: RequireAdmin,
):
    """Supprime un override de prix (la prochaine estimation sera recalculée par l'IA)."""
    r = await _get_redis()
    key = f"yobalco:price_override:{reference_type}:{reference_id}"
    deleted = await r.delete(key)
    await r.aclose()

    return {"deleted": bool(deleted), "reference_type": reference_type, "reference_id": reference_id}


@router.get("/ai-pricing/status")
async def get_ai_pricing_status(_admin: RequireAdmin):
    """
    Vérifie l'état du moteur IA pricing :
    - Connexion Ollama
    - Modèle chargé
    - Config active
    """
    import httpx

    config = await _load_ai_config()
    ollama_ok = False
    ollama_model_loaded = False
    available_models: list[str] = []

    try:
        async with httpx.AsyncClient(timeout=3) as client:
            resp = await client.get(f"{settings.ollama_base_url}/api/tags")
            if resp.status_code == 200:
                ollama_ok = True
                models_data = resp.json().get("models", [])
                available_models = [m["name"] for m in models_data]
                ollama_model_loaded = config["model"] in available_models
    except Exception:
        pass

    return {
        "ai_pricing_enabled": config.get("enabled", False),
        "ollama": {
            "reachable": ollama_ok,
            "url": settings.ollama_base_url,
            "configured_model": config["model"],
            "model_loaded": ollama_model_loaded,
            "available_models": available_models,
        },
        "guardrails": {
            "min_multiplier": config["min_multiplier"],
            "max_multiplier": config["max_multiplier"],
            "timeout_seconds": config["timeout_seconds"],
        },
        "factors_weights": config.get("factors", DEFAULT_AI_PRICING_CONFIG["factors"]),
    }
