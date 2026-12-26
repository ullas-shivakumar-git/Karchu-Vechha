from decimal import Decimal

from pydantic import BaseModel

class Entry(BaseModel):
    item: str | None = None
    brand: str | None = None
    amount: Decimal | None = None

class EntryList(BaseModel):
    entries: list[Entry] 