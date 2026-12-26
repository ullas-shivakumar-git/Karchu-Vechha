import os

import httpx
from dotenv import load_dotenv
from fastapi import HTTPException
from pydantic import ValidationError

from app.schemas.entry import EntryList
from app.utils.utils import check_ai_response



load_dotenv()

SPEECH_URL = "https://api.sarvam.ai/speech-to-text"

CHAT_URL = "https://api.sarvam.ai/v2/chat/completions"

API_KEY = os.getenv("SARVAM_API_KEY")


ENTRY_PROMPT = """You find purchases in what a person in India said.
The speech may be in any Indian language, English, or a mix.
Reply with only JSON in this shape:
{"entries": [{"item": "milk", "brand": "Nandini", "amount": 54}]}

Rules:
- One entry for each thing bought. If nothing was bought, entries is [].
- item: a short English name.
- brand: in English letters, or null if not said.
- amount: rupees as a number, or null if not said. Never guess.
- If the person corrects themselves, use only the final amount."""

async def find_entries(text: str) -> EntryList:
    if not API_KEY:
        raise HTTPException(500,"SARVAM_API_KEY not set in environment variables")

    try:
        async with httpx.AsyncClient(timeout=30.0) as client:
            response = await client.post(
                CHAT_URL,
                headers={ "api-subscription-key": API_KEY },
                json= {
                    "model": "sarvam-105b",
                    "messages": [
                        {"role":"system","content":ENTRY_PROMPT},
                        {"role":"user", "content":text}
                    ],
                    "reasoning_effort": "none",
                    "temperature":0,
                    "max_tokens": 800,
                },
            )
    except httpx.RequestError:
        raise HTTPException(502, f"Error occurred while making request to Sarvam API")

    check_ai_response(response)
    result = response.json()

    print("Tokens Used:" , result.get("usage"))

    content =  result["choices"][0]["message"]["content"] or ""
    start,end = content.find("{"), content.rfind("}")
    try:
        return EntryList.model_validate_json(content[start:end+1])
    except ValidationError as error:
        print("Could not read the answer:", error.errors()[0]["msg"])
        raise HTTPException(502, "Sarvam gave an answer we couldn't read")


async def speech_to_text(audio: bytes, content_type: str) -> str:
    """
    Convert speech in an audio file to text using the Sarvam Gateway API.

    Args:
        audio (bytes): The audio data.
        content_type (str): The content type of the audio data.
    
    Returns:
        dict: A dictionary containing the transcribed text and language.     
    """
    if not API_KEY:
        raise HTTPException(500, "SARVAM_API_KEY not set in environment variables")

    audio_type = content_type.split(";")[0]

    try:
        async with httpx.AsyncClient(timeout=30.0) as client:
            response = await client.post(
                SPEECH_URL,
                headers={ "api-subscription-key": API_KEY },
                files={"file": ("recording.webm", audio, audio_type)},
                data={
                    "model": "saaras:v4",
                    "mode": "codemix",
                    "language_code": "unknown",
                    },
            )


    except httpx.RequestError:
        raise HTTPException(502, f"Error occurred while making request to Sarvam API")

    check_ai_response(response)

    result = response.json()

    return {
        "text": result["transcript"],
        "language_code": result.get("language_code", "unknown")
    }