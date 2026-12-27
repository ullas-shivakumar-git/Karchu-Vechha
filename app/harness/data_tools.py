"""The only way to the data. The model reads what the data means, asks for what it needs, and writes code that reads a copy of it."""
import json
import time
from datetime import date, timedelta
from typing import Literal

from pydantic import BaseModel, Field, ValidationError

from app.harness.food_facts import SUGAR_NOTE, WHO, same_foods
from app.harness.models import ToolError
from app.harness.sandbox import run_code
from app.schemas.entry import CATEGORIES, SavedSpend
from app.services.run_log import note

MOST_DAYS_MISSING = 7  # a first month with more missing days than this is not a full month
MOST_FOODS = 24
MOST_NOTES = 80  # the newest brands and notes that the model gets to see

# To add subscriptions or income later: write its meaning here, and load it in load_data.
MEANING = {
    "spends": """data["spends"]: what the person paid for. A list of dicts, oldest first, one for each purchase.
- number: the place of the purchase in their list
- item: what was bought
- amount: Decimal, the rupees paid for the purchase
- quantity: Decimal, how much was bought, counted in unit. None if they did not say.
- unit: such as kg, g, litre or packet. None for things that are counted.
- date: the day of the purchase, as a date. Compare it with date(2026, 11, 5), and not with text.
- category: one of the categories
- brand: the brand or the shop, or None
- note: other details they gave, or None""",
    "nutrition": """data["nutrition"]: what is in a food, from USDA. A dict from item to a dict, for the items named in "foods".
- usda_name: the name of the food at USDA
- in_100_g: the nutrients in 100 g, like {"Protein": {"value": Decimal, "unit": "g"}, "Energy": ..., "Sodium, Na": ..., "Total Sugars": ...}
- grams_in: the weight in grams of one measure, like {"1 cup": Decimal}
An item that USDA does not have is not in the dict.""",
    "who": """data["who"]: advice from the World Health Organization. A dict from sugar, salt, saturated fat and fibre
to a sentence with the daily amount for one adult.""",
}


class ReadData(BaseModel):
    """Read the data with Python that you write. It cannot change anything."""
    needs: list[Literal[tuple(MEANING)]] = Field(min_length=1, description="Only the data that the code reads.")
    foods: list[str] = Field([], description="For nutrition: the item names to look up.")
    code: str = Field(description="Python with def answer(data), which returns a dict.")


READ_SCHEMA = {"type": "function", "function": {"name": "read_data", "description": ReadData.__doc__, "parameters": ReadData.model_json_schema()}}


def about_spends(saved: list[SavedSpend]) -> str:
    """How long the list is, and which days it covers."""
    days = sorted(spend.date_posted for spend in saved if spend.date_posted)
    return f"Their list has {len(saved)} spends, from {days[0]} to {days[-1]}." if days else "Their list is empty."


def about_months(saved: list[SavedSpend]) -> str:
    """A month at the start or the end can have only a few days in the list. "Every month" must not count the first one as full."""
    days = sorted(spend.date_posted for spend in saved if spend.date_posted)
    if not days:
        return "Months in the list: none"
    first, last = date.fromisoformat(str(days[0])), date.fromisoformat(str(days[-1]))
    months, day = [], first.replace(day=1)
    while day <= last:
        months.append(day)
        day = (day + timedelta(days=32)).replace(day=1)
    named = [f"{month:%B %Y}" for month in months]
    if len(months) > 1 and first.day > MOST_DAYS_MISSING + 1:
        return f"Months in the list: {', '.join(named[1:])}. {named[0]} is not a full month, because the list starts on {first.day} {first:%B}. So do not count it for things like \"every month\"."
    return f"Months in the list: {', '.join(named)}"


def about_list(saved: list[SavedSpend]) -> str:
    """What the model gets to know about the list: names and dates, but no purchases."""
    names = sorted({spend.item for spend in saved if spend.item})
    notes = dict.fromkeys(note for spend in reversed(saved) for note in (spend.brand, spend.description) if note)
    return "\n".join([
        about_spends(saved),
        about_months(saved),
        f"Item names in the list: {json.dumps(names, ensure_ascii=False)}",
        f"Brands and notes in the list: {json.dumps(list(notes)[:MOST_NOTES], ensure_ascii=False)}",
        f"Categories: {', '.join(CATEGORIES)}",
    ])


async def load_data(needs: list[str], foods: list[str], saved: list[SavedSpend]) -> dict:
    """Only the data that the model asked for."""
    data = {}
    if "spends" in needs:
        rows = [{"number": number, "item": spend.item, "amount": spend.amount, "quantity": spend.quantity, "unit": spend.unit, "date": spend.date_posted,
                 "category": spend.category, "brand": spend.brand, "note": spend.description}
                for number, spend in enumerate(saved, start=1) if spend.date_posted and spend.amount is not None]
        data["spends"] = sorted(rows, key=lambda row: row["date"])
    if "who" in needs:
        data["who"] = {**WHO, "sugar": f"{WHO['sugar']}. {SUGAR_NOTE}"}
    if "nutrition" in needs:
        if not foods:
            raise ToolError('Name the items in "foods" to get nutrition.')
        found = await same_foods(list(dict.fromkeys(foods))[:MOST_FOODS])
        data["nutrition"] = {name: {
            "usda_name": food["name"],
            "in_100_g": food["nutrients"],
            "grams_in": {**food["measures"], **({"1 litre": food["grams_per_litre"]} if "grams_per_litre" in food else {})},
        } for name, food in found.items()}
    return data


async def read_data(args: ReadData, saved: list[SavedSpend], **limits) -> dict:
    start, gave = time.perf_counter(), None
    try:
        gave = await run_code(args.code, await load_data(args.needs, args.foods, saved), **limits)
        return gave
    except ToolError as error:
        gave = {"error": str(error)}
        raise
    finally:
        note("code", args, gave, time.perf_counter() - start)


async def run_read_data(arguments: str, saved: list[SavedSpend]) -> dict:
    try:
        return await read_data(ReadData.model_validate_json(arguments), saved)
    except ToolError as error:
        return {"error": str(error)}
    except ValidationError as error:
        problem = error.errors()[0]
        return {"error": f"The input was invalid. {'.'.join(map(str, problem['loc']))}: {problem['msg']}"}
