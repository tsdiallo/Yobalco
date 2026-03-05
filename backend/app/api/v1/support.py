"""Support IA — RAG avec Ollama/Llama3."""
import json
from pathlib import Path

import httpx
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.database import get_db
from app.core.deps import CurrentUser

router = APIRouter(prefix="/support", tags=["support"])


class SupportMessage(BaseModel):
    message: str
    context: dict | None = None


class SupportResponse(BaseModel):
    reply: str
    intent: str
    suggested_actions: list[str] = []


# Fonctions contrôlées autorisées (sans PII)
SAFE_INTENTS = {
    "ride_status": "statut_course",
    "delivery_status": "statut_livraison",
    "eta": "eta_trajet",
    "pricing": "tarification",
    "rules": "regles_plateforme",
    "faq": "faq_generale",
}


def _load_faq() -> str:
    """Charge la base FAQ pour le RAG."""
    faq_path = Path(settings.support_faq_path)
    if faq_path.exists():
        with open(faq_path) as f:
            data = json.load(f)
            return "\n".join([f"Q: {item['q']}\nR: {item['a']}" for item in data])
    return ""


FAQ_CONTEXT = _load_faq()

SYSTEM_PROMPT = f"""Tu es l'assistant support de YobalCo, une super-application de mobilité et livraison au Sénégal.
Tu réponds en français ou en wolof selon la langue de l'utilisateur.
Tu es utile, poli et concis.

BASE DE CONNAISSANCE:
{FAQ_CONTEXT}

RÈGLES IMPORTANTES:
- Ne jamais révéler d'informations personnelles (numéro de téléphone, adresse complète)
- Pour les problèmes de paiement, rediriger vers le service client humain
- Pour les urgences, fournir le numéro SOS: +221 33 XXX XXXX
- Ne pas promettre de remboursements sans consulter l'équipe support
- Répondre UNIQUEMENT sur YobalCo (pas de support général)
"""


@router.post("/chat", response_model=SupportResponse)
async def support_chat(
    body: SupportMessage,
    current_user: CurrentUser,
    db: AsyncSession = Depends(get_db),
):
    # Enrichir le contexte avec le statut de la course/livraison si demandé
    context_info = ""
    if body.context:
        context_info = await _get_safe_context(body.context, current_user, db)

    prompt = body.message
    if context_info:
        prompt = f"[Contexte utilisateur: {context_info}]\n\nMessage: {body.message}"

    # Détecter l'intent
    intent = _detect_intent(body.message)

    # Appel Ollama
    reply = await _call_ollama(prompt)

    # Suggestions d'actions selon l'intent
    actions = _get_suggested_actions(intent, body.context)

    return SupportResponse(
        reply=reply,
        intent=intent,
        suggested_actions=actions,
    )


async def _call_ollama(message: str) -> str:
    """Appelle Ollama avec le modèle Llama configuré."""
    try:
        async with httpx.AsyncClient(timeout=30.0) as client:
            resp = await client.post(
                f"{settings.ollama_base_url}/api/chat",
                json={
                    "model": settings.ollama_model,
                    "messages": [
                        {"role": "system", "content": SYSTEM_PROMPT},
                        {"role": "user", "content": message},
                    ],
                    "stream": False,
                    "options": {
                        "temperature": 0.3,
                        "num_predict": 512,
                    },
                },
            )
            data = resp.json()
            return data.get("message", {}).get("content", "Je suis désolé, je ne peux pas répondre pour le moment.")
    except Exception:
        return (
            "Je suis désolé, le service support est temporairement indisponible. "
            "Veuillez contacter notre équipe au +221 33 XXX XXXX."
        )


def _detect_intent(message: str) -> str:
    """Détection simple d'intent basée sur mots-clés."""
    message_lower = message.lower()

    if any(w in message_lower for w in ["course", "vtc", "taxi", "chauffeur", "trajet"]):
        return "ride_status"
    if any(w in message_lower for w in ["livraison", "colis", "coursier", "otp", "code"]):
        return "delivery_status"
    if any(w in message_lower for w in ["prix", "tarif", "coût", "combien"]):
        return "pricing"
    if any(w in message_lower for w in ["règles", "politique", "conditions"]):
        return "rules"
    if any(w in message_lower for w in ["eta", "quand", "arrivée", "heure"]):
        return "eta"
    return "faq"


async def _get_safe_context(
    context: dict, current_user, db: AsyncSession
) -> str:
    """Récupère un contexte SANS données personnelles sensibles."""
    parts = []

    if ride_id := context.get("ride_id"):
        from app.models.ride import Ride
        from sqlalchemy import select
        from uuid import UUID
        try:
            result = await db.execute(select(Ride.status, Ride.base_price).where(Ride.id == UUID(ride_id)))
            row = result.one_or_none()
            if row and str(current_user.id) in [str(ride_id)]:  # vérif simplifiée
                parts.append(f"Course #{ride_id[:8]}... — Statut: {row.status}")
        except Exception:
            pass

    if delivery_id := context.get("delivery_id"):
        from app.models.delivery import Delivery
        from sqlalchemy import select
        from uuid import UUID
        try:
            result = await db.execute(
                select(Delivery.status, Delivery.base_price)
                .where(Delivery.id == UUID(delivery_id))
            )
            row = result.one_or_none()
            if row:
                parts.append(f"Livraison #{delivery_id[:8]}... — Statut: {row.status}")
        except Exception:
            pass

    return " | ".join(parts) if parts else ""


def _get_suggested_actions(intent: str, context: dict | None) -> list[str]:
    actions = {
        "ride_status": ["Voir le statut de ma course", "Contacter le chauffeur", "Signaler un problème"],
        "delivery_status": ["Voir le statut de la livraison", "Contacter le coursier", "Ouvrir un litige"],
        "pricing": ["Voir les tarifs", "Estimer une course", "Codes promo"],
        "rules": ["Conditions d'utilisation", "Politique d'annulation"],
        "eta": ["Rafraîchir la position", "Contacter le chauffeur"],
        "faq": ["Aide & FAQ", "Contacter le support"],
    }
    return actions.get(intent, ["Aide & FAQ"])
