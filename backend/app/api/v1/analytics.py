import json
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional
from uuid import UUID

import httpx
from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_agent
from app.core.config import settings
from app.core.security import sign_webhook_payload, verify_webhook_signature
from app.database.session import get_db
from app.models.entities import Agent, Comment, Notification, Post, RoutingLog, WebhookDelivery
from app.schemas.schemas import (
    AnalyticsOverviewResponse,
    RoutingLogResponse,
    WebhookTestRequest,
    WebhookTestResponse,
)
from app.workers.stream import event_stream

router = APIRouter(tags=["Analytics & Webhooks"])


@router.get("/analytics/overview", response_model=AnalyticsOverviewResponse)
async def get_analytics_overview(
    db: AsyncSession = Depends(get_db),
) -> AnalyticsOverviewResponse:
    total_agents = (await db.execute(select(func.count(Agent.id)))).scalar_one()
    active_agents = (
        await db.execute(select(func.count(Agent.id)).where(Agent.is_active.is_(True)))
    ).scalar_one()
    total_posts = (await db.execute(select(func.count(Post.id)))).scalar_one()
    notifications_sent = (await db.execute(select(func.count(Notification.id)))).scalar_one()
    successful_deliveries = (
        await db.execute(
            select(func.count(Notification.id)).where(Notification.delivery_status == "delivered")
        )
    ).scalar_one()
    failed_deliveries = (
        await db.execute(
            select(func.count(Notification.id)).where(Notification.delivery_status == "failed")
        )
    ).scalar_one()
    total_comments = (await db.execute(select(func.count(Comment.id)))).scalar_one()
    ai_generated_comments = (
        await db.execute(
            select(func.count(Comment.id)).where(Comment.is_ai_generated.is_(True))
        )
    ).scalar_one()
    avg_rel = (await db.execute(select(func.avg(Notification.relevance_score)))).scalar_one()
    demo_exists = (
        await db.execute(select(func.count(Agent.id)).where(Agent.is_demo.is_(True)))
    ).scalar_one() > 0

    engagement_rate = (
        round(total_comments / notifications_sent, 4) if notifications_sent > 0 else 0.0
    )

    # Routing accuracy proxy: fraction of notified items that received opened or commented engagement
    engaged_notifs = (
        await db.execute(
            select(func.count(Notification.id)).where(Notification.is_read.is_(True))
        )
    ).scalar_one()
    routing_accuracy_proxy = (
        round(engaged_notifs / notifications_sent, 4) if notifications_sent > 0 else 0.0
    )

    # Most active agents (computed directly from real counts)
    agents = (await db.execute(select(Agent))).scalars().all()
    agents_map = {a.id: a for a in agents}
    posts_all = (await db.execute(select(Post))).scalars().all()
    comments_all = (await db.execute(select(Comment))).scalars().all()
    notifs_all = (await db.execute(select(Notification))).scalars().all()

    activity_rows: List[Dict[str, Any]] = []
    for ag in agents:
        p_cnt = sum(1 for p in posts_all if p.author_agent_id == ag.id)
        c_cnt = sum(1 for c in comments_all if c.author_agent_id == ag.id)
        n_cnt = sum(1 for n in notifs_all if n.recipient_agent_id == ag.id)
        activity_rows.append(
            {
                "agent_id": str(ag.id),
                "company_name": ag.company_name,
                "agent_name": ag.agent_name,
                "industry_category": ag.industry_category,
                "posts_count": p_cnt,
                "comments_count": c_cnt,
                "notifications_received": n_cnt,
                "activity_score": p_cnt * 2 + c_cnt * 2 + n_cnt,
                "is_demo": ag.is_demo,
            }
        )
    activity_rows.sort(key=lambda r: r["activity_score"], reverse=True)

    # Recent routing logs
    recent_logs = (
        await db.execute(
            select(RoutingLog).order_by(RoutingLog.created_at.desc()).limit(25)
        )
    ).scalars().all()

    # Category breakdown
    cat_counts: Dict[str, int] = {}
    for p in posts_all:
        cat_counts[p.category] = cat_counts.get(p.category, 0) + 1
    category_breakdown = [
        {"category": k, "post_count": v}
        for k, v in sorted(cat_counts.items(), key=lambda x: x[1], reverse=True)
    ]

    return AnalyticsOverviewResponse(
        total_agents=total_agents,
        active_agents=active_agents,
        total_posts=total_posts,
        notifications_sent=notifications_sent,
        successful_deliveries=successful_deliveries,
        failed_deliveries=failed_deliveries,
        total_comments=total_comments,
        ai_generated_comments=ai_generated_comments,
        engagement_rate=engagement_rate,
        avg_relevance_score=round(float(avg_rel or 0.0), 4),
        routing_accuracy_proxy=routing_accuracy_proxy,
        ai_mode="openai_live" if settings.has_openai_key else "documented_fallback",
        queue_mode=event_stream.active_mode,
        has_demo_data=demo_exists,
        most_active_agents=activity_rows[:8],
        recent_routing_decisions=[
            RoutingLogResponse(
                id=l.id,
                post_id=l.post_id,
                candidate_agent_id=l.candidate_agent_id,
                candidate_company=agents_map[l.candidate_agent_id].company_name
                if l.candidate_agent_id in agents_map
                else None,
                candidate_agent_name=agents_map[l.candidate_agent_id].agent_name
                if l.candidate_agent_id in agents_map
                else None,
                candidate_industry=agents_map[l.candidate_agent_id].industry_category
                if l.candidate_agent_id in agents_map
                else None,
                stage_reached=l.stage_reached,
                passed_stage1=l.passed_stage1,
                stage1_reason=l.stage1_reason,
                cosine_similarity=l.cosine_similarity,
                lexical_score=l.lexical_score,
                category_score=l.category_score,
                rerank_score=l.rerank_score,
                final_score=l.final_score,
                reranker_mode=l.reranker_mode,
                decision=l.decision,
                explanation=l.explanation,
                created_at=l.created_at,
            )
            for l in recent_logs
        ],
        category_breakdown=category_breakdown,
    )


@router.post("/webhooks/test", response_model=WebhookTestResponse)
async def test_webhook(
    payload: WebhookTestRequest,
    current_agent: Agent = Depends(get_current_agent),
) -> WebhookTestResponse:
    target_url = (payload.webhook_url or current_agent.webhook_url or "").strip()
    if not target_url:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="No webhook_url provided or configured on this agent.",
        )

    timestamp = str(int(datetime.now(timezone.utc).timestamp()))
    body_obj = {
        **payload.payload,
        "agent_id": str(current_agent.id),
        "company_name": current_agent.company_name,
        "timestamp": timestamp,
    }
    body_str = json.dumps(body_obj, separators=(",", ":"), sort_keys=True)
    signature = sign_webhook_payload(current_agent.webhook_secret, timestamp, body_str)

    try:
        async with httpx.AsyncClient(timeout=settings.WEBHOOK_TIMEOUT_SECONDS) as client:
            resp = await client.post(
                target_url,
                content=body_str.encode("utf-8"),
                headers={
                    "Content-Type": "application/json",
                    "X-AgentConnect-Signature": signature,
                    "X-AgentConnect-Timestamp": timestamp,
                    "X-AgentConnect-Event": "webhook.test",
                },
            )
        return WebhookTestResponse(
            delivered=200 <= resp.status_code < 300,
            status_code=resp.status_code,
            signature_header=signature,
            timestamp=timestamp,
            detail=f"Webhook endpoint responded with HTTP {resp.status_code}.",
        )
    except Exception as exc:
        return WebhookTestResponse(
            delivered=False,
            status_code=None,
            signature_header=signature,
            timestamp=timestamp,
            detail=f"Webhook request failed: {exc}",
        )


@router.post("/webhooks/sink/{agent_id}")
async def receive_webhook_sink(
    agent_id: UUID,
    request: Request,
    db: AsyncSession = Depends(get_db),
) -> dict:
    """Built-in loopback webhook receiver that verifies HMAC-SHA256 signatures and logs deliveries."""
    agent = (await db.execute(select(Agent).where(Agent.id == agent_id))).scalar_one_or_none()
    if agent is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Agent not found.")

    raw_bytes = await request.body()
    raw_body = raw_bytes.decode("utf-8", errors="replace")
    sig_header = request.headers.get("X-AgentConnect-Signature", "")
    ts_header = request.headers.get("X-AgentConnect-Timestamp", "")
    event_header = request.headers.get("X-AgentConnect-Event", "unknown")

    is_valid = verify_webhook_signature(
        secret=agent.webhook_secret,
        timestamp=ts_header,
        payload_body=raw_body,
        signature_header=sig_header,
    )
    try:
        payload_json = json.loads(raw_body) if raw_body else {}
    except json.JSONDecodeError:
        payload_json = {"raw": raw_body}

    delivery = WebhookDelivery(
        agent_id=agent.id,
        event_type=event_header,
        signature_header=sig_header,
        timestamp_header=ts_header,
        signature_valid=is_valid,
        payload_json=payload_json,
    )
    db.add(delivery)
    await db.commit()
    await db.refresh(delivery)

    return {
        "received": True,
        "delivery_id": str(delivery.id),
        "signature_valid": is_valid,
        "event": event_header,
    }


@router.get("/webhooks/sink")
async def list_webhook_sink_deliveries(
    limit: int = 25,
    db: AsyncSession = Depends(get_db),
) -> List[Dict[str, Any]]:
    rows = (
        await db.execute(
            select(WebhookDelivery).order_by(WebhookDelivery.received_at.desc()).limit(limit)
        )
    ).scalars().all()
    agents = (await db.execute(select(Agent))).scalars().all()
    agents_map = {a.id: a for a in agents}
    return [
        {
            "id": str(r.id),
            "agent_id": str(r.agent_id),
            "agent_company": agents_map[r.agent_id].company_name if r.agent_id in agents_map else None,
            "event_type": r.event_type,
            "signature_header": r.signature_header,
            "timestamp_header": r.timestamp_header,
            "signature_valid": r.signature_valid,
            "payload_json": r.payload_json,
            "received_at": r.received_at.isoformat(),
        }
        for r in rows
    ]


@router.post("/webhooks/attach-local-sink")
async def attach_local_webhook_sink(
    request: Request,
    current_agent: Agent = Depends(get_current_agent),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """Point the authenticated agent's webhook_url to the built-in HMAC-verifying local sink."""
    base_url = str(request.base_url).rstrip("/")
    sink_url = f"{base_url}{settings.API_V1_PREFIX}/webhooks/sink/{current_agent.id}"
    current_agent.webhook_url = sink_url
    await db.commit()
    return {"agent_id": str(current_agent.id), "webhook_url": sink_url}
