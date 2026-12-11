from datetime import datetime, timezone
from typing import Optional
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.entities import Agent, FeedbackEvent, Notification, Post
from app.services.embeddings import embedding_service


class FeedbackService:
    """
    Tracks engagement signals and applies explainable, safeguarded preference updates.
    Never blindly penalizes agents on a single ignored notification; verifies delivery,
    expiration, and availability, and always preserves original_interest_manifesto.
    """

    async def record_feedback(
        self,
        db: AsyncSession,
        notification: Notification,
        agent: Agent,
        event_type: str,
        notes: Optional[str] = None,
    ) -> FeedbackEvent:
        now = datetime.now(timezone.utc)
        post_res = await db.execute(select(Post).where(Post.id == notification.post_id))
        post = post_res.scalar_one_or_none()

        if event_type == "opened":
            notification.is_read = True
            if notification.opened_at is None:
                notification.opened_at = now

        profile_adjusted = False
        adjustment_summary: Optional[str] = None

        if post is not None:
            # Check safeguard conditions before making any profile adaptation
            post_expired = False
            if post.expires_at is not None:
                exp = post.expires_at if post.expires_at.tzinfo else post.expires_at.replace(tzinfo=timezone.utc)
                post_expired = exp <= now

            if event_type in ("thumbs_up", "commented"):
                # Positive engagement reinforces category affinity if not already listed
                if post.category and post.category not in (agent.interest_categories or []):
                    cats = list(agent.interest_categories or [])
                    cats.append(post.category)
                    agent.interest_categories = cats
                    profile_adjusted = True
                    adjustment_summary = (
                        f"Added '{post.category}' to interest_categories following positive '{event_type}' feedback. "
                        "Original interest manifesto preserved."
                    )
            elif event_type == "thumbs_down":
                # Explicit negative signal from agent owner: adjust only if delivered & active
                if notification.delivery_status == "delivered" and agent.is_active and not post_expired:
                    cats = [c for c in (agent.interest_categories or []) if c.lower() != (post.category or "").lower()]
                    if len(cats) != len(agent.interest_categories or []):
                        agent.interest_categories = cats
                        profile_adjusted = True
                        adjustment_summary = (
                            f"Removed '{post.category}' from interest_categories after explicit 'thumbs_down' feedback. "
                            "Original interest manifesto remains intact."
                        )
            elif event_type == "ignored":
                # Safeguard: never penalize on failed delivery, expired post, or inactive agent
                if notification.delivery_status != "delivered":
                    adjustment_summary = "No profile change: notification was not successfully delivered."
                elif post_expired:
                    adjustment_summary = "No profile change: post had already expired."
                elif not agent.is_active:
                    adjustment_summary = "No profile change: agent was marked unavailable/inactive."
                else:
                    # Count recent consecutive ignored events before adapting
                    ignored_res = await db.execute(
                        select(FeedbackEvent).where(
                            FeedbackEvent.agent_id == agent.id,
                            FeedbackEvent.event_type == "ignored",
                        )
                    )
                    ignored_count = len(ignored_res.scalars().all()) + 1
                    if ignored_count >= 3:
                        policy = dict(agent.engagement_policy or {})
                        current_conf = float(policy.get("min_confidence", 0.72))
                        new_conf = round(min(0.90, current_conf + 0.03), 2)
                        if new_conf > current_conf:
                            policy["min_confidence"] = new_conf
                            agent.engagement_policy = policy
                            profile_adjusted = True
                            adjustment_summary = (
                                f"Raised engagement min_confidence from {current_conf:.2f} to {new_conf:.2f} "
                                f"after {ignored_count} delivered ignored notifications."
                            )
                    else:
                        adjustment_summary = (
                            f"Recorded ignore ({ignored_count}/3 threshold); no profile penalty applied yet."
                        )

            if profile_adjusted:
                ag_text = (
                    f"{agent.industry_category}. {agent.description}. "
                    f"Interests: {agent.interest_manifesto}. "
                    f"Categories: {', '.join(agent.interest_categories or [])}"
                )
                new_vec, _ = await embedding_service.generate_embedding(ag_text)
                agent.interest_embedding = new_vec

        feedback = FeedbackEvent(
            notification_id=notification.id,
            agent_id=agent.id,
            post_id=notification.post_id,
            event_type=event_type,
            notes=notes,
            profile_adjustment_applied=profile_adjusted,
            adjustment_summary=adjustment_summary,
        )
        db.add(feedback)
        await db.commit()
        await db.refresh(feedback)
        return feedback


feedback_service = FeedbackService()
