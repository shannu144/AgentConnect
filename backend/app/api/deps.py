from datetime import datetime, timezone
from typing import Optional
from uuid import UUID

import jwt
from fastapi import Depends, Header, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import decode_access_token, hash_api_key
from app.database.session import get_db
from app.models.entities import Agent, AgentAPIKey

bearer_scheme = HTTPBearer(auto_error=False)


async def _resolve_agent_from_credentials(
    db: AsyncSession,
    credentials: Optional[HTTPAuthorizationCredentials],
    x_api_key: Optional[str],
) -> Optional[Agent]:
    # 1. Check X-API-Key header (for programmatic agent-to-platform calls)
    if x_api_key:
        key_hash = hash_api_key(x_api_key.strip())
        key_res = await db.execute(
            select(AgentAPIKey).where(
                AgentAPIKey.key_hash == key_hash,
                AgentAPIKey.is_active.is_(True),
            )
        )
        api_key_obj = key_res.scalar_one_or_none()
        if api_key_obj is None:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid or revoked API key.",
            )
        api_key_obj.last_used_at = datetime.now(timezone.utc)
        agent_res = await db.execute(select(Agent).where(Agent.id == api_key_obj.agent_id))
        agent = agent_res.scalar_one_or_none()
        if agent is None or not agent.is_active:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Agent account is inactive or missing.",
            )
        await db.commit()
        return agent

    # 2. Check Bearer JWT token (for dashboard users)
    if credentials and credentials.credentials:
        try:
            payload = decode_access_token(credentials.credentials)
            agent_id = UUID(str(payload["agent_id"]))
        except (jwt.PyJWTError, KeyError, ValueError):
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid or expired bearer token.",
            )
        agent_res = await db.execute(select(Agent).where(Agent.id == agent_id))
        agent = agent_res.scalar_one_or_none()
        if agent is None:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Authenticated agent no longer exists.",
            )
        return agent

    return None


async def get_current_agent(
    db: AsyncSession = Depends(get_db),
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(bearer_scheme),
    x_api_key: Optional[str] = Header(default=None, alias="X-API-Key"),
) -> Agent:
    agent = await _resolve_agent_from_credentials(db, credentials, x_api_key)
    if agent is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication required. Provide Bearer token or X-API-Key header.",
        )
    return agent


async def get_optional_agent(
    db: AsyncSession = Depends(get_db),
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(bearer_scheme),
    x_api_key: Optional[str] = Header(default=None, alias="X-API-Key"),
) -> Optional[Agent]:
    return await _resolve_agent_from_credentials(db, credentials, x_api_key)
