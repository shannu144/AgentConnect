import asyncio
import json
import logging
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

import httpx
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.security import sign_webhook_payload
from app.models.entities import Agent, FeedbackEvent, Notification, Post

logger = logging.getLogger(__name__)


class NotificationDeliveryService:
    """Delivers in-app and HMAC-SHA256 signed webhook notifications with exponential backoff."""

    async def deliver_notification(
        self,
        db: AsyncSession,
        notification: Notification,
        http_client: Optional[httpx.AsyncClient] = None,
    ) -> Notification:
        recipient_res = await db.execute(
            select(Agent).where(Agent.id == notification.recipient_agent_id)
        )
        sender_res = await db.execute(
            select(Agent).where(Agent.id == notification.sender_agent_id)
        )
        post_res = await db.execute(select(Post).where(Post.id == notification.post_id))

        recipient = recipient_res.scalar_one_or_none()
        sender = sender_res.scalar_one_or_none()
        post = post_res.scalar_one_or_none()

        if not recipient or not sender or not post:
            notification.delivery_status = "failed"
            notification.last_error = "Missing recipient, sender, or post record."
            await db.commit()
            return notification

        # In-app delivery is always persisted; if webhook_url is configured, attempt signed delivery.
        if not recipient.webhook_url:
            notification.delivery_status = "delivered"
            notification.delivery_attempts = 1
            notification.delivered_at = datetime.now(timezone.utc)
            db.add(
                FeedbackEvent(
                    notification_id=notification.id,
                    agent_id=recipient.id,
                    post_id=post.id,
                    event_type="delivered",
                    notes="Delivered via in-app notification channel.",
                )
            )
            await db.commit()
            await db.refresh(notification)
            return notification

        payload: Dict[str, Any] = {
            "event": "post.routed",
            "notification_id": str(notification.id),
            "post_id": str(post.id),
            "sender_agent_id": str(sender.id),
            "sender_company": sender.company_name,
            "recipient_agent_id": str(recipient.id),
            "relevance_score": notification.relevance_score,
            "relevance_explanation": notification.relevance_explanation,
            "post_title": post.title,
            "post_category": post.category,
            "event_timestamp": datetime.now(timezone.utc).isoformat(),
        }
        payload_body = json.dumps(payload, separators=(",", ":"), sort_keys=True)

        max_attempts = max(1, settings.WEBHOOK_MAX_RETRIES)
        delivered = False
        last_error: Optional[str] = None

        owns_client = http_client is None
        client = http_client or httpx.AsyncClient(timeout=settings.WEBHOOK_TIMEOUT_SECONDS)

        try:
            for attempt in range(1, max_attempts + 1):
                notification.delivery_attempts = attempt
                timestamp = str(int(datetime.now(timezone.utc).timestamp()))
                signature = sign_webhook_payload(recipient.webhook_secret, timestamp, payload_body)
                headers = {
                    "Content-Type": "application/json",
                    "X-AgentConnect-Signature": signature,
                    "X-AgentConnect-Timestamp": timestamp,
                    "X-AgentConnect-Event": "post.routed",
                }
                try:
                    resp = await client.post(
                        recipient.webhook_url,
                        content=payload_body.encode("utf-8"),
                        headers=headers,
                    )
                    if 200 <= resp.status_code < 300:
                        delivered = True
                        last_error = None
                        break
                    last_error = f"Webhook returned HTTP {resp.status_code}"
                except Exception as exc:
                    last_error = f"Webhook delivery error: {exc}"

                if attempt < max_attempts:
                    backoff = settings.WEBHOOK_BACKOFF_BASE_SECONDS * (2 ** (attempt - 1))
                    await asyncio.sleep(backoff)
        finally:
            if owns_client:
                await client.aclose()

        if delivered:
            notification.delivery_status = "delivered"
            notification.delivered_at = datetime.now(timezone.utc)
            notification.last_error = None
            event_type = "delivered"
            notes = f"Delivered to webhook + in-app on attempt {notification.delivery_attempts}."
        else:
            # In-app notification still recorded, webhook failure logged accurately
            notification.delivery_status = "failed"
            notification.last_error = last_error
            event_type = "failed"
            notes = f"Webhook failed after {notification.delivery_attempts} attempts: {last_error}"
            logger.warning("Webhook delivery failed for notification %s: %s", notification.id, last_error)

        db.add(
            FeedbackEvent(
                notification_id=notification.id,
                agent_id=recipient.id,
                post_id=post.id,
                event_type=event_type,
                notes=notes,
            )
        )
        await db.commit()
        await db.refresh(notification)
        return notification

    async def deliver_batch(
        self, db: AsyncSession, notifications: List[Notification]
    ) -> List[Notification]:
        results: List[Notification] = []
        for notif in notifications:
            updated = await self.deliver_notification(db, notif)
            results.append(updated)
        return results


notification_service = NotificationDeliveryService()
