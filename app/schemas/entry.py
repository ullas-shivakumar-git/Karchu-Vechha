from datetime import date
from decimal import Decimal

from pydantic import BaseModel, field_validator, model_validator

CATEGORIES = [
    "Groceries", "Eating out", "Transport", "Bills", "Health",
    "Shopping", "Entertainment", "Education", "Other",
]

class Entry(BaseModel):
    item: str | None = None
    brand: str | None = None
    quantity: Decimal | None = None
    unit: str | None = None
    amount: Decimal | None = None
    per_unit_cost: Decimal | None = None
    price_note: str | None = None
    category: str | None = None
    date_posted: date | None = None
    description: str | None = None

    @field_validator("category", mode="before")
    @classmethod
    def keep_known_category(cls, value):
        return value if value in CATEGORIES else "Other"

    @field_validator("date_posted", mode="before")
    @classmethod
    def drop_bad_date(cls, value):
        try:
            return date.fromisoformat(value)
        except (TypeError, ValueError):
            return None

    @model_validator(mode="after")
    def fill_missing_price(self):
        if self.quantity:
            if self.amount is None and self.per_unit_cost is not None:
                self.amount = round(self.quantity * self.per_unit_cost,2)
            elif self.per_unit_cost is None and self.amount is not None:
                self.per_unit_cost = round(self.amount/self.quantity,2)
        return self
            
class EntryList(BaseModel):
    entries: list[Entry] 