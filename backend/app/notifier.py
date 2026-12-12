"""In-dashboard notifications (stored in Neon) plus optional phone push through ntfy.sh."""
import asyncio
import logging

import httpx

from . import db
from .config import settings

log = logging.getLogger("aeron.notify")
_tasks: set = set()


async def _push(title: str, body: str) -> None:
    try:
        async with httpx.AsyncClient(timeout=5) as client:
            await client.post(
                f"{settings.ntfy_server}/{settings.ntfy_topic}",
                content=(body or title).encode("utf-8"),
                headers={"Title": title.encode("ascii", "ignore").decode() or "Aeron"},
            )
    except Exception as e:  # never let a push problem affect device control
        log.warning("Push notification failed: %s", type(e).__name__)


async def notify(kind: str, title: str, body: str = "") -> None:
    try:
        async with db.pool.connection() as conn:
            await conn.execute("INSERT INTO notifications (kind, title, body) VALUES (%s, %s, %s)", (kind, title, body))
    except Exception as e:
        log.error("Could not store notification: %s", type(e).__name__)
    if settings.ntfy_topic:
        t = asyncio.create_task(_push(title, body))
        _tasks.add(t)
        t.add_done_callback(_tasks.discard)
