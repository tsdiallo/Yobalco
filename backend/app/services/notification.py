"""Service de notifications push (FCM) + in-app."""
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from app.models.notification import Notification


class NotificationService:
    def __init__(self, db: AsyncSession):
        self.db = db

    async def send_push(
        self,
        user_id: UUID,
        title: str,
        body: str,
        data: dict | None = None,
    ) -> None:
        """Envoie une notification push via FCM et la stocke en DB."""
        notif = Notification(
            user_id=user_id,
            title=title,
            body=body,
            data=data or {},
            channel="push",
        )
        self.db.add(notif)

        # FCM async (best-effort)
        try:
            await self._send_fcm(user_id, title, body, data or {})
            notif.sent_at = __import__("datetime").datetime.now(
                __import__("datetime").UTC
            )
        except Exception:
            pass

        await self.db.flush()

    async def _send_fcm(
        self, user_id: UUID, title: str, body: str, data: dict
    ) -> None:
        """Envoie via Firebase Admin SDK (simplifié)."""
        from app.core.config import settings
        if not settings.firebase_project_id:
            return

        import httpx
        # En production, utiliser firebase-admin SDK avec service account
        # Ici on montre le call HTTP direct pour illustration
        pass
