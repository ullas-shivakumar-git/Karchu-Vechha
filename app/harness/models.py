from datetime import date
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, field_validator


class ToolError(Exception):
    """A problem the model should hear about"""


class Spend(BaseModel):
    model_config = ConfigDict(coerce_numbers_to_str=True)  # accept 3 as well as "3"

    item: str | None = None
    quantity: str | None = None
    unit: str | None = None
    amount: Decimal | None = None
    brand: str | None = None
    category: str | None = None
    description: str | None = None
    date_posted: date | None = None

    @field_validator("quantity", "unit", "amount", "date_posted", mode="before")
    @classmethod
    def empty_to_none(cls, value):
        return None if value == "" else value
