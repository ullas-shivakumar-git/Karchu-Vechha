from typing import Annotated

from fastapi import APIRouter, Form, HTTPException, UploadFile
from pydantic import TypeAdapter, ValidationError

from app.harness.agent import run_agent
from app.schemas.entry import ChatLine, SavedSpend
from app.services.run_log import logged
from app.services.sarvam_gateway import speech_to_text

router = APIRouter()

SPENDS = TypeAdapter(list[SavedSpend])
CHAT = TypeAdapter(list[ChatLine])


@router.post("/listen")
@logged("listen")
async def listen(
    file: UploadFile | None = None,
    spends: Annotated[str, Form()] = "[]",
    chat: Annotated[str, Form()] = "[]",
    text: Annotated[str, Form()] = "",
    language: Annotated[str, Form()] = "",
):
    """Send a recording, or the text of one that we already heard but could not finish."""
    try:
        saved = SPENDS.validate_json(spends)
        recent = CHAT.validate_json(chat)[-10:]
    except ValidationError:
        raise HTTPException(422, "Could not read your saved spends")

    if not text:
        audio_data = await file.read() if file else b""
        if not audio_data:
            raise HTTPException(status_code=400, detail="No audio data received")
        speech = await speech_to_text(audio_data, file.content_type)
        text, language = speech["text"], speech.get("language_code", "")
        if not text:
            raise HTTPException(422, "No speech was heard")

    result = {"text": text, "language": language, "entries": [], "fixes": [], "answer": None, "charts": [], "question": None, "error": None}
    try:
        await work_out(result, saved, recent)
    except HTTPException as error:
        result["error"] = error.detail  # the phone keeps the words, so they can try again without speaking
    return result


async def work_out(result: dict, saved: list[SavedSpend], recent: list[ChatLine]) -> None:
    """The harness decides everything: cards to confirm, an answer, charts, a question to the person, or a mix of them."""
    found = await run_agent(result["text"], saved, recent, result["language"])
    result.update({name: found[name] for name in ("entries", "fixes", "answer", "charts", "question")})
    if not any(result[name] for name in ("answer", "question", "entries", "fixes")):
        result["answer"] = "Here it is." if result["charts"] else "I could not work that out. Please say it another way."
