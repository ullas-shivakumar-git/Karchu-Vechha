from typing import Literal

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from app.harness.bought import what_it_bought
from app.harness.judge import LANGUAGES
from app.harness.models import ToolError
from app.harness.tools import Spend
from app.services.run_log import logged

router = APIRouter()


class NutritionRequest(BaseModel):
    spends: list[Spend] = Field(min_length=1, max_length=10)
    language: Literal[tuple(LANGUAGES)] = "en-IN"  # like "kn-IN". Anything else is refused


@router.post("/nutrition")
@logged("nutrition")
async def nutrition(body: NutritionRequest):
    try:
        return await what_it_bought(body.spends, body.language)
    except ToolError as error:
        raise HTTPException(502, str(error))
