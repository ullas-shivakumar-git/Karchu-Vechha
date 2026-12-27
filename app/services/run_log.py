"""A log of each request, for testing on our own computer. It is on only while the folder logs/requests exists.

The log holds what the person said, so never make that folder on a public server. Git leaves logs/ out.
"""
import json
import time
from contextvars import ContextVar
from datetime import datetime
from functools import wraps
from pathlib import Path

from fastapi import HTTPException
from pydantic import BaseModel

FOLDER = Path("logs/requests")
steps: ContextVar[list | None] = ContextVar("steps", default=None)


def plain(value):
    """Make it fit for JSON. The list of spends is only counted, and sound is left out."""
    if isinstance(value, BaseModel):
        return plain(value.model_dump(mode="json"))
    if isinstance(value, dict):
        return {str(key): f"<{len(one)} spends>" if key == "spends" and isinstance(one, list) and len(one) > 10 else plain(one) for key, one in value.items()}
    if isinstance(value, (list, tuple, set)):
        return [plain(one) for one in value]
    return value if isinstance(value, (str, int, float, bool, type(None))) else f"<{type(value).__name__}>"


def note(name: str, given, gave, seconds: float = 0) -> None:
    """Write down one step of the request that is running now."""
    log = steps.get()
    if log is not None:
        log.append({"step": len(log) + 1, "name": name, "seconds": round(seconds, 2), "input": plain(given), "output": plain(gave)})


def rupees(log: list[dict]) -> float:
    """What the calls to the model and Prism cost, from the prices in SARVAM_CREDITS.md. Speech is not in it."""
    paid = 0.0
    for one in log:
        used = (one["output"].get("usage") if isinstance(one["output"], dict) else None) or {}
        if one["name"] == "prism":
            paid += used.get("input_tokens", 0) * 4
        elif one["name"] == "model":
            cached = (used.get("prompt_tokens_details") or {}).get("cached_tokens") or 0
            paid += (used.get("prompt_tokens", 0) - cached) * 10 + cached * 0.25 + used.get("completion_tokens", 0) * 25
    return round(paid / 1_000_000, 4)


def save(name: str, given: dict, gave, log: list[dict], seconds: float) -> None:
    now = datetime.now()
    calls = {kind: sum(one["name"] == kind for one in log) for kind in ("model", "prism", "speech", "voice")}
    gave = plain(gave)
    record = {"request": name, "time": f"{now:%Y-%m-%d %H:%M:%S}", "seconds": round(seconds, 1), "rupees": rupees(log), "calls": calls, "input": plain(given), "output": gave, "steps": log}
    file = f"{now:%Y-%m-%d_%H-%M-%S-%f}_{name}.json"
    (FOLDER / file).write_text(json.dumps(record, ensure_ascii=False, indent=1), encoding="utf-8")
    said = gave if isinstance(gave, dict) else {}
    line = {"time": record["time"], "request": name, "said": said.get("text"), "answer": said.get("answer") or said.get("summary"), "question": said.get("question"), "cards": len(said.get("entries") or []) + len(said.get("fixes") or []),
            "charts": len(said.get("charts") or []), "error": said.get("error"), **calls, "seconds": record["seconds"], "rupees": record["rupees"], "file": file}
    with open(FOLDER / "all.jsonl", "a", encoding="utf-8") as all_requests:
        all_requests.write(json.dumps(line, ensure_ascii=False) + "\n")


def logged(name: str):
    """Put this under @router.post, and the request is logged."""
    def around(function):
        @wraps(function)
        async def run(*args, **kwargs):
            if not FOLDER.is_dir():
                return await function(*args, **kwargs)
            log: list[dict] = []
            steps.set(log)
            start, gave = time.perf_counter(), None
            try:
                gave = await function(*args, **kwargs)
                return gave
            except HTTPException as error:
                gave = {"error": error.detail}
                raise
            except Exception as error:
                gave = {"error": repr(error)}
                raise
            finally:
                given = {key: f"<{value.count(chr(34) + 'item' + chr(34))} spends>" if key == "spends" and isinstance(value, str) else value for key, value in kwargs.items()}
                try:
                    save(name, given, gave, log, time.perf_counter() - start)
                except OSError as error:
                    print("The log was not saved:", error)
        return run
    return around
