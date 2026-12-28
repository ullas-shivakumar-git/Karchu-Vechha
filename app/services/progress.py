"""What the app is doing right now, for the person who waits. The code says it when it does it, so it costs no call and it is always true.

A line goes only to the phone that asked. Nothing is kept.
"""
import asyncio
from contextvars import ContextVar

from app.utils.dates import tidy_dates

line: ContextVar[asyncio.Queue | None] = ContextVar("line", default=None)


def send(**what) -> None:
    queue = line.get()
    if queue is not None:
        queue.put_nowait(what)


def tell(step: str, detail: str = "") -> None:
    """One step, like "Counting 12 of 57 things", and more about it in small letters."""
    send(step=step, detail=tidy_dates(detail)[:300])
