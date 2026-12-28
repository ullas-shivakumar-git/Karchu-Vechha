import re

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from app.harness.loop import run_harness
from app.harness.tools import Spend
from app.prompts import fixed_sentence
from app.services.run_log import logged

router = APIRouter()


class SummaryRequest(BaseModel):
    spend: Spend
    language: str = Field(default="English", max_length=20)


@router.post("/summary")
@logged("summary")
async def summary(body: SummaryRequest):
    answer = await run_harness([body.spend], body.language, prompt="summary")
    if not answer:
        raise HTTPException(502, "Could not write a summary. Please try again.")
    if re.search(r"protein|kcal", answer, re.I):  # a summary of petrol has no nutrition in it
        answer += f" {fixed_sentence('approximate', 'en-IN')}"
    return {"summary": answer}
