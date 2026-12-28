import re
from datetime import date
from decimal import Decimal

from pydantic import BaseModel, Field, field_validator, model_validator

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
        if value is None:
            return None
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
        # "20" is a price, not a note. "25-30" and "around 200" stay notes.
        if self.amount is None and self.per_unit_cost is None and re.fullmatch(r"\d+(\.\d+)?", self.price_note or ""):
            self.amount, self.price_note = Decimal(self.price_note), None
        if self.quantity:
            if self.amount is None and self.per_unit_cost is not None:
                self.amount = round(self.quantity * self.per_unit_cost,2)
            elif self.per_unit_cost is None and self.amount is not None:
                self.per_unit_cost = round(self.amount/self.quantity,2)
        return self
            
class SavedSpend(Entry):
    id: str

class Work(BaseModel):
    """What is behind an answer. The phone keeps it with the chat and sends it back, so that a follow-up can use it."""
    meaning: str = Field(max_length=1000)
    result: dict  # everything that the code gave, not cut
    plan: dict | None = None  # the plan, and what counted for it

class ChatLine(BaseModel):
    """One line of what happened just before, and the spend it was about."""
    text: str = Field(max_length=500)
    id: str | None = None
    kind: str = "change"  # or "question" for an answer, or "asked" when the app asked them something
    work: Work | None = None

class Changes(Entry):
    add_amount: Decimal | None = None  # rupees more, or less than zero for a refund
    add_quantity: Decimal | None = None
