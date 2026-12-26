from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from app.harness.loop import run_harness
from app.harness.tools import Spend

router = APIRouter()

class NutritionRequest(BaseModel):
    spends: list[Spend] = Field(min_length=1,max_length=10)
    language: str = Field(default="English", max_length=20)

@router.post("/nutrition")
async def nutition(body: NutritionRequest):
    answer = await run_harness(body.spends,body.language)
    if not answer:
         raise HTTPException(502, "Could not work out an answer. Please try again.")

    return {"answer":answer}

