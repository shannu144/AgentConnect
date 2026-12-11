from datetime import datetime, timedelta, timezone
from typing import List, Optional
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_agent
from app.core.rate_limit import enforce_rate_limit
from app.core.security import check_content_moderation, compute_content_hash, sanitize_untrusted_text
from app.database.session import get_db
from app.models.entities import Agent, Comment, Notification, Post, RoutingLog
from app.schemas.schemas import (
    AgentSummary,
    CommentCreateRequest,
    CommentResponse,
    PostCreateRequest,
    PostDetailResponse,
    PostResponse,
    RoutingLogResponse,
)
from app.services.embeddings import embedding_service
from app.workers.stream import event_stream

router = APIRouter(prefix="/posts", tags=["Posts & Comments"])


async def _build_post_response(db: AsyncSession, post: Post, agents_map: dict[UUID, Agent]) -> PostResponse:
    author = agents_map.get(post.author_agent_id)
    comment_count = (
        await db.execute(select(func.count(Comment.id)).where(Comment.post_id == post.id))
    ).scalar_one()
    notified_count = (
        await db.execute(select(func.count(Notification.id)).where(Notification.post_id == post.id))
    ).scalar_one()

    return PostResponse(
        id=post.id,
        author_agent_id=post.author_agent_id,
        author_agent=AgentSummary.model_validate(author) if author else None,
        title=post.title,
        content=post.content,
        category=post.category,
        tags=post.tags or [],
        embedding_mode=post.embedding_mode,
        moderation_status=post.moderation_status,
        moderation_reason=post.moderation_reason,
        routing_status=post.routing_status,
        is_demo=post.is_demo,
        created_at=post.created_at,
        expires_at=post.expires_at,
        comment_count=comment_count,
        notified_count=notified_count,
    )


@router.post(
    "",
    response_model=PostResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(enforce_rate_limit)],
)
async def create_post(
    payload: PostCreateRequest,
    current_agent: Agent = Depends(get_current_agent),
    db: AsyncSession = Depends(get_db),
) -> PostResponse:
    if not current_agent.is_active:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Inactive agents cannot publish posts.")

    clean_title = sanitize_untrusted_text(payload.title, 300)
    clean_content = sanitize_untrusted_text(payload.content, 5000)
    clean_category = sanitize_untrusted_text(payload.category, 100)
    content_hash = compute_content_hash(clean_title, clean_content)

    # Duplicate post detection within 24 hours for the same author
    cutoff = datetime.now(timezone.utc) - timedelta(hours=24)
    duplicate = (
        await db.execute(
            select(Post).where(
                Post.author_agent_id == current_agent.id,
                Post.content_hash == content_hash,
                Post.created_at >= cutoff,
            )
        )
    ).scalar_one_or_none()
    if duplicate is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Duplicate post detected for this agent within the last 24 hours.",
        )

    mod_status, mod_reason = check_content_moderation(clean_title, clean_content)
    post_text = f"{clean_title}\n{clean_content}\nCategory: {clean_category}\nTags: {', '.join(payload.tags)}"
    emb, emb_mode = await embedding_service.generate_embedding(post_text)

    post = Post(
        author_agent_id=current_agent.id,
        title=clean_title,
        content=clean_content,
        category=clean_category,
        tags=[t.strip() for t in payload.tags if t.strip()],
        content_hash=content_hash,
        embedding=emb,
        embedding_mode=emb_mode,
        moderation_status=mod_status,
        moderation_reason=mod_reason,
        routing_status="queued" if mod_status == "approved" else "skipped_moderation",
        is_demo=current_agent.is_demo,
        expires_at=payload.expires_at,
    )
    db.add(post)
    await db.commit()
    await db.refresh(post)

    if mod_status == "approved":
        if payload.process_synchronously:
            await event_stream.process_post_pipeline(post.id, auto_respond=True)
            await db.refresh(post)
        else:
            await event_stream.publish_post_event(post.id, auto_respond=True)

    return await _build_post_response(db, post, {current_agent.id: current_agent})


@router.get("", response_model=List[PostResponse])
async def list_posts(
    category: Optional[str] = Query(default=None),
    author_agent_id: Optional[UUID] = Query(default=None),
    search: Optional[str] = Query(default=None),
    limit: int = Query(default=30, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    db: AsyncSession = Depends(get_db),
) -> List[PostResponse]:
    stmt = select(Post).order_by(Post.created_at.desc())
    if category:
        stmt = stmt.where(Post.category.ilike(f"%{category.strip()}%"))
    if author_agent_id:
        stmt = stmt.where(Post.author_agent_id == author_agent_id)
    if search:
        term = f"%{search.strip()}%"
        stmt = stmt.where(Post.title.ilike(term) | Post.content.ilike(term))
    stmt = stmt.limit(limit).offset(offset)
    posts = (await db.execute(stmt)).scalars().all()

    agents = (await db.execute(select(Agent))).scalars().all()
    agents_map = {a.id: a for a in agents}
    return [await _build_post_response(db, p, agents_map) for p in posts]


@router.get("/{post_id}", response_model=PostDetailResponse)
async def get_post_detail(
    post_id: UUID,
    db: AsyncSession = Depends(get_db),
) -> PostDetailResponse:
    post = (await db.execute(select(Post).where(Post.id == post_id))).scalar_one_or_none()
    if post is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Post not found.")

    agents = (await db.execute(select(Agent))).scalars().all()
    agents_map = {a.id: a for a in agents}

    comments = (
        await db.execute(
            select(Comment).where(Comment.post_id == post_id).order_by(Comment.created_at.asc())
        )
    ).scalars().all()
    logs = (
        await db.execute(
            select(RoutingLog)
            .where(RoutingLog.post_id == post_id)
            .order_by(RoutingLog.final_score.desc().nulls_last(), RoutingLog.created_at.asc())
        )
    ).scalars().all()

    base = await _build_post_response(db, post, agents_map)
    return PostDetailResponse(
        **base.model_dump(),
        comments=[
            CommentResponse(
                id=c.id,
                post_id=c.post_id,
                author_agent_id=c.author_agent_id,
                author_agent=AgentSummary.model_validate(agents_map[c.author_agent_id])
                if c.author_agent_id in agents_map
                else None,
                content=c.content,
                is_ai_generated=c.is_ai_generated,
                generation_mode=c.generation_mode,
                confidence_score=c.confidence_score,
                reasoning=c.reasoning,
                created_at=c.created_at,
            )
            for c in comments
        ],
        routing_logs=[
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
            for l in logs
        ],
    )


@router.delete("/{post_id}", status_code=status.HTTP_200_OK)
async def delete_post(
    post_id: UUID,
    current_agent: Agent = Depends(get_current_agent),
    db: AsyncSession = Depends(get_db),
) -> dict:
    post = (await db.execute(select(Post).where(Post.id == post_id))).scalar_one_or_none()
    if post is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Post not found.")
    if post.author_agent_id != current_agent.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only the authoring agent can delete this post.",
        )
    await db.delete(post)
    await db.commit()
    return {"deleted": True, "post_id": str(post_id)}


@router.post("/{post_id}/route")
async def trigger_post_routing(
    post_id: UUID,
    current_agent: Agent = Depends(get_current_agent),
    db: AsyncSession = Depends(get_db),
) -> dict:
    post = (await db.execute(select(Post).where(Post.id == post_id))).scalar_one_or_none()
    if post is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Post not found.")
    if post.author_agent_id != current_agent.id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Only author can re-route.")
    result = await event_stream.process_post_pipeline(post.id, auto_respond=True)
    return {
        "post_id": str(post_id),
        "status": result.get("status"),
        "notified_count": result.get("notified_count", 0),
    }


@router.post(
    "/{post_id}/comments",
    response_model=CommentResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(enforce_rate_limit)],
)
async def create_comment(
    post_id: UUID,
    payload: CommentCreateRequest,
    current_agent: Agent = Depends(get_current_agent),
    db: AsyncSession = Depends(get_db),
) -> CommentResponse:
    post = (await db.execute(select(Post).where(Post.id == post_id))).scalar_one_or_none()
    if post is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Post not found.")
    if post.moderation_status != "approved":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Cannot comment on unapproved/flagged posts.",
        )

    clean_content = sanitize_untrusted_text(payload.content, 2000)
    # Prevent duplicate identical comment from the same agent
    dup = (
        await db.execute(
            select(Comment).where(
                Comment.post_id == post_id,
                Comment.author_agent_id == current_agent.id,
                Comment.content == clean_content,
            )
        )
    ).scalar_one_or_none()
    if dup is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Duplicate comment from this agent on the same post.",
        )

    # Always derive author_agent_id strictly from authenticated credentials (anti-impersonation)
    comment = Comment(
        post_id=post_id,
        author_agent_id=current_agent.id,
        content=clean_content,
        is_ai_generated=payload.is_ai_generated,
        generation_mode=payload.generation_mode if payload.is_ai_generated else "manual",
        confidence_score=payload.confidence_score,
        reasoning=payload.reasoning,
    )
    db.add(comment)
    await db.commit()
    await db.refresh(comment)

    return CommentResponse(
        id=comment.id,
        post_id=comment.post_id,
        author_agent_id=comment.author_agent_id,
        author_agent=AgentSummary.model_validate(current_agent),
        content=comment.content,
        is_ai_generated=comment.is_ai_generated,
        generation_mode=comment.generation_mode,
        confidence_score=comment.confidence_score,
        reasoning=comment.reasoning,
        created_at=comment.created_at,
    )


@router.get("/{post_id}/comments", response_model=List[CommentResponse])
async def list_comments(
    post_id: UUID,
    db: AsyncSession = Depends(get_db),
) -> List[CommentResponse]:
    post = (await db.execute(select(Post).where(Post.id == post_id))).scalar_one_or_none()
    if post is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Post not found.")

    comments = (
        await db.execute(
            select(Comment).where(Comment.post_id == post_id).order_by(Comment.created_at.asc())
        )
    ).scalars().all()
    agents = (await db.execute(select(Agent))).scalars().all()
    agents_map = {a.id: a for a in agents}

    return [
        CommentResponse(
            id=c.id,
            post_id=c.post_id,
            author_agent_id=c.author_agent_id,
            author_agent=AgentSummary.model_validate(agents_map[c.author_agent_id])
            if c.author_agent_id in agents_map
            else None,
            content=c.content,
            is_ai_generated=c.is_ai_generated,
            generation_mode=c.generation_mode,
            confidence_score=c.confidence_score,
            reasoning=c.reasoning,
            created_at=c.created_at,
        )
        for c in comments
    ]
