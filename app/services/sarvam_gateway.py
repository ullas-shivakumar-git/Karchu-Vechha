import asyncio
import base64
import os
import time
from datetime import timedelta, timezone

import httpx
from dotenv import load_dotenv
from fastapi import HTTPException

from app.services.run_log import note
from app.utils.utils import check_ai_response

load_dotenv()

SPEECH_URL = "https://api.sarvam.ai/speech-to-text"

VOICE_URL = "https://api.sarvam.ai/text-to-speech"

PRISM_URL = "https://api.sarvam.ai/v2/systemone"

CHAT_URL = "https://api.sarvam.ai/v2/chat/completions"

NAMES = {SPEECH_URL: "speech", VOICE_URL: "voice", PRISM_URL: "prism", CHAT_URL: "model"}

API_KEY = os.getenv("SARVAM_API_KEY")

INDIA_TIME = timezone(timedelta(hours=5, minutes=30))

TOO_BUSY = "Sarvam is busy right now."


def read_json(response: httpx.Response):
    try:
        return response.json()
    except ValueError:
        return {"status": response.status_code, "text": response.text[:500]}


async def call_sarvam(url: str, timeout: float, **request) -> httpx.Response:
    """Every call to Sarvam goes through here. It tries once more if Sarvam is busy, and never after a 402."""
    if not API_KEY:
        raise HTTPException(500, "SARVAM_API_KEY not set in environment variables")

    async with httpx.AsyncClient(timeout=timeout) as client:
        for attempt in range(2):
            start = time.perf_counter()
            try:
                response = await client.post(url, headers={"api-subscription-key": API_KEY}, **request)
            except httpx.TimeoutException:
                raise HTTPException(504, "Sarvam took too long to answer.")
            except httpx.RequestError:
                raise HTTPException(502, "I could not reach Sarvam. Check the internet.")

            sound = url == VOICE_URL and response.status_code == 200
            note(NAMES[url], request.get("json") or request.get("data"), "<sound>" if sound else read_json(response), time.perf_counter() - start)
            busy = response.status_code == 429 or response.status_code >= 500
            if not busy or attempt == 1:
                break
            print("Sarvam is busy, trying once more:", response.status_code)
            wait = response.headers.get("retry-after", "")
            await asyncio.sleep(min(int(wait), 8) if wait.isdigit() else 3)

    if busy:
        raise HTTPException(503, TOO_BUSY)
    if response.status_code == 402:
        raise HTTPException(402, "The Sarvam credits have run out.")
    check_ai_response(response)
    return response


async def chat(messages: list[dict], tools: list[dict], temperature: float = 0) -> tuple[dict,dict]:
    response = await call_sarvam(
        CHAT_URL,
        timeout=30.0,
        json={
            "model": "sarvam-105b",
            "messages": messages,
            **({"tools": tools, "tool_choice": "auto"} if tools else {}),
            "reasoning_effort": "none",
            "temperature": temperature,
            "max_tokens": 1600,  # at 800, longer code was cut in the middle
        },
    )
    result = response.json()
    return result["choices"][0]["message"], result.get("usage") or {}



async def ask_prism(state: dict, questions: dict[str, str]) -> dict[str, float]:
    """Ask Prism yes or no questions. It gives a chance from 0 to 1 for each, and writes no text."""
    response = await call_sarvam(
        PRISM_URL,
        timeout=10.0,
        json={
            "model": "sarvam-prism",
            "state": state,
            "questions": {name: {"type": "noul", "instructions": text} for name, text in questions.items()},
        },
    )
    return {name: answer["noul"] for name, answer in response.json()["answers"].items()}


async def speech_to_text(audio: bytes, content_type: str) -> str:
    """
    Convert speech in an audio file to text using the Sarvam Gateway API.

    Args:
        audio (bytes): The audio data.
        content_type (str): The content type of the audio data.
    
    Returns:
        dict: A dictionary containing the transcribed text and language.     
    """
    audio_type = content_type.split(";")[0]

    response = await call_sarvam(
        SPEECH_URL,
        timeout=30.0,
        files={"file": ("recording.webm", audio, audio_type)},
        data={
            "model": "saaras:v4",
            "mode": "codemix",
            "language_code": "unknown",
            },
    )

    result = response.json()

    return {
        "text": result["transcript"],
        "language_code": result.get("language_code", "unknown")
    }


# One Bulbul v4 voice for each language. A voice speaks only its own language.
VOICES = {
    "en-IN": "dev_en_conversational", "hi-IN": "amit_hi_conversational", "kn-IN": "darshan_kn_customer", "te-IN": "raviteja_te_narration",
    "ta-IN": "arun_ta_customer", "ml-IN": "sreejith_ml_customer", "mr-IN": "nilesh_mr_conversation", "bn-IN": "arnab_bn_conversation",
    "gu-IN": "bhavik_gu_conversation", "pa-IN": "anand_pa_customer", "od-IN": "manas_or_customer",
}


async def text_to_speech(text: str, language: str) -> bytes:
    """Say a short text aloud. Gives back an mp3. It costs about 0.2 paise for each letter."""
    if language not in VOICES:
        raise HTTPException(422, "There is no voice for this language.")
    response = await call_sarvam(
        VOICE_URL,
        timeout=20.0,
        json={"text": text, "language_code": language, "model": "bulbul:v4-flash", "speaker": VOICES[language], "output_audio_codec": "mp3", "enable_preprocessing": True},
    )
    return base64.b64decode(response.json()["audios"][0])
