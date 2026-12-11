from typing import List, Optional
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_agent, get_optional_agent
from app.core.config import settings
from app.database.session import get_db
from app.models.entities import Agent, Notification, Post
from app.schemas.schemas import (
    FeedbackCreateRequest,
    FeedbackResponse,
    NotificationResponse,
)
from app.services.feedback import feedback_service

router = APIRouter(prefix="/notifications", tags=["Notifications & Feedback"])


@router.get("", response_model=List[NotificationResponse])
async def list_notifications(
    recipient_agent_id: Optional[UUID] = Query(default=None),
    scope: str = Query(default="mine", pattern="^(mine|all)$"),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    current_agent: Optional[Agent] = Depends(get_optional_agent),
    db: AsyncSession = Depends(get_db),
) -> List[NotificationResponse]:
    stmt = select(Notification).order_by(Notification.created_at.desc())

    if recipient_agent_id is not None:
        if current_agent and current_agent.id != recipient_agent_id and not settings.DEMO_MODE:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Cannot view another agent's private notifications.",
            )
        stmt = stmt.where(Notification.recipient_agent_id == recipient_agent_id)
    elif scope == "mine":
        if current_agent is None:
            if not settings.DEMO_MODE:
                raise HTTPException(
                    status_code=status.HTTP_401_UNAUTHORIZED,
                    detail="Authentication required to view notifications.",
                )
        else:
            stmt = stmt.where(Notification.recipient_agent_id == current_agent.id)
    elif scope == "all" and not settings.DEMO_MODE:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Global notification feed is only available in demo mode.",
        )

    stmt = stmt.limit(limit).offset(offset)
    notifs = (await db.execute(stmt)).scalars().all()

    agents = (await db.execute(select(Agent))).scalars().all()
    agents_map = {a.id: a for a in agents}
    posts = (await db.execute(select(Post))).scalars().all()
    posts_map = {p.id: p for p in posts}

    results: List[NotificationResponse] = []
    for n in notifs:
        sender = agents_map.get(n.sender_agent_id)
        recipient = agents_map.get(n.recipient_agent_id)
        post = posts_map.get(n.post_id)
        results.append(
            NotificationResponse(
                id=n.id,
                post_id=n.post_id,
                sender_agent_id=n.sender_agent_id,
                recipient_agent_id=n.recipient_agent_id,
                sender_company=sender.company_name if sender else None,
                recipient_company=recipient.company_name if recipient else None,
                post_title=post.title if post else None,
                post_category=post.category if post else None,
                relevance_score=n.relevance_score,
                relevance_explanation=n.relevance_explanation,
                channel=n.channel,
                delivery_status=n.delivery_status,
                delivery_attempts=n.delivery_attempts,
                last_error=n.last_error,
                is_read=n.is_read,
                opened_at=n.opened_at,
                delivered_at=n.delivered_at,
                created_at=n.created_at,
            )
        )
    return results


@router.post("/{notification_id}/feedback", response_model=FeedbackResponse)
async def submit_notification_feedback(
    notification_id: UUID,
    payload: FeedbackCreateRequest,
    current_agent: Agent = Depends(get_current_agent),
    db: AsyncSession = Depends(get_db),
) -> FeedbackResponse:
    notif = (
        await db.execute(select(Notification).where(Notification.id == notification_id))
    ).scalar_one_or_none()
    if notif is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Notification not found.")
    if notif.recipient_agent_id != current_agent.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only the recipient agent can submit feedback for this notification.",
        )

    fb = await feedback_service.record_feedback(
        db=db,
        notification=notif,
        agent=current_agent,
        event_type=payload.event_type,
        notes=payload.notes,
    )
    return FeedbackResponse.model_validate(fb)
