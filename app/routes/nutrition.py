from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from app.harness.loop import run_harness
from app.harness.tools import Spend
from app.prompts import fixed_sentence
from app.services.run_log import logged

CODES = {"English": "en-IN", "Kannada": "kn-IN", "Hindi": "hi-IN"}

router = APIRouter()

class NutritionRequest(BaseModel):
    spends: list[Spend] = Field(min_length=1,max_length=10)
    language: str = Field(default="English", max_length=20)

@router.post("/nutrition")
@logged("nutrition")
async def nutition(body: NutritionRequest):
    answer = await run_harness(body.spends,body.language)
    if not answer:
         raise HTTPException(502, "Could not work out an answer. Please try again.")

    return {"answer": f"{answer} {fixed_sentence('approximate', CODES.get(body.language, 'en-IN'))}"}

