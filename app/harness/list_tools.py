"""Functions that change the list. One call is about one spend, and nothing is saved until the person confirms the card."""
import re
from dataclasses import dataclass, field

from pydantic import BaseModel, Field, ValidationError, model_validator

from app.harness.models import ToolError
from app.schemas.entry import CATEGORIES, Changes, Entry, SavedSpend
from app.services.fixes import PRICES, clean_changes, numbers_said
from app.utils.numbers import number_words

MOST_CHOICES = 10


@dataclass
class Cards:
    """The cards that the person will see."""
    text: str  # what the person said
    saved: list[SavedSpend]
    entries: list[Entry] = field(default_factory=list)
    fixes: list[dict] = field(default_factory=list)
    just_before: set[int] = field(default_factory=set)  # the spends they just talked about
    last: int = 0  # the newest of those
    question: str | None = None  # what the app asks the person, before it goes on

    def spend(self, number: int) -> SavedSpend:
        if not 1 <= number <= len(self.saved):
            raise ToolError(f"There is no spend with number {number}. Find it with read_data first.")
        return self.saved[number - 1]

    def changing(self) -> set[int]:
        ids = {one for fix in self.fixes for one in fix["ids"]}
        return {number for number, spend in enumerate(self.saved, start=1) if spend.id in ids}

    def add_fix(self, numbers: list[int], delete: bool, changes: dict) -> None:
        ids = [self.spend(number).id for number in dict.fromkeys(numbers)]
        if any(set(ids) & set(fix["ids"]) for fix in self.fixes):
            raise ToolError("There is already a card for that spend.")
        self.fixes.append({"ids": ids, "delete": delete, "changes": changes, "edit": not changes and not delete})


class NoNulls(BaseModel):
    """The model sometimes writes the word "null" for nothing."""
    @model_validator(mode="before")
    @classmethod
    def drop_nulls(cls, values):
        return {name: value for name, value in values.items() if value not in ("null", "None", "")} if isinstance(values, dict) else values


class AddInput(NoNulls):
    item: str = Field(min_length=1, description='A short English name for one, like "samosa" and not "2 samosas". The brand goes in brand.')
    amount: float | None = Field(None, description="The total rupees, only if they said one exact total.")
    per_unit_cost: float | None = Field(None, description='Rupees for one, only if they said "each", "per litre" or similar.')
    price_note: str | None = Field(None, description='Only for a price that is a range or not exact, like "25-30".')
    quantity: float | None = Field(None, description='How many or how much. For "2 samosas" it is 2, and the item is "samosa". Half is 0.5.')
    unit: str | None = Field(None, description="litre, kg, packet and so on. Leave it out for things you count.")
    brand: str | None = None
    category: str = Field(description=f"One of {', '.join(CATEGORIES)}. Groceries is food to cook or keep at home. Eating out is ready to eat.")
    date_posted: str | None = Field(None, description="YYYY-MM-DD, only if they said a day.")
    description: str | None = Field(None, description='Another useful detail they said, in a few English words, like "for the office party".')


class ChangeInput(NoNulls):
    number: int = Field(description='The "number" of the one spend, from read_data or from "Just before".')
    item: str | None = None
    amount: float | None = Field(None, description="The new total rupees.")
    per_unit_cost: float | None = Field(None, description='Only if they said "each" or "per kg".')
    add_amount: float | None = Field(None, description='Rupees more, for "25 more". Below zero for money that came back.')
    quantity: float | None = None
    add_quantity: float | None = Field(None, description='How many more, for "one more samosa".')
    unit: str | None = None
    brand: str | None = None
    category: str | None = None
    date_posted: str | None = Field(None, description="YYYY-MM-DD")
    description: str | None = Field(None, description="The whole new note.")


class DeleteInput(BaseModel):
    number: int = Field(description='The "number" of the one spend.')


class AskInput(ChangeInput):
    number: None = None
    numbers: list[int] = Field(min_length=2, description="The numbers of the spends that fit.")
    delete: bool = False
    question: str | None = Field(None, description='A short question in the language of the person, like "Which idli do you mean?". The app says it aloud.')


class AskPersonInput(BaseModel):
    question: str = Field(min_length=3, max_length=300, description="One short, exact question, in the language of the person.")


def changes_from(args: ChangeInput, cards: Cards) -> dict:
    found = args.model_dump(exclude={"number", "numbers", "delete", "question"}, exclude_none=True)
    changes = clean_changes(Changes(**found), cards.text)
    # Changes fills in amount from per_unit_cost, and "Other" for an unknown category, so keep only what was asked
    changes = {name: value for name, value in changes.items() if name in found}
    if not changes and not found:
        raise ToolError("You left out the change. Call it again with the same numbers and also what must change, like amount or delete.")
    if not changes:
        raise ToolError("No change is left. A price must be one that the person said. Give at least one field to change.")
    return changes


def add_spend(args: AddInput, cards: Cards) -> dict:
    """Add one new spend. For two things they bought, call it twice."""
    found = args.model_dump(exclude_none=True)
    said = set() if number_words(cards.text) else numbers_said(cards.text)
    for name in PRICES:
        if said and name in found and float(found[name]) not in said:
            raise ToolError(f"They never said the price {found[name]:g}. Copy it from what they said, or leave it out.")
    if args.quantity is None and re.match(r"\s*\d", args.description or args.item):
        raise ToolError("Put how many or how much in quantity, and not in description or item.")
    new = Entry(**found)
    if any((one.item, one.amount, one.quantity) == (new.item, new.amount, new.quantity) for one in cards.entries):
        raise ToolError(f"There is already a card for {args.item} with this price. If all is done, reply DONE.")
    cards.entries.append(new)
    return {"done": f"The card for {args.item} is ready."}


def change_spend(args: ChangeInput, cards: Cards) -> dict:
    """Change one spend that is already in the list. Give only the fields to change."""
    spend = cards.spend(args.number)
    cards.add_fix([args.number], False, changes_from(args, cards))
    return {"done": f"The card to change {spend.item} (number {args.number}) is ready."}


def delete_spend(args: DeleteInput, cards: Cards) -> dict:
    """Remove one spend from the list."""
    spend = cards.spend(args.number)
    cards.add_fix([args.number], True, {})
    return {"done": f"The card to delete {spend.item} (number {args.number}) is ready."}


def ask_which(args: AskInput, cards: Cards) -> dict:
    """More than one spend fits and it is not clear which one they mean. The person picks one of them on the screen.
    Give the change they want, or delete true."""
    cards.add_fix(args.numbers[:MOST_CHOICES], args.delete, {} if args.delete else changes_from(args, cards))
    cards.fixes[-1]["question"] = args.question
    return {"done": "They can choose on the screen now."}


def ask_person(args: AskPersonInput, cards: Cards) -> dict:
    """Ask the person something when you cannot know what they mean, like which expense "he" is about, and wait for the reply.
    The app says it aloud. Asking is better than guessing, but never ask what they already said or what a function can find."""
    cards.question = args.question.strip()
    return {"done": "The app is asking them now."}


LIST_TOOLS = {
    "add_spend": (add_spend, AddInput),
    "change_spend": (change_spend, ChangeInput),
    "delete_spend": (delete_spend, DeleteInput),
    "ask_which": (ask_which, AskInput),
    "ask_person": (ask_person, AskPersonInput),
}

LIST_SCHEMAS = [
    {"type": "function", "function": {"name": name, "description": function.__doc__, "parameters": shape.model_json_schema()}}
    for name, (function, shape) in LIST_TOOLS.items()
]


def run_list_tool(name: str, arguments: str, cards: Cards) -> dict:
    function, shape = LIST_TOOLS[name]
    try:
        return function(shape.model_validate_json(arguments), cards)
    except ToolError as error:
        return {"error": str(error)}
    except ValidationError as error:
        problem = error.errors()[0]
        return {"error": f"The input was invalid. {'.'.join(map(str, problem['loc']))}: {problem['msg']}"}
