"""Routes paiements — Webhooks + escrow + wallet."""
import hashlib
from uuid import UUID

from fastapi import APIRouter, BackgroundTasks, Depends, Header, HTTPException, Request
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.database import get_db
from app.core.deps import CurrentUser
from app.core.security import generate_idempotency_key
from app.models.payment import LedgerEntryType, Payment, PaymentMethod, PaymentStatus, WalletLedger
from app.services.escrow import EscrowService
from app.services.payment_providers import get_payment_provider

router = APIRouter(tags=["payments"])


class InitiatePaymentRequest(BaseModel):
    reference_type: str
    reference_id: UUID
    payment_method: str
    idempotency_key: str | None = None


# ============================================================
# INITIER UN PAIEMENT
# ============================================================

@router.post("/payments/initiate", status_code=201)
async def initiate_payment(
    body: InitiatePaymentRequest,
    current_user: CurrentUser,
    db: AsyncSession = Depends(get_db),
):
    # Déterminer le montant selon le type de référence
    amount = await _get_reference_amount(body.reference_type, body.reference_id, db)
    if amount <= 0:
        raise HTTPException(status_code=400, detail="Invalid reference or zero amount")

    # Idempotency : éviter doubles paiements
    idem_key = body.idempotency_key or generate_idempotency_key(
        str(current_user.id), str(body.reference_id), body.payment_method
    )
    existing = await db.execute(
        select(Payment).where(Payment.idempotency_key == idem_key)
    )
    existing_payment = existing.scalar_one_or_none()
    if existing_payment:
        return _payment_to_session(existing_payment)

    # Wallet : déduction directe
    if body.payment_method == "wallet":
        return await _process_wallet_payment(
            user=current_user, reference_type=body.reference_type,
            reference_id=body.reference_id, amount=amount,
            idem_key=idem_key, db=db,
        )

    # Provider externe
    provider = get_payment_provider(body.payment_method)
    result = await provider.initiate_payment(
        amount_xof=amount,
        phone=current_user.phone,
        reference=idem_key,
        description=f"YobalCo {body.reference_type} {body.reference_id}",
        return_url=f"https://yobalco.sn/payment-return",
    )

    payment = Payment(
        idempotency_key=idem_key,
        reference_type=body.reference_type,
        reference_id=body.reference_id,
        payer_id=current_user.id,
        amount=amount,
        currency="XOF",
        payment_method=PaymentMethod(body.payment_method),
        provider=body.payment_method,
        provider_tx_id=result.provider_tx_id,
        provider_reference=result.provider_reference,
        provider_raw=result.raw_response,
        status=PaymentStatus.pending if result.success else PaymentStatus.failed,
        failure_message=result.error_message,
        is_escrow=body.reference_type == "delivery",
    )
    db.add(payment)
    await db.commit()

    if not result.success:
        raise HTTPException(status_code=400, detail=result.error_message)

    return _payment_to_session(payment, redirect_url=result.redirect_url)


# ============================================================
# WEBHOOKS PROVIDERS
# ============================================================

@router.post("/payments/webhooks/wave")
async def webhook_wave(
    request: Request,
    background_tasks: BackgroundTasks,
    db: AsyncSession = Depends(get_db),
    x_wave_signature: str | None = Header(None, alias="X-Wave-Signature"),
):
    body_bytes = await request.body()
    provider = get_payment_provider("wave")

    if x_wave_signature and not provider.verify_webhook(body_bytes, x_wave_signature):
        raise HTTPException(status_code=400, detail="Invalid webhook signature")

    payload = await request.json()
    parsed = provider.parse_webhook(payload)

    background_tasks.add_task(
        _process_webhook_payment, parsed, "wave", db
    )
    return {"status": "received"}


@router.post("/payments/webhooks/paydunya")
async def webhook_paydunya(
    request: Request,
    background_tasks: BackgroundTasks,
    db: AsyncSession = Depends(get_db),
):
    body_bytes = await request.body()
    payload = await request.json()

    provider = get_payment_provider("paydunya")
    hash_val = payload.get("data", {}).get("hash", "")
    if not provider.verify_webhook(body_bytes, hash_val):
        raise HTTPException(status_code=400, detail="Invalid webhook signature")

    parsed = provider.parse_webhook(payload)
    background_tasks.add_task(_process_webhook_payment, parsed, "paydunya", db)
    return {"status": "received"}


@router.post("/payments/webhooks/orange-money")
async def webhook_orange_money(
    request: Request,
    background_tasks: BackgroundTasks,
    db: AsyncSession = Depends(get_db),
):
    payload = await request.json()
    provider = get_payment_provider("orange_money")
    parsed = provider.parse_webhook(payload)
    background_tasks.add_task(_process_webhook_payment, parsed, "orange_money", db)
    return {"status": "received"}


async def _process_webhook_payment(parsed: dict, provider_name: str, db: AsyncSession):
    """Traite un webhook de paiement en background."""
    from app.core.database import AsyncSessionLocal
    async with AsyncSessionLocal() as session:
        # Chercher le paiement par référence provider
        result = await session.execute(
            select(Payment).where(
                Payment.provider_tx_id == parsed.get("provider_tx_id")
            )
        )
        payment = result.scalar_one_or_none()

        if not payment:
            # Essayer par client_reference
            result = await session.execute(
                select(Payment).where(
                    Payment.idempotency_key == parsed.get("client_reference")
                )
            )
            payment = result.scalar_one_or_none()

        if not payment:
            return

        if parsed["status"] == "completed" and payment.status == PaymentStatus.pending:
            payment.status = PaymentStatus.captured
            payment.webhook_payload = parsed

            # Si escrow livraison : lock
            if payment.is_escrow and not payment.escrow_released_at:
                escrow = EscrowService(session)
                try:
                    await escrow.lock_payment(payment.id)
                except Exception:
                    pass

        elif parsed["status"] == "failed":
            payment.status = PaymentStatus.failed

        await session.commit()


# ============================================================
# WALLET
# ============================================================

@router.get("/wallet/balance")
async def get_wallet_balance(current_user: CurrentUser):
    from app.models.driver import DriverProfile
    from app.core.database import AsyncSessionLocal

    balance = 0
    async with AsyncSessionLocal() as session:
        if current_user.role.value == "driver":
            result = await session.execute(
                select(DriverProfile).where(DriverProfile.user_id == current_user.id)
            )
            driver = result.scalar_one_or_none()
            if driver:
                balance = driver.wallet_balance

    return {
        "balance": balance,
        "currency": "XOF",
        "formatted": f"{balance // 100:,} FCFA".replace(",", " "),
    }


@router.get("/wallet/transactions")
async def get_wallet_transactions(
    current_user: CurrentUser,
    page: int = 1,
    per_page: int = 20,
    db: AsyncSession = Depends(get_db),
):
    offset = (page - 1) * per_page
    result = await db.execute(
        select(WalletLedger)
        .where(WalletLedger.user_id == current_user.id)
        .order_by(WalletLedger.created_at.desc())
        .offset(offset)
        .limit(per_page)
    )
    entries = result.scalars().all()

    from sqlalchemy import func
    count_result = await db.execute(
        select(func.count()).where(WalletLedger.user_id == current_user.id)
    )
    total = count_result.scalar()

    return {
        "items": [
            {
                "id": e.id,
                "entry_type": e.entry_type.value,
                "amount": e.amount,
                "balance_after": e.balance_after,
                "description": e.description,
                "created_at": e.created_at.isoformat(),
            }
            for e in entries
        ],
        "total": total,
        "page": page,
        "pages": (total + per_page - 1) // per_page,
    }


@router.get("/payments/{payment_id}")
async def get_payment(
    payment_id: UUID,
    current_user: CurrentUser,
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(select(Payment).where(Payment.id == payment_id))
    payment = result.scalar_one_or_none()
    if not payment:
        raise HTTPException(status_code=404, detail="Payment not found")

    if str(payment.payer_id) != str(current_user.id):
        from app.models.user import UserRole
        if current_user.role not in (UserRole.admin, UserRole.superadmin):
            raise HTTPException(status_code=403, detail="Forbidden")

    return {
        "id": str(payment.id),
        "reference_type": payment.reference_type,
        "reference_id": str(payment.reference_id),
        "amount": payment.amount,
        "platform_fee": payment.platform_fee,
        "driver_share": payment.driver_share,
        "payment_method": payment.payment_method.value,
        "status": payment.status.value,
        "is_escrow": payment.is_escrow,
        "escrow_released_at": payment.escrow_released_at.isoformat() if payment.escrow_released_at else None,
        "created_at": payment.created_at.isoformat(),
    }


# ============================================================
# HELPERS
# ============================================================

async def _get_reference_amount(ref_type: str, ref_id: UUID, db: AsyncSession) -> int:
    if ref_type == "ride":
        from app.models.ride import Ride
        result = await db.execute(select(Ride.base_price).where(Ride.id == ref_id))
        price = result.scalar_one_or_none()
        return price or 0
    elif ref_type == "delivery":
        from app.models.delivery import Delivery
        result = await db.execute(select(Delivery.base_price).where(Delivery.id == ref_id))
        price = result.scalar_one_or_none()
        return price or 0
    elif ref_type == "carpool":
        from app.models.carpool import CarpoolBooking
        result = await db.execute(
            select(CarpoolBooking.total_amount).where(CarpoolBooking.id == ref_id)
        )
        price = result.scalar_one_or_none()
        return price or 0
    return 0


async def _process_wallet_payment(
    user, reference_type: str, reference_id: UUID,
    amount: int, idem_key: str, db: AsyncSession,
) -> dict:
    from app.models.driver import DriverProfile
    from app.models.user import UserRole

    if user.role == UserRole.driver:
        result = await db.execute(
            select(DriverProfile).where(DriverProfile.user_id == user.id)
        )
        driver = result.scalar_one_or_none()
        if not driver or driver.wallet_balance < amount:
            raise HTTPException(
                status_code=400,
                detail={"error_code": "INSUFFICIENT_BALANCE", "message": "Solde wallet insuffisant"},
            )
        driver.wallet_balance -= amount
        balance_after = driver.wallet_balance
    else:
        raise HTTPException(status_code=400, detail="Wallet payment not supported for clients yet")

    payment = Payment(
        idempotency_key=idem_key,
        reference_type=reference_type,
        reference_id=reference_id,
        payer_id=user.id,
        amount=amount,
        currency="XOF",
        payment_method=PaymentMethod.wallet,
        status=PaymentStatus.captured,
    )
    db.add(payment)
    await db.flush()

    ledger = WalletLedger(
        user_id=user.id,
        payment_id=payment.id,
        entry_type=LedgerEntryType.ride_payment,
        amount=-amount,
        balance_before=balance_after + amount,
        balance_after=balance_after,
        description=f"Paiement {reference_type} via wallet",
    )
    db.add(ledger)
    await db.commit()

    return _payment_to_session(payment)


def _payment_to_session(payment: Payment, redirect_url: str | None = None) -> dict:
    return {
        "payment_id": str(payment.id),
        "status": payment.status.value,
        "redirect_url": redirect_url,
        "provider_reference": payment.provider_reference,
        "amount": payment.amount,
        "currency": payment.currency,
    }
