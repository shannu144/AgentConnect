import asyncio
import json
import logging
from typing import Any, Dict, Optional
from uuid import UUID

from redis.asyncio import Redis
from sqlalchemy import select

from app.agents.responder import autonomous_responder
from app.core.config import settings
from app.database.session import AsyncSessionLocal
from app.models.entities import Post
from app.notifications.service import notification_service
from app.routing.engine import routing_engine

logger = logging.getLogger(__name__)


class EventStreamManager:
    """
    Publishes and consumes `post.published` events via Redis Streams (XADD/XREADGROUP/XACK)
    with automatic fallback to an in-process asyncio.Queue when REDIS_URL=memory:// or Redis is unreachable.
    """

    def __init__(self) -> None:
        self._redis: Optional[Redis] = None
        self._memory_queue: asyncio.Queue[Dict[str, Any]] = asyncio.Queue()
        self._worker_task: Optional[asyncio.Task[None]] = None
        self._running = False
        self.active_mode: str = "in_memory_async_fallback"

    async def start(self, start_worker: bool = True) -> None:
        self._running = True
        if not settings.use_memory_queue:
            try:
                client = Redis.from_url(settings.REDIS_URL, decode_responses=True)
                await client.ping()
                self._redis = client
                try:
                    await self._redis.xgroup_create(
                        name=settings.REDIS_STREAM_NAME,
                        groupname=settings.REDIS_CONSUMER_GROUP,
                        id="0",
                        mkstream=True,
                    )
                except Exception:
                    # Group already exists
                    pass
                self.active_mode = "redis_streams"
                logger.info("Connected to Redis Streams at %s", settings.REDIS_URL)
            except Exception as exc:
                logger.warning("Redis unavailable (%s); using in_memory_async_fallback queue.", exc)
                self._redis = None
                self.active_mode = "in_memory_async_fallback"
        else:
            self.active_mode = "in_memory_async_fallback"

        if start_worker and self._worker_task is None:
            self._worker_task = asyncio.create_task(self._consume_loop(), name="agentconnect-routing-worker")

    async def stop(self) -> None:
        self._running = False
        if self._worker_task is not None:
            self._worker_task.cancel()
            try:
                await self._worker_task
            except asyncio.CancelledError:
                pass
            self._worker_task = None
        if self._redis is not None:
            await self._redis.aclose()
            self._redis = None

    async def publish_post_event(self, post_id: UUID, auto_respond: bool = True) -> str:
        payload = {
            "event": "post.published",
            "post_id": str(post_id),
            "auto_respond": "1" if auto_respond else "0",
        }
        if self._redis is not None:
            msg_id = await self._redis.xadd(settings.REDIS_STREAM_NAME, payload)
            return str(msg_id)

        await self._memory_queue.put(payload)
        return f"mem-{post_id}"

    async def process_post_pipeline(self, post_id: UUID, auto_respond: bool = True) -> Dict[str, Any]:
        """Execute routing -> notification delivery -> autonomous agent evaluation."""
        async with AsyncSessionLocal() as db:
            post_res = await db.execute(select(Post).where(Post.id == post_id))
            post = post_res.scalar_one_or_none()
            if post is None:
                return {"error": f"Post {post_id} not found"}

            routing_result = await routing_engine.route_post(db, post)
            notifications = routing_result.get("notifications", [])
            if notifications:
                delivered = await notification_service.deliver_batch(db, notifications)
                if auto_respond:
                    await autonomous_responder.evaluate_batch(db, delivered)
            return routing_result

    async def _consume_loop(self) -> None:
        consumer_name = "worker-1"
        while self._running:
            try:
                if self._redis is not None:
                    entries = await self._redis.xreadgroup(
                        groupname=settings.REDIS_CONSUMER_GROUP,
                        consumername=consumer_name,
                        streams={settings.REDIS_STREAM_NAME: ">"},
                        count=10,
                        block=1000,
                    )
                    if not entries:
                        continue
                    for _stream_name, messages in entries:
                        for msg_id, fields in messages:
                            await self._handle_message(fields)
                            await self._redis.xack(
                                settings.REDIS_STREAM_NAME,
                                settings.REDIS_CONSUMER_GROUP,
                                msg_id,
                            )
                else:
                    try:
                        fields = await asyncio.wait_for(self._memory_queue.get(), timeout=1.0)
                    except asyncio.TimeoutError:
                        continue
                    await self._handle_message(fields)
                    self._memory_queue.task_done()
            except asyncio.CancelledError:
                break
            except Exception as exc:
                logger.exception("Error in event stream worker loop: %s", exc)
                await asyncio.sleep(1.0)

    async def _handle_message(self, fields: Dict[str, Any]) -> None:
        event_type = fields.get("event")
        if event_type == "post.published" and fields.get("post_id"):
            post_id = UUID(str(fields["post_id"]))
            auto_respond = str(fields.get("auto_respond", "1")) == "1"
            await self.process_post_pipeline(post_id=post_id, auto_respond=auto_respond)


event_stream = EventStreamManager()


async def run_standalone_worker() -> None:
    """Entrypoint for dedicated Docker worker container (`python -m app.workers.stream`)."""
    logging.basicConfig(level=logging.INFO)
    await event_stream.start(start_worker=False)
    logger.info("Standalone AgentConnect worker started in mode: %s", event_stream.active_mode)
    await event_stream._consume_loop()


if __name__ == "__main__":
    asyncio.run(run_standalone_worker())
