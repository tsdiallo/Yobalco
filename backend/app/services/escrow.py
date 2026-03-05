"""
Service Escrow — Paiement sécurisé livraisons P2P.
Flux : lock à la création → release à la livraison confirmée (OTP dropoff OK).
Remboursement automatique si annulation.
"""
from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.delivery import Delivery, DeliveryStatus
from app.models.driver import DriverProfile
from app.models.payment import LedgerEntryType, Payment, PaymentStatus, WalletLedger
from app.services.notification import NotificationService


class EscrowError(Exception):
    pass


class EscrowService:
    def __init__(self, db: AsyncSession):
        self.db = db
        self.notifications = NotificationService(db)

    async def lock_payment(self, payment_id: UUID) -> Payment:
        """Marque le paiement comme 'en escrow' après capture réussie du provider."""
        result = await self.db.execute(
            select(Payment).where(Payment.id == payment_id)
        )
        payment = result.scalar_one_or_none()
        if not payment:
            raise EscrowError(f"Payment {payment_id} not found")

        if payment.status != PaymentStatus.captured:
            raise EscrowError(f"Payment {payment_id} not captured (status={payment.status})")

        payment.is_escrow = True
        await self.db.flush()

        # Ledger entry
        await self._add_ledger_entry(
            user_id=payment.payer_id,
            payment_id=payment.id,
            entry_type=LedgerEntryType.escrow_lock,
            amount=-payment.amount,
            description=f"Paiement bloqué en escrow pour livraison {payment.reference_id}",
        )
        return payment

    async def release_escrow(
        self,
        delivery_id: UUID,
        released_by: UUID | None = None,
    ) -> Payment:
        """
        Libère l'escrow vers le coursier après confirmation de livraison.
        Déclenché automatiquement après vérification OTP dropoff.
        """
        # Récupérer la livraison
        result = await self.db.execute(
            select(Delivery).where(Delivery.id == delivery_id)
        )
        delivery = result.scalar_one_or_none()
        if not delivery:
            raise EscrowError(f"Delivery {delivery_id} not found")

        if delivery.status != DeliveryStatus.delivered:
            raise EscrowError(
                f"Cannot release escrow: delivery not delivered (status={delivery.status})"
            )

        # Trouver le paiement en escrow
        result = await self.db.execute(
            select(Payment).where(
                Payment.reference_id == delivery_id,
                Payment.reference_type == "delivery",
                Payment.is_escrow.is_(True),
                Payment.escrow_released_at.is_(None),
                Payment.status == PaymentStatus.captured,
            )
        )
        payment = result.scalar_one_or_none()
        if not payment:
            raise EscrowError(f"No escrow payment found for delivery {delivery_id}")

        # Libérer l'escrow
        payment.escrow_released_at = datetime.now(UTC)
        payment.escrow_released_by = released_by

        # Créditer le coursier
        driver_result = await self.db.execute(
            select(DriverProfile).where(DriverProfile.id == delivery.courier_id)
        )
        driver = driver_result.scalar_one_or_none()

        if driver:
            balance_before = driver.wallet_balance
            driver.wallet_balance += payment.driver_share
            driver.total_earned += payment.driver_share

            # Ledger entrée coursier
            await self._add_ledger_entry(
                user_id=driver.user_id,
                payment_id=payment.id,
                entry_type=LedgerEntryType.escrow_release,
                amount=payment.driver_share,
                description=f"Paiement libéré pour livraison {delivery_id}",
                balance_before=balance_before,
                balance_after=driver.wallet_balance,
            )

            # Notification coursier
            await self.notifications.send_push(
                user_id=driver.user_id,
                title="Paiement reçu !",
                body=f"Votre paiement de {payment.driver_share // 100} FCFA a été crédité.",
                data={"type": "escrow_released", "delivery_id": str(delivery_id)},
            )

        # Ledger entrée expéditeur (confirmation)
        await self._add_ledger_entry(
            user_id=payment.payer_id,
            payment_id=payment.id,
            entry_type=LedgerEntryType.escrow_release,
            amount=0,  # déjà déduit au lock
            description=f"Livraison {delivery_id} confirmée, paiement libéré",
        )

        await self.db.flush()
        return payment

    async def refund_escrow(
        self,
        delivery_id: UUID,
        reason: str = "cancellation",
        refund_pct: float = 1.0,
    ) -> Payment:
        """Rembourse l'escrow en cas d'annulation."""
        result = await self.db.execute(
            select(Payment).where(
                Payment.reference_id == delivery_id,
                Payment.reference_type == "delivery",
                Payment.is_escrow.is_(True),
                Payment.escrow_released_at.is_(None),
            )
        )
        payment = result.scalar_one_or_none()
        if not payment:
            raise EscrowError(f"No escrow payment to refund for delivery {delivery_id}")

        refund_amount = int(payment.amount * refund_pct)
        payment.status = PaymentStatus.refunded
        payment.refund_amount = refund_amount
        payment.refunded_at = datetime.now(UTC)
        payment.refund_reason = reason
        payment.escrow_released_at = datetime.now(UTC)

        # Ledger remboursement
        await self._add_ledger_entry(
            user_id=payment.payer_id,
            payment_id=payment.id,
            entry_type=LedgerEntryType.refund,
            amount=refund_amount,
            description=f"Remboursement livraison {delivery_id}: {reason}",
        )

        # Notification expéditeur
        await self.notifications.send_push(
            user_id=payment.payer_id,
            title="Remboursement effectué",
            body=f"Vous serez remboursé de {refund_amount // 100} FCFA.",
            data={"type": "refund", "delivery_id": str(delivery_id)},
        )

        await self.db.flush()
        return payment

    async def _add_ledger_entry(
        self,
        user_id: UUID,
        payment_id: UUID,
        entry_type: LedgerEntryType,
        amount: int,
        description: str,
        balance_before: int = 0,
        balance_after: int = 0,
    ) -> None:
        entry = WalletLedger(
            user_id=user_id,
            payment_id=payment_id,
            entry_type=entry_type,
            amount=amount,
            balance_before=balance_before,
            balance_after=balance_after,
            description=description,
        )
        self.db.add(entry)
