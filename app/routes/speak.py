from fastapi import APIRouter, Response
from pydantic import BaseModel, Field

from app.services.run_log import logged
from app.services.sarvam_gateway import text_to_speech

router = APIRouter()


class SpeakRequest(BaseModel):
    text: str = Field(min_length=1, max_length=400)
    language: str = Field(max_length=10)


@router.post("/speak")
@logged("speak")
async def speak(body: SpeakRequest):
    """The question that the app asks, as sound. The phone keeps the sound, and the server keeps nothing."""
    return Response(await text_to_speech(body.text, body.language), media_type="audio/mpeg")
