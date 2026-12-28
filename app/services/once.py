"""The store for one message: the same call to Sarvam is made once, and the second time its result comes from here.

It lives in memory only while one message is answered, so nothing that a person said or bought is kept.
"""
import asyncio
import json
from contextvars import ContextVar
from functools import wraps

store: ContextVar[dict | None] = ContextVar("store", default=None)


def new_store() -> None:
    store.set({})


def once(call):
    """Use it on a call that gives the same reply for the same input. temperature above 0 asks for another reply, so that is always a new call."""
    @wraps(call)
    async def wrapped(*args, **more):
        saved = store.get()
        temperature = more.get("temperature", args[2] if len(args) > 2 else 0)
        if saved is None or temperature:
            return await call(*args, **more)
        key = json.dumps([call.__name__, args, more], sort_keys=True, ensure_ascii=False, default=str)
        if key not in saved:
            saved[key] = asyncio.ensure_future(call(*args, **more))
        try:
            return await asyncio.shield(saved[key])
        except Exception:
            saved.pop(key, None)  # a failed call is not saved
            raise
    return wrapped
