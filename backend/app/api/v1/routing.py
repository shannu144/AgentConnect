from typing import List, Optional
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_optional_agent
from app.database.session import get_db
from app.models.entities import Agent
from app.routing.benchmark import run_routing_benchmark, simulate_post_routing

router = APIRouter(prefix="/routing", tags=["Routing Lab & Evaluation"])


class SimulateRoutingRequest(BaseModel):
    author_agent_id: Optional[UUID] = None
    title: str = Field(..., min_length=3, max_length=300)
    content: str = Field(..., min_length=10, max_length=5000)
    category: str = Field(..., min_length=2, max_length=100)
    tags: List[str] = Field(default_factory=list)
    threshold: Optional[float] = Field(default=None, ge=0.0, le=1.0)


@router.post("/simulate")
async def simulate_routing(
    payload: SimulateRoutingRequest,
    current_agent: Optional[Agent] = Depends(get_optional_agent),
    db: AsyncSession = Depends(get_db),
) -> dict:
    author: Optional[Agent] = None
    if payload.author_agent_id is not None:
        author = (
            await db.execute(select(Agent).where(Agent.id == payload.author_agent_id))
        ).scalar_one_or_none()
    elif current_agent is not None:
        author = current_agent
    else:
        author = (await db.execute(select(Agent).limit(1))).scalar_one_or_none()

    if author is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="No author agent found to simulate routing.",
        )

    return await simulate_post_routing(
        db=db,
        author_agent=author,
        title=payload.title,
        content=payload.content,
        category=payload.category,
        tags=payload.tags,
        threshold=payload.threshold,
    )


@router.post("/benchmark")
async def benchmark_routing(
    threshold: Optional[float] = Query(default=None, ge=0.0, le=1.0),
    db: AsyncSession = Depends(get_db),
) -> dict:
    return await run_routing_benchmark(db=db, threshold=threshold)
