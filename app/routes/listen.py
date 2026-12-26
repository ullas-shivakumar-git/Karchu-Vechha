from fastapi import APIRouter, HTTPException, UploadFile
from app.services.sarvam_gateway import speech_to_text , find_entries

router = APIRouter()

@router.post("/listen")
async def listen(file: UploadFile):
    audio_data = await file.read()
    if not audio_data:
        raise HTTPException(status_code=400, detail="No audio data received")

    speech_text = await speech_to_text(audio_data, file.content_type)
    if not speech_text["text"]:
        raise HTTPException(422,"No speech was heard")

    found = await find_entries(speech_text["text"])

    return {"text":speech_text["text"], "entries":found.entries}
