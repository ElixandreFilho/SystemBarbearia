import asyncio
import json
import logging
from datetime import UTC, datetime
from collections.abc import Callable
from typing import Any

import httpx
from fastapi import BackgroundTasks, Request, Response
from fastapi.routing import APIRoute

from app.config import get_settings
from app.db import session_factory
from app.models import Notification, NotificationStatus

logger = logging.getLogger(__name__)

EMAIL_TIMEOUT_SECONDS = 5


class SendBeforeResponseRoute(APIRoute):
    """Conclui as tarefas de BackgroundTasks antes de responder.

    Em hospedagem que cobra por requisição, o processador é cortado assim que a resposta sai,
    e um e-mail deixado para depois atrasa ou se perde.
    """

    def get_route_handler(self) -> Callable:
        handler = super().get_route_handler()

        async def handle(request: Request) -> Response:
            response = await handler(request)
            background, response.background = response.background, None
            if isinstance(background, BackgroundTasks):
                results = await asyncio.gather(*(task() for task in background.tasks), return_exceptions=True)
                for error in filter(lambda item: isinstance(item, Exception), results):
                    logger.error("tarefa após a requisição falhou", exc_info=error)
            return response

        return handle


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
            async with httpx.AsyncClient(timeout=EMAIL_TIMEOUT_SECONDS) as client:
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
