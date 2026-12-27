import re

from app.schemas.entry import Changes
from app.utils.numbers import number_words

PRICES = ("amount", "per_unit_cost", "add_amount")


def numbers_said(text: str) -> set[float]:
    return {float(n) for n in re.findall(r"\d+(?:\.\d+)?", text.replace(",", ""))}


def clean_changes(asked: Changes, text: str) -> dict:
    said = numbers_said(text)
    if number_words(text):
        said = set()  # the price may have been said in words, so we cannot check it
    changes = {}
    for field, value in asked.model_dump().items():
        if not value:
            continue
        # Drop a price the person never said
        if field in PRICES and said and abs(float(value)) not in said:
            continue
        changes[field] = value

    # "25 more" is added by our own code, so drop any total the model worked out
    if "add_amount" in changes:
        changes.pop("amount", None)
        changes.pop("per_unit_cost", None)
    if "add_quantity" in changes:
        changes.pop("quantity", None)
    return changes
