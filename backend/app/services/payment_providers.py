"""
Intégration providers de paiement :
- Wave Money Sénégal
- Orange Money Sénégal
- PayDunya
- Visa (via PayDunya gateway)

Toutes les clés et appels sont côté backend uniquement.
"""
import hashlib
import hmac
import uuid
from abc import ABC, abstractmethod
from dataclasses import dataclass

import httpx

from app.core.config import settings


@dataclass
class PaymentInitResult:
    success: bool
    provider_tx_id: str | None
    redirect_url: str | None
    provider_reference: str | None
    raw_response: dict
    error_message: str | None = None


@dataclass
class PaymentStatusResult:
    success: bool
    status: str   # 'pending', 'completed', 'failed'
    amount: int   # centimes XOF
    provider_reference: str | None
    raw_response: dict


class PaymentProvider(ABC):
    @abstractmethod
    async def initiate_payment(
        self,
        amount_xof: int,
        phone: str,
        reference: str,
        description: str,
        return_url: str,
    ) -> PaymentInitResult: ...

    @abstractmethod
    async def check_status(self, provider_tx_id: str) -> PaymentStatusResult: ...

    @abstractmethod
    def verify_webhook(self, payload: bytes, signature: str) -> bool: ...

    @abstractmethod
    def parse_webhook(self, payload: dict) -> dict: ...


class WaveProvider(PaymentProvider):
    """Wave Money Sénégal API."""

    BASE_URL = settings.wave_base_url

    async def initiate_payment(
        self,
        amount_xof: int,
        phone: str,
        reference: str,
        description: str,
        return_url: str,
    ) -> PaymentInitResult:
        payload = {
            "currency": "XOF",
            "amount": str(amount_xof / 100),  # Wave attend FCFA entiers
            "error_url": return_url + "?status=error",
            "success_url": return_url + "?status=success",
            "payment_reason": description,
            "client_reference": reference,
            "restrict_mobile": phone,
        }

        try:
            async with httpx.AsyncClient(timeout=30.0) as client:
                resp = await client.post(
                    f"{self.BASE_URL}/checkout/sessions",
                    json=payload,
                    headers={
                        "Authorization": f"Bearer {settings.wave_api_key}",
                        "Content-Type": "application/json",
                    },
                )
                data = resp.json()

                if resp.status_code == 200 and data.get("id"):
                    return PaymentInitResult(
                        success=True,
                        provider_tx_id=data["id"],
                        redirect_url=data.get("wave_launch_url"),
                        provider_reference=data.get("client_reference"),
                        raw_response=data,
                    )
                return PaymentInitResult(
                    success=False,
                    provider_tx_id=None,
                    redirect_url=None,
                    provider_reference=None,
                    raw_response=data,
                    error_message=data.get("message", "Wave payment failed"),
                )
        except Exception as e:
            return PaymentInitResult(
                success=False, provider_tx_id=None, redirect_url=None,
                provider_reference=None, raw_response={}, error_message=str(e),
            )

    async def check_status(self, provider_tx_id: str) -> PaymentStatusResult:
        try:
            async with httpx.AsyncClient(timeout=15.0) as client:
                resp = await client.get(
                    f"{self.BASE_URL}/checkout/sessions/{provider_tx_id}",
                    headers={"Authorization": f"Bearer {settings.wave_api_key}"},
                )
                data = resp.json()
                wave_status = data.get("payment_status", "pending")
                status_map = {
                    "succeeded": "completed",
                    "failed": "failed",
                    "pending": "pending",
                }
                return PaymentStatusResult(
                    success=True,
                    status=status_map.get(wave_status, "pending"),
                    amount=int(float(data.get("amount", 0)) * 100),
                    provider_reference=data.get("client_reference"),
                    raw_response=data,
                )
        except Exception as e:
            return PaymentStatusResult(
                success=False, status="failed", amount=0,
                provider_reference=None, raw_response={"error": str(e)},
            )

    def verify_webhook(self, payload: bytes, signature: str) -> bool:
        expected = hmac.new(
            settings.wave_webhook_secret.encode(),
            payload,
            hashlib.sha256,
        ).hexdigest()
        return hmac.compare_digest(f"sha256={expected}", signature)

    def parse_webhook(self, payload: dict) -> dict:
        return {
            "provider_tx_id": payload.get("id"),
            "status": "completed" if payload.get("payment_status") == "succeeded" else "failed",
            "amount": int(float(payload.get("amount", 0)) * 100),
            "client_reference": payload.get("client_reference"),
        }


class OrangeMoneyProvider(PaymentProvider):
    """Orange Money Sénégal API."""

    async def _get_access_token(self) -> str:
        import base64
        credentials = base64.b64encode(
            f"{settings.orange_money_client_id}:{settings.orange_money_client_secret}".encode()
        ).decode()

        async with httpx.AsyncClient(timeout=15.0) as client:
            resp = await client.post(
                "https://api.orange.com/oauth/v3/token",
                headers={
                    "Authorization": f"Basic {credentials}",
                    "Content-Type": "application/x-www-form-urlencoded",
                },
                data={"grant_type": "client_credentials"},
            )
            return resp.json().get("access_token", "")

    async def initiate_payment(
        self,
        amount_xof: int,
        phone: str,
        reference: str,
        description: str,
        return_url: str,
    ) -> PaymentInitResult:
        try:
            token = await self._get_access_token()
            payload = {
                "merchant_key": settings.orange_money_merchant_key,
                "currency": "OUV",
                "order_id": reference,
                "amount": amount_xof // 100,
                "return_url": return_url,
                "cancel_url": return_url + "?status=cancelled",
                "notif_url": f"https://api.yobalco.sn/v1/payments/webhooks/orange-money",
                "lang": "fr",
                "reference": description,
            }

            async with httpx.AsyncClient(timeout=30.0) as client:
                resp = await client.post(
                    f"{settings.orange_money_base_url}/webpayment",
                    json=payload,
                    headers={"Authorization": f"Bearer {token}"},
                )
                data = resp.json()

                if data.get("status") == "200":
                    return PaymentInitResult(
                        success=True,
                        provider_tx_id=data.get("pay_token"),
                        redirect_url=data.get("payment_url"),
                        provider_reference=reference,
                        raw_response=data,
                    )
                return PaymentInitResult(
                    success=False,
                    provider_tx_id=None, redirect_url=None, provider_reference=None,
                    raw_response=data, error_message=data.get("message"),
                )
        except Exception as e:
            return PaymentInitResult(
                success=False, provider_tx_id=None, redirect_url=None,
                provider_reference=None, raw_response={}, error_message=str(e),
            )

    async def check_status(self, provider_tx_id: str) -> PaymentStatusResult:
        # Orange Money status check
        return PaymentStatusResult(
            success=True, status="pending", amount=0,
            provider_reference=provider_tx_id, raw_response={},
        )

    def verify_webhook(self, payload: bytes, signature: str) -> bool:
        # Orange Money utilise une vérification différente
        return True  # À implémenter selon docs Orange

    def parse_webhook(self, payload: dict) -> dict:
        status_map = {"SUCCESS": "completed", "FAILED": "failed", "PENDING": "pending"}
        return {
            "provider_tx_id": payload.get("payToken"),
            "status": status_map.get(payload.get("status", ""), "pending"),
            "amount": int(payload.get("amount", 0)) * 100,
            "client_reference": payload.get("orderId"),
        }


class PayDunyaProvider(PaymentProvider):
    """PayDunya — Gateway multi-méthodes (Visa + mobile money)."""

    async def initiate_payment(
        self,
        amount_xof: int,
        phone: str,
        reference: str,
        description: str,
        return_url: str,
    ) -> PaymentInitResult:
        payload = {
            "invoice": {
                "total_amount": amount_xof // 100,
                "description": description,
            },
            "store": {
                "name": settings.paydunya_store_name,
            },
            "actions": {
                "cancel_url": return_url + "?status=cancelled",
                "return_url": return_url,
                "callback_url": f"https://api.yobalco.sn/v1/payments/webhooks/paydunya",
            },
            "custom_data": {"reference": reference},
        }

        try:
            async with httpx.AsyncClient(timeout=30.0) as client:
                resp = await client.post(
                    f"{settings.paydunya_base_url}/checkout-invoice/create",
                    json=payload,
                    headers={
                        "PAYDUNYA-MASTER-KEY": settings.paydunya_master_key,
                        "PAYDUNYA-PRIVATE-KEY": settings.paydunya_private_key,
                        "PAYDUNYA-TOKEN": settings.paydunya_token,
                        "Content-Type": "application/json",
                    },
                )
                data = resp.json()

                if data.get("response_code") == "00":
                    return PaymentInitResult(
                        success=True,
                        provider_tx_id=data.get("token"),
                        redirect_url=data.get("invoice_url"),
                        provider_reference=reference,
                        raw_response=data,
                    )
                return PaymentInitResult(
                    success=False,
                    provider_tx_id=None, redirect_url=None, provider_reference=None,
                    raw_response=data, error_message=data.get("response_text"),
                )
        except Exception as e:
            return PaymentInitResult(
                success=False, provider_tx_id=None, redirect_url=None,
                provider_reference=None, raw_response={}, error_message=str(e),
            )

    async def check_status(self, provider_tx_id: str) -> PaymentStatusResult:
        try:
            async with httpx.AsyncClient(timeout=15.0) as client:
                resp = await client.get(
                    f"{settings.paydunya_base_url}/checkout-invoice/confirm/{provider_tx_id}",
                    headers={
                        "PAYDUNYA-MASTER-KEY": settings.paydunya_master_key,
                        "PAYDUNYA-PRIVATE-KEY": settings.paydunya_private_key,
                        "PAYDUNYA-TOKEN": settings.paydunya_token,
                    },
                )
                data = resp.json()
                status_map = {"completed": "completed", "pending": "pending", "cancelled": "failed"}
                return PaymentStatusResult(
                    success=True,
                    status=status_map.get(data.get("status", "pending"), "pending"),
                    amount=int(data.get("invoice", {}).get("total_amount", 0)) * 100,
                    provider_reference=provider_tx_id,
                    raw_response=data,
                )
        except Exception as e:
            return PaymentStatusResult(
                success=False, status="failed", amount=0,
                provider_reference=None, raw_response={"error": str(e)},
            )

    def verify_webhook(self, payload: bytes, signature: str) -> bool:
        # PayDunya utilise un hash MD5 du master key
        expected = hashlib.md5(settings.paydunya_master_key.encode()).hexdigest()
        return signature == expected

    def parse_webhook(self, payload: dict) -> dict:
        return {
            "provider_tx_id": payload.get("data", {}).get("bill", {}).get("hash"),
            "status": "completed" if payload.get("data", {}).get("bill", {}).get("status") == "completed" else "failed",
            "amount": int(payload.get("data", {}).get("bill", {}).get("total_amount", 0)) * 100,
            "client_reference": payload.get("custom_data", {}).get("reference"),
        }


def get_payment_provider(method: str) -> PaymentProvider:
    """Factory pour obtenir le bon provider selon la méthode."""
    providers = {
        "wave": WaveProvider,
        "orange_money": OrangeMoneyProvider,
        "paydunya": PayDunyaProvider,
        "visa": PayDunyaProvider,  # Visa via PayDunya gateway
    }
    provider_cls = providers.get(method)
    if not provider_cls:
        raise ValueError(f"Unknown payment method: {method}")
    return provider_cls()
