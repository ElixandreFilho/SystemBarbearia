import json
import logging
from datetime import UTC, datetime
from typing import Any

import httpx

from app.config import get_settings
from app.db import session_factory
from app.models import Notification, NotificationStatus

logger = logging.getLogger(__name__)


async def deliver_email(
    recipient: str,
    event: str,
    subject: str,
    html: str,
    metadata: dict[str, Any] | None = None,
) -> None:
    """Envia e registra um e-mail fora da transação de negócio.

    Use com BackgroundTasks e só depois do commit: um provedor lento não pode segurar
    a trava da agenda, e o cliente não pode ser avisado de algo que não foi salvo.
    """
    settings = get_settings()
    notification = Notification(
        recipient=recipient,
        event=event,
        channel="email",
        status=NotificationStatus.SKIPPED,
        payload_json=json.dumps({"subject": subject, **(metadata or {})}, ensure_ascii=False, default=str),
    )
    if settings.resend_api_key:
        try:
            async with httpx.AsyncClient(timeout=10) as client:
                response = await client.post(
                    "https://api.resend.com/emails",
                    headers={"Authorization": f"Bearer {settings.resend_api_key}"},
                    json={"from": settings.resend_from_email, "to": [recipient], "subject": subject, "html": html},
                )
                response.raise_for_status()
                result = response.json()
            notification.status = NotificationStatus.SENT
            notification.provider_message_id = result.get("id")
            notification.sent_at = datetime.now(UTC)
        except (httpx.HTTPError, ValueError) as exc:
            notification.status = NotificationStatus.FAILED
            notification.error_message = str(exc)[:1000]
    try:
        async with session_factory() as db:
            db.add(notification)
            await db.commit()
    except Exception:
        logger.exception("não foi possível registrar a notificação %s", event)
