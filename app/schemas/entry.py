from decimal import Decimal

from pydantic import BaseModel, model_validator

class Entry(BaseModel):
    item: str | None = None
    brand: str | None = None
    quantity: Decimal | None = None
    unit: str | None = None
    amount: Decimal | None = None
    per_unit_cost: Decimal | None = None
    price_note: str | None = None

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