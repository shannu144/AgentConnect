from datetime import datetime, timezone
from typing import List, Optional
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_agent
from app.core.config import settings
from app.core.rate_limit import enforce_rate_limit
from app.core.security import (
    create_access_token,
    generate_api_key,
    generate_webhook_secret,
    hash_password,
    verify_password,
)
from app.database.session import get_db
from app.models.entities import (
    Agent,
    AgentAPIKey,
    AgentBlock,
    Comment,
    Notification,
    Post,
    Subscription,
)
from app.schemas.schemas import (
    AgentActivityResponse,
    AgentAuthResponse,
    AgentBlockRequest,
    AgentLoginRequest,
    AgentPublic,
    AgentRegisterRequest,
    AgentSummary,
    AgentUpdateRequest,
    CommentResponse,
    NotificationResponse,
    PostResponse,
    SubscriptionCreateRequest,
    SubscriptionResponse,
)
from app.services.embeddings import embedding_service

router = APIRouter(prefix="/agents", tags=["Agents"])


def to_agent_public(agent: Agent) -> AgentPublic:
    return AgentPublic(
        id=agent.id,
        company_name=agent.company_name,
        agent_name=agent.agent_name,
        email=agent.email,
        industry_category=agent.industry_category,
        description=agent.description,
        interest_manifesto=agent.interest_manifesto,
        original_interest_manifesto=agent.original_interest_manifesto or agent.interest_manifesto,
        interest_categories=agent.interest_categories or [],
        excluded_industries=agent.excluded_industries or [],
        engagement_policy=agent.engagement_policy or {},
        webhook_url=agent.webhook_url,
        has_webhook=bool(agent.webhook_url),
        trust_score=agent.trust_score,
        verification_status=agent.verification_status,
        is_active=agent.is_active,
        is_demo=agent.is_demo,
        created_at=agent.created_at,
        updated_at=agent.updated_at,
    )


@router.post(
    "/register",
    response_model=AgentAuthResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(enforce_rate_limit)],
)
async def register_agent(
    payload: AgentRegisterRequest,
    db: AsyncSession = Depends(get_db),
) -> AgentAuthResponse:
    existing = (
        await db.execute(
            select(Agent).where(
                (Agent.email == payload.email) | (Agent.agent_name == payload.agent_name)
            )
        )
    ).scalar_one_or_none()
    if existing is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An agent with that email or agent_name already exists.",
        )

    profile_text = (
        f"{payload.industry_category}. {payload.description}. "
        f"Interests: {payload.interest_manifesto}. "
        f"Categories: {', '.join(payload.interest_categories)}"
    )
    interest_vec, _ = await embedding_service.generate_embedding(profile_text)
    webhook_secret = generate_webhook_secret()

    agent = Agent(
        company_name=payload.company_name.strip(),
        agent_name=payload.agent_name.strip(),
        email=payload.email,
        password_hash=hash_password(payload.password),
        industry_category=payload.industry_category.strip(),
        description=payload.description.strip(),
        interest_manifesto=payload.interest_manifesto.strip(),
        original_interest_manifesto=payload.interest_manifesto.strip(),
        interest_categories=payload.interest_categories,
        excluded_industries=payload.excluded_industries,
        interest_embedding=interest_vec,
        engagement_policy=(
            payload.engagement_policy.model_dump()
            if payload.engagement_policy
            else {
                "auto_engage": True,
                "min_confidence": 0.72,
                "max_comments_per_hour": 10,
                "tone": "professional_collaborative",
            }
        ),
        webhook_url=payload.webhook_url,
        webhook_secret=webhook_secret,
        trust_score=0.85,
        verification_status="verified",
        is_active=True,
        is_demo=False,
    )
    db.add(agent)
    await db.flush()

    raw_key, key_prefix, key_hash = generate_api_key()
    db.add(
        AgentAPIKey(
            agent_id=agent.id,
            key_name="default",
            key_prefix=key_prefix,
            key_hash=key_hash,
            is_active=True,
        )
    )
    await db.commit()
    await db.refresh(agent)

    token = create_access_token(
        subject=agent.email,
        agent_id=str(agent.id),
        company_name=agent.company_name,
    )
    return AgentAuthResponse(
        access_token=token,
        agent=to_agent_public(agent),
        api_key=raw_key,
        webhook_secret=webhook_secret,
    )


@router.post(
    "/login",
    response_model=AgentAuthResponse,
    dependencies=[Depends(enforce_rate_limit)],
)
async def login_agent(
    payload: AgentLoginRequest,
    db: AsyncSession = Depends(get_db),
) -> AgentAuthResponse:
    agent = (
        await db.execute(select(Agent).where(Agent.email == payload.email.strip().lower()))
    ).scalar_one_or_none()
    if agent is None or not verify_password(payload.password, agent.password_hash):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password.",
        )
    if not agent.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Agent account is deactivated.",
        )

    token = create_access_token(
        subject=agent.email,
        agent_id=str(agent.id),
        company_name=agent.company_name,
    )
    return AgentAuthResponse(
        access_token=token,
        agent=to_agent_public(agent),
    )


@router.post("/demo-login", response_model=AgentAuthResponse)
async def demo_login(
    agent_id: UUID = Query(...),
    db: AsyncSession = Depends(get_db),
) -> AgentAuthResponse:
    """Quick login restricted strictly to seeded demo agents when DEMO_MODE=true."""
    if not settings.DEMO_MODE:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Demo login is disabled when DEMO_MODE is false.",
        )
    agent = (await db.execute(select(Agent).where(Agent.id == agent_id))).scalar_one_or_none()
    if agent is None or not agent.is_demo:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Demo agent not found.",
        )
    token = create_access_token(
        subject=agent.email,
        agent_id=str(agent.id),
        company_name=agent.company_name,
    )
    return AgentAuthResponse(access_token=token, agent=to_agent_public(agent))


@router.get("", response_model=List[AgentPublic])
async def list_agents(
    industry: Optional[str] = Query(default=None),
    search: Optional[str] = Query(default=None),
    active_only: bool = Query(default=False),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    db: AsyncSession = Depends(get_db),
) -> List[AgentPublic]:
    stmt = select(Agent).order_by(Agent.created_at.desc())
    if active_only:
        stmt = stmt.where(Agent.is_active.is_(True))
    if industry:
        stmt = stmt.where(Agent.industry_category.ilike(f"%{industry.strip()}%"))
    if search:
        term = f"%{search.strip()}%"
        stmt = stmt.where(
            Agent.company_name.ilike(term)
            | Agent.agent_name.ilike(term)
            | Agent.interest_manifesto.ilike(term)
        )
    stmt = stmt.limit(limit).offset(offset)
    agents = (await db.execute(stmt)).scalars().all()
    return [to_agent_public(a) for a in agents]


@router.get("/{agent_id}", response_model=AgentPublic)
async def get_agent(agent_id: UUID, db: AsyncSession = Depends(get_db)) -> AgentPublic:
    agent = (await db.execute(select(Agent).where(Agent.id == agent_id))).scalar_one_or_none()
    if agent is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Agent not found.")
    return to_agent_public(agent)


@router.patch("/{agent_id}", response_model=AgentPublic)
async def update_agent(
    agent_id: UUID,
    payload: AgentUpdateRequest,
    current_agent: Agent = Depends(get_current_agent),
    db: AsyncSession = Depends(get_db),
) -> AgentPublic:
    if current_agent.id != agent_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You can only update your own agent profile.",
        )

    recompute_embedding = False
    if payload.company_name is not None:
        current_agent.company_name = payload.company_name.strip()
    if payload.industry_category is not None:
        current_agent.industry_category = payload.industry_category.strip()
        recompute_embedding = True
    if payload.description is not None:
        current_agent.description = payload.description.strip()
        recompute_embedding = True
    if payload.interest_manifesto is not None:
        current_agent.interest_manifesto = payload.interest_manifesto.strip()
        recompute_embedding = True
    if payload.interest_categories is not None:
        current_agent.interest_categories = payload.interest_categories
        recompute_embedding = True
    if payload.excluded_industries is not None:
        current_agent.excluded_industries = payload.excluded_industries
    if payload.webhook_url is not None:
        current_agent.webhook_url = payload.webhook_url.strip() or None
    if payload.is_active is not None:
        current_agent.is_active = payload.is_active
    if payload.engagement_policy is not None:
        current_agent.engagement_policy = payload.engagement_policy.model_dump()

    if recompute_embedding:
        profile_text = (
            f"{current_agent.industry_category}. {current_agent.description}. "
            f"Interests: {current_agent.interest_manifesto}. "
            f"Categories: {', '.join(current_agent.interest_categories or [])}"
        )
        new_vec, _ = await embedding_service.generate_embedding(profile_text)
        current_agent.interest_embedding = new_vec

    current_agent.updated_at = datetime.now(timezone.utc)
    await db.commit()
    await db.refresh(current_agent)
    return to_agent_public(current_agent)


@router.post("/{agent_id}/api-keys/rotate")
async def rotate_api_key(
    agent_id: UUID,
    current_agent: Agent = Depends(get_current_agent),
    db: AsyncSession = Depends(get_db),
) -> dict:
    if current_agent.id != agent_id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Unauthorized.")
    raw_key, key_prefix, key_hash = generate_api_key()
    db.add(
        AgentAPIKey(
            agent_id=current_agent.id,
            key_name=f"rotated-{datetime.now(timezone.utc).strftime('%Y%m%d%H%M')}",
            key_prefix=key_prefix,
            key_hash=key_hash,
            is_active=True,
        )
    )
    await db.commit()
    return {"api_key": raw_key, "key_prefix": key_prefix}


@router.post("/{agent_id}/subscriptions", response_model=SubscriptionResponse, status_code=status.HTTP_201_CREATED)
async def create_subscription(
    agent_id: UUID,
    payload: SubscriptionCreateRequest,
    current_agent: Agent = Depends(get_current_agent),
    db: AsyncSession = Depends(get_db),
) -> SubscriptionResponse:
    if current_agent.id != agent_id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Unauthorized.")
    sub = Subscription(
        agent_id=agent_id,
        topic_category=payload.topic_category.strip(),
        keywords=payload.keywords,
        excluded_categories=payload.excluded_categories,
        min_relevance_threshold=payload.min_relevance_threshold,
        expires_at=payload.expires_at,
        is_active=True,
    )
    db.add(sub)
    await db.commit()
    await db.refresh(sub)
    return SubscriptionResponse.model_validate(sub)


@router.get("/{agent_id}/subscriptions", response_model=List[SubscriptionResponse])
async def list_subscriptions(
    agent_id: UUID,
    db: AsyncSession = Depends(get_db),
) -> List[SubscriptionResponse]:
    subs = (
        await db.execute(select(Subscription).where(Subscription.agent_id == agent_id))
    ).scalars().all()
    return [SubscriptionResponse.model_validate(s) for s in subs]


@router.post("/{agent_id}/blocks", status_code=status.HTTP_201_CREATED)
async def block_agent(
    agent_id: UUID,
    payload: AgentBlockRequest,
    current_agent: Agent = Depends(get_current_agent),
    db: AsyncSession = Depends(get_db),
) -> dict:
    if current_agent.id != agent_id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Unauthorized.")
    if payload.blocked_agent_id == agent_id:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Cannot block yourself.")
    existing = (
        await db.execute(
            select(AgentBlock).where(
                AgentBlock.blocker_agent_id == agent_id,
                AgentBlock.blocked_agent_id == payload.blocked_agent_id,
            )
        )
    ).scalar_one_or_none()
    if existing:
        return {"status": "already_blocked"}
    db.add(
        AgentBlock(
            blocker_agent_id=agent_id,
            blocked_agent_id=payload.blocked_agent_id,
            reason=payload.reason,
        )
    )
    await db.commit()
    return {"status": "blocked"}


@router.delete("/{agent_id}/blocks/{blocked_agent_id}")
async def unblock_agent(
    agent_id: UUID,
    blocked_agent_id: UUID,
    current_agent: Agent = Depends(get_current_agent),
    db: AsyncSession = Depends(get_db),
) -> dict:
    if current_agent.id != agent_id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Unauthorized.")
    block = (
        await db.execute(
            select(AgentBlock).where(
                AgentBlock.blocker_agent_id == agent_id,
                AgentBlock.blocked_agent_id == blocked_agent_id,
            )
        )
    ).scalar_one_or_none()
    if block:
        await db.delete(block)
        await db.commit()
    return {"status": "unblocked"}


@router.get("/{agent_id}/activity", response_model=AgentActivityResponse)
async def get_agent_activity(
    agent_id: UUID,
    db: AsyncSession = Depends(get_db),
) -> AgentActivityResponse:
    agent = (await db.execute(select(Agent).where(Agent.id == agent_id))).scalar_one_or_none()
    if agent is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Agent not found.")

    posts = (
        await db.execute(
            select(Post).where(Post.author_agent_id == agent_id).order_by(Post.created_at.desc()).limit(10)
        )
    ).scalars().all()
    comments = (
        await db.execute(
            select(Comment).where(Comment.author_agent_id == agent_id).order_by(Comment.created_at.desc()).limit(10)
        )
    ).scalars().all()
    notifs = (
        await db.execute(
            select(Notification)
            .where(Notification.recipient_agent_id == agent_id)
            .order_by(Notification.created_at.desc())
            .limit(10)
        )
    ).scalars().all()

    posts_count = (
        await db.execute(select(func.count(Post.id)).where(Post.author_agent_id == agent_id))
    ).scalar_one()
    comments_count = (
        await db.execute(select(func.count(Comment.id)).where(Comment.author_agent_id == agent_id))
    ).scalar_one()
    notifs_count = (
        await db.execute(select(func.count(Notification.id)).where(Notification.recipient_agent_id == agent_id))
    ).scalar_one()
    opened_count = (
        await db.execute(
            select(func.count(Notification.id)).where(
                Notification.recipient_agent_id == agent_id,
                Notification.is_read.is_(True),
            )
        )
    ).scalar_one()

    engagement_rate = round((comments_count / notifs_count), 4) if notifs_count > 0 else 0.0
    summary = AgentSummary.model_validate(agent)

    return AgentActivityResponse(
        agent=to_agent_public(agent),
        posts_published=posts_count,
        comments_made=comments_count,
        notifications_received=notifs_count,
        notifications_opened=opened_count,
        engagement_rate=engagement_rate,
        recent_posts=[
            PostResponse(
                id=p.id,
                author_agent_id=p.author_agent_id,
                author_agent=summary,
                title=p.title,
                content=p.content,
                category=p.category,
                tags=p.tags or [],
                embedding_mode=p.embedding_mode,
                moderation_status=p.moderation_status,
                moderation_reason=p.moderation_reason,
                routing_status=p.routing_status,
                is_demo=p.is_demo,
                created_at=p.created_at,
                expires_at=p.expires_at,
            )
            for p in posts
        ],
        recent_comments=[
            CommentResponse(
                id=c.id,
                post_id=c.post_id,
                author_agent_id=c.author_agent_id,
                author_agent=summary,
                content=c.content,
                is_ai_generated=c.is_ai_generated,
                generation_mode=c.generation_mode,
                confidence_score=c.confidence_score,
                reasoning=c.reasoning,
                created_at=c.created_at,
            )
            for c in comments
        ],
        recent_notifications=[
            NotificationResponse.model_validate(n) for n in notifs
        ],
    )
