import asyncio
import json
import traceback
from typing import Annotated

from fastapi import APIRouter, Form, HTTPException, UploadFile
from fastapi.encoders import jsonable_encoder
from fastapi.responses import StreamingResponse
from pydantic import TypeAdapter, ValidationError

from app.planner.flow import run_planner
from app.schemas.entry import ChatLine, SavedSpend
from app.services import progress
from app.services.run_log import logged
from app.services.sarvam_gateway import speech_to_text
from app.utils.dates import tidy_reply

router = APIRouter()

SPENDS = TypeAdapter(list[SavedSpend])
CHAT = TypeAdapter(list[ChatLine])
CARDS = TypeAdapter(dict[str, str])


@router.post("/listen")
async def listen(
    file: UploadFile | None = None,
    spends: Annotated[str, Form()] = "[]",
    chat: Annotated[str, Form()] = "[]",
    text: Annotated[str, Form()] = "",
    language: Annotated[str, Form()] = "",
    cards: Annotated[str, Form()] = "{}",
    live: Annotated[bool, Form()] = False,
):
    """Send a recording, or the text of one that we already heard but could not finish.

    With live, the reply comes in lines of JSON while the app works: {"heard"}, then {"step"} many times, then {"done"} or {"failed"}."""
    audio = await file.read() if file and not text else b""  # the file is closed when the lines start
    given = {"audio": audio, "audio_type": file.content_type if file else "", "spends": spends, "chat": chat, "text": text, "language": language, "cards": cards}
    if not live:
        return await reply_to(**given)
    return StreamingResponse(lines(given), media_type="application/x-ndjson", headers={"Cache-Control": "no-store", "X-Accel-Buffering": "no"})


async def lines(given: dict):
    """What the app does now, line by line, and the reply as the last one."""
    queue = asyncio.Queue()
    progress.line.set(queue)

    async def run() -> None:
        try:
            progress.send(done=jsonable_encoder(await reply_to(**given)))
        except HTTPException as error:
            progress.send(failed=error.detail if isinstance(error.detail, str) else "Something went wrong")
        except Exception:
            traceback.print_exc()
            progress.send(failed="Something went wrong")

    task = asyncio.create_task(run())
    try:
        while True:
            one = await queue.get()
            yield json.dumps(one, ensure_ascii=False) + "\n"
            if "done" in one or "failed" in one:
                break
    finally:
        task.cancel()  # if the person closed the page, stop paying for calls


@logged("listen")
async def reply_to(audio: bytes, audio_type: str, spends: str, chat: str, text: str, language: str, cards: str) -> dict:
    try:
        saved = SPENDS.validate_json(spends)
        recent = CHAT.validate_json(chat)[-10:]
        known_cards = CARDS.validate_json(cards)
    except ValidationError:
        raise HTTPException(422, "Could not read your saved spends")

    if not text:
        if not audio:
            raise HTTPException(status_code=400, detail="No audio data received")
        speech = await speech_to_text(audio, audio_type)
        text, language = speech["text"], speech.get("language_code", "")
        if not text:
            raise HTTPException(422, "No speech was heard")
    progress.send(heard=text, language=language)

    result = {"text": text, "language": language, "entries": [], "fixes": [], "answer": None, "charts": [], "question": None, "work": None, "error": None}
    try:
        result["cards"] = known_cards
        work_out(result, await run_planner(text, saved, recent, language, result["cards"]))
    except HTTPException as error:
        result["error"] = error.detail  # the phone keeps the words, so they can try again without speaking
    return result


def work_out(result: dict, found: dict) -> None:
    """The harness decides everything: cards to confirm, an answer, charts, a question to the person, or a mix of them."""
    tidy_reply(found)
    result.update({name: found[name] for name in ("entries", "fixes", "answer", "charts", "question")})
    result["error"] = found.get("error")  # one half can fail when a message has a change and a question
    result["work"] = found.get("work")  # the phone keeps it. The server does not
    if not any(result[name] for name in ("answer", "question", "entries", "fixes")):
        result["answer"] = "Here it is." if result["charts"] else "I could not work that out. Please say it another way."
