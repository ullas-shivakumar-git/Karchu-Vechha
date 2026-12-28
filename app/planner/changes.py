"""Changes to the list. The model writes all the steps in one form, code finds the spends, and Prism checks what each step really does.

Nothing changes here. Every step becomes a card, and the person confirms it.
"""
import asyncio
import json
import re
from datetime import date
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, Field, ValidationError, model_validator

from app.harness.judge import fill_in, nothing
from app.harness.models import ToolError
from app.planner.cards import key_of, things_in
from app.planner.forms import form_tool, forms_in
from app.planner.operations import MOST_AT_ONCE, clash, has, match, not_logical, same_twice, separates
from app.planner.pick import pick
from app.planner.records import SPEND
from app.planner.said import compare, could_be, parts
from app.planner.work_out import same_name
from app.prompts import fixed_sentence, load_prompt
from app.schemas.entry import CATEGORIES, Changes, Entry, SavedSpend
from app.services.fixes import PRICES, clean_changes, numbers_said
from app.services.progress import tell
from app.services.sarvam_gateway import ask_prism, chat
from app.utils.numbers import number_words

MAX_RETRIES = 3
MOST_CHOICES = 10  # on a "which one" card
MEANS_IT = 0.5  # Prism: this saved thing is what they mean
ORDER = {
    "tells": "Does the message give a new purchase, or an order to add, change or delete an expense?",
    "for_list": "After message, should a purchase be added to the saved list, or a saved one be changed or removed? The total or the content of an earlier answer is not the saved list.",
}
ALSO_ASKS = "Is there a question in message that needs an answer with facts about their spends?"  # yes 0.96 or more, no 0.40 or less


class Purchase(BaseModel):
    @model_validator(mode="before")
    @classmethod
    def drop_nulls(cls, values):
        return {key: value for key, value in values.items() if value not in (None, "", "null", "None", "none")} if isinstance(values, dict) else values


class Old(Purchase):
    """Which saved purchases, as they are in the list now."""
    which: str = Field("", description='What they are, in a few English words, like "movie ticket" or "kebab and kushka".')
    numbers: list[int] = Field([], description="Only if the chat history shows them, like (number 12).")
    day: date | None = Field(None, description="Only if they named the day of the saved purchase.")
    price: Decimal | None = Field(None, description="Only if they said the price that it has now.")
    brand: str | None = Field(None, description="Only if they named the brand or shop of the saved purchase.")
    every: bool = Field(False, description='True only if they mean all that fit, like "all my coffees" or "both".')
    last: bool = Field(False, description='True only if they mean the newest one, like "the last coffee".')


class New(Purchase):
    """The new purchase, or only the values that change."""
    item: str | None = Field(None, description='A short English name for one, like "samosa" and not "2 samosas".')
    amount: Decimal | None = Field(None, description="The total rupees, only if they said it.")
    per_unit_cost: Decimal | None = Field(None, description='Rupees for one, only if they said "each", "per kg" or similar.')
    add_amount: Decimal | None = Field(None, description='Only for change: rupees more, for "25 more". Below zero for money that came back.')
    price_note: str | None = Field(None, description='Only for a price that is not exact, like "25-30".')
    quantity: Decimal | None = Field(None, description='How many or how much. "2 samosas" is 2. Half is 0.5.')
    add_quantity: Decimal | None = Field(None, description='Only for change: how many more, for "one more samosa".')
    unit: str | None = Field(None, description="litre, kg, packet and so on. Leave it out for things you count.")
    brand: str | None = Field(None, description="Only if they said it.")
    category: str | None = Field(None, description=f"For add and join, one of {', '.join(CATEGORIES)}. Groceries is food to cook or keep at home. Eating out is a meal, snack or drink that is ready to eat, also lunch. For change, only if they ask for it.")
    date_posted: date | None = Field(None, description="The day of the purchase, only if they said one, also today.")
    description: str | None = Field(None, description="Another detail that they said, in a few English words.")

    def values(self) -> dict:
        return {name: str(value) if name == "date_posted" else value for name, value in self if value is not None}


class Step(BaseModel):
    do: Literal["add", "change", "delete", "join"]
    old: Old | None = None
    new: New | None = None

    @model_validator(mode="after")
    def has_what_it_needs(self):
        if self.do != "add" and not (self.old and (self.old.which or self.old.numbers)):
            raise ValueError(f"{self.do} needs old, with which or numbers")
        return self


class Steps(BaseModel):
    """All the steps for the list."""
    steps: list[Step] = Field(min_length=1, max_length=20)
    ask: str = Field("", description="A short question to the person, in their language, for when it is not clear which purchase they mean.")


class ChangeList(BaseModel):
    """They tell about something they paid for, or want a purchase in their list to be different, gone, or joined with another one."""
    what: str = Field(description="In English: what they want to have done in the list.")
    question: str = Field("", description="If the message also asks something about their spends: that question in full, in English. If not, leave it empty.")


class Done(BaseModel):
    """What one step will really do. The checks read the words, and the phone gets the rest."""
    words: str
    entries: list[Entry] = []
    fixes: list[dict] = []


REVIEW = "Code tried your steps:\n$does\n\nThis is not right yet:\n$problem\n\nThe person says: $message\nCall Steps again with all the steps, also the ones that were right."


def shown(spend: Entry) -> str:
    """kebab ₹70 of 2026-12-28"""
    return " ".join(part for part in (spend.item or "a purchase", f"₹{spend.amount:f}" if spend.amount is not None else "with no price", f"of {spend.date_posted}" if spend.date_posted else "") if part)


def new_words(entry: Entry) -> str:
    more = [f"{name} {value}" for name, value in (("quantity", " ".join(str(part) for part in (entry.quantity, entry.unit) if part)), ("brand", entry.brand), ("day", entry.date_posted), ("note:", entry.description), ("price", entry.price_note)) if value]
    return ", ".join([f"{entry.item} for ₹{entry.amount:f}" if entry.amount is not None else f"{entry.item}, with no price", *more])


def whole_joins(steps: list[Step]) -> list[Step]:
    """The model sometimes writes one join as two halves, each with one purchase. The same new name means the same join."""
    whole = []
    for step in steps:
        first = next((one for one in whole if one.do == step.do == "join" and one.new.item and one.new.item == step.new.item), None)
        if first:
            first.old = first.old.model_copy(update={"which": " and ".join(filter(None, (first.old.which, step.old.which))), "numbers": first.old.numbers + step.old.numbers if first.old.numbers and step.old.numbers else []})
        else:
            whole.append(step.model_copy())
    return whole


class NotAChange(Exception):
    """It was a remark on an earlier answer, and not an order for the list."""


class Tried(BaseModel):
    """What code made of one step: ready cards, or why it is stuck."""
    done: Done | None = None
    stuck: str = ""  # "several", "none" or "too few"
    numbers: list[int] = []  # the saved spends that it means, or the nearest ones
    problem: str = ""


class Builder:
    """Turns the steps into cards for this list."""

    def __init__(self, saved: list[SavedSpend], cards: dict[str, str], said: str, in_chat: set[int]):
        self.saved, self.cards, self.said, self.in_chat = saved, cards, said, set(in_chat)

    async def named(self, old: Old) -> list[int]:
        """The numbers of the saved spends with this name, the newest first. Prism picks only if no item has exactly that name."""
        if old.numbers:
            wrong = [number for number in old.numbers if number not in self.in_chat]
            if wrong:
                raise ToolError(f"The chat history does not show number {wrong}. Leave numbers out, and say in which what it is.")
            return list(dict.fromkeys(old.numbers))
        items = {same_name(spend.item) for spend in self.saved if spend.item}
        whole = same_name(old.which)
        names = {whole} if whole in items else {same_name(name) for name in re.split(r",| and ", old.which) if name.strip()}
        if names <= items:
            fit = [number for number, spend in enumerate(self.saved, start=1) if same_name(spend.item) in names]
        else:
            keys = things_in(self.saved)
            scores = await pick(old.which, keys, self.cards) if keys else {}
            unknown = lambda key: key not in self.cards and same_name(key.split(" | ")[0]) in whole  # Prism does not know what this is
            fit = [number for number, spend in enumerate(self.saved, start=1) if spend.item and (scores[key_of(spend)] >= MEANS_IT or unknown(key_of(spend)))]
        return sorted(fit, key=lambda number: (str(self.saved[number - 1].date_posted), number), reverse=True)

    def one(self, number: int) -> SavedSpend:
        return self.saved[number - 1]

    def check_prices(self, new: New) -> None:
        """No amount in the speech means no amount in the app."""
        said = numbers_said(self.said)
        # A price in words, like "fifty", cannot be compared. In other scripts we cannot see the words, and then Prism decides
        if number_words(self.said) or not said and not self.said.isascii():
            return
        for name in PRICES:
            value = getattr(new, name)
            if value is not None and abs(float(value)) not in said:
                raise ToolError(f"They never said the price {value:f}. Copy it from what they said, or leave it out.")

    def add(self, new: New) -> Done:
        entry = Entry.model_validate(new.values())
        return Done(words=f"Add {new_words(entry)}", entries=[entry])

    def change(self, new: New, old: Old, numbers: list[int]) -> Done:
        asked = new.values()
        # Changes fills in amount from per_unit_cost, so keep only what was asked
        changes = {name: value for name, value in clean_changes(Changes(**asked), self.said).items() if name in asked}
        if len(numbers) == 1 or old.numbers or old.every:  # the model likes to repeat the values that stay
            changes = {name: value for name, value in changes.items() if any(getattr(self.one(number), name, None) != value for number in numbers)}
        if not changes:
            raise ToolError("new has nothing that is different from the saved purchase. Put the new value in new.")
        to = ", ".join(f"add ₹{value} to the price" if name == "add_amount" else f"make the {name.replace('_', ' ').replace(' posted', '')} {'₹' if name == 'amount' else ''}{value}" for name, value in changes.items())
        return self.cards_for(numbers, "In the saved", f", {to}", {"delete": False, "changes": changes})

    def delete(self, new: New | None, old: Old, numbers: list[int]) -> Done:
        return self.cards_for(numbers, "Remove the saved", "", {"delete": True, "changes": {}})

    def cards_for(self, numbers: list[int], before: str, after: str, fix: dict) -> Done:
        """One card for each."""
        if len(numbers) > MOST_AT_ONCE:
            raise ToolError(f"{len(numbers)} purchases fit. That is too many at once.")
        return Done(words=f"{before} {' and '.join(shown(self.one(number)) for number in numbers)}{after}",
                    fixes=[{"ids": [self.one(number).id], "edit": False, **fix} for number in numbers])

    def join(self, new: New, old: Old, numbers: list[int]) -> Done:
        """Code adds the prices up. What is the same in all of them stays."""
        if len(numbers) > MOST_AT_ONCE:
            raise ToolError(f"{len(numbers)} purchases fit. That is too many to join.")
        some = [self.one(number) for number in sorted(numbers)]
        same = {name: getattr(some[0], name) for name in ("category", "brand") if len({getattr(one, name) for one in some}) == 1}
        days = [str(one.date_posted) for one in some if one.date_posted]
        total = sum((one.amount for one in some), Decimal(0)) if all(one.amount is not None for one in some) else None
        said = {name: value for name, value in new.values().items() if name not in ("add_amount", "add_quantity")}
        entry = Entry.model_validate({"description": ", ".join(dict.fromkeys(one.item for one in some if one.item)), "date_posted": max(days, default=None), **said, **same, "amount": total})
        return Done(words=f"Make one purchase named {entry.item} out of these saved ones: {', '.join(map(shown, some))}",
                    entries=[entry], fixes=[{"ids": [one.id], "delete": True, "changes": {}, "edit": False} for one in some])

    async def attempt(self, step: Step) -> Tried:
        """Do what the step says. If code cannot, say why."""
        try:
            if problem := not_logical(step.do, step.old, step.new, SPEND):
                raise ToolError(problem)
            if step.new and step.do != "join":  # code adds up the prices of a join
                self.check_prices(step.new)
            if step.do == "add":
                return Tried(done=self.add(step.new))
            found = match(step.do, step.old, await self.named(step.old), self.saved, SPEND)
            if found.stuck:
                return Tried(stuck=found.stuck, numbers=found.numbers)
            return Tried(done=getattr(self, step.do)(step.new, step.old, found.numbers), numbers=found.numbers)
        except (ToolError, ValidationError) as error:
            return Tried(problem=str(error)[:500])

    def as_new(self, step: Step) -> Entry | None:
        """A price for something can also be a new purchase. Not if they said the old price, because then it is a correction."""
        if step.do != "change" or step.old.price is not None or not (step.new.amount or step.new.per_unit_cost):
            return None
        values = {name: value for name, value in step.new.values().items() if name not in ("add_amount", "add_quantity")}
        return Entry.model_validate({"item": step.old.which, **values}) if values.get("item") or step.old.which else None

    def says(self, step: Step, tried: Tried) -> str:
        """One line for the model: what code made of its step."""
        if tried.done:
            return tried.done.words
        line = json.dumps(step.model_dump(mode="json", exclude_none=True, exclude_defaults=True), ensure_ascii=False)
        some = "; ".join(shown(self.one(number)) for number in tried.numbers[:5]) + (" ..." if len(tried.numbers) > 5 else "")
        if tried.stuck == "several":
            return f"{line}: {len(tried.numbers)} saved purchases fit, and code cannot tell which one: {some}"
        if tried.stuck == "too few":
            return f"{line}: only one saved purchase fits, so there is nothing to join: {some}"
        if tried.stuck == "none":
            return f"{line}: no saved purchase fits." + (f" The nearest ones are: {some}" if some else "")
        return f"{line}: {tried.problem}"


def together(done: list[Done]) -> tuple[list[Entry], list[dict]]:
    """All the cards. Two changes to the same spend become one card."""
    entries, fixes = [entry for one in done for entry in one.entries], []
    for fix in (fix for one in done for fix in one.fixes):
        same = next((old for old in fixes if old["ids"] and old["ids"] == fix["ids"]), None)
        if not same:
            fixes.append({**fix, "changes": dict(fix["changes"])})
        elif fix["delete"] or same["delete"]:
            same.update(delete=True, changes={})
        else:
            same["changes"] |= fix["changes"]
    return entries, fixes


async def fill_categories(entries: list[Entry], saved: list[SavedSpend]) -> None:
    """The model leaves the category out sometimes. The same item in their list knows it, and else Prism picks one."""
    before = {spend.item.lower(): spend.category for spend in saved if spend.item and spend.category}
    for entry in entries:
        if entry.category is None and entry.item:
            entry.category = before.get(entry.item.lower())
    left = [entry for entry in entries if entry.category is None and entry.item]
    names = {f"c{i}_{j}": (entry, category) for i, entry in enumerate(left) for j, category in enumerate(CATEGORIES[:-1])}
    if names:
        chances = await ask_prism({f"bought_{i}": f"{entry.item} {entry.description or ''}".strip() for i, entry in enumerate(left)},
                                  {name: f"Does bought_{name[1:].split('_')[0]} belong in the category {category}?" + (" That is a meal, snack or drink that is ready to eat." if category == "Eating out" else " That is food to cook or keep at home." if category == "Groceries" else "") for name, (_, category) in names.items()})
        for i, entry in enumerate(left):
            top = max((name for name in names if name.startswith(f"c{i}_")), key=chances.get)
            entry.category = names[top][1] if chances[top] >= 0.5 else "Other"
    for entry in entries:
        entry.category = entry.category or "Other"


def unused_numbers(message: str, question: str, steps: list[Step], tried: list[Tried]) -> set[float]:
    done = [one.done for one in tried if one.done]
    used = json.dumps([one.model_dump(mode="json") for one in (*steps, *done)], default=str, ensure_ascii=False)  # if not, ₹80 becomes \\u20b980
    counts = {float(sum(len(one.fixes) for one in done)), float(sum(len(one.entries) for one in done)), *(float(len(one.numbers)) for one in tried)}  # "the last 2 cards" is not a price
    # A date in the form is 2026-12-14, and they said 14
    return numbers_said(message) - numbers_said(re.sub(r"(\d{4})-(\d\d)-(\d\d)", r"\1 \2 \3", used)) - numbers_said(question) - counts


async def write_steps(messages: list[dict], temperature: float) -> tuple[Steps | None, str]:
    """The model fills in the form. If it cannot be read, also what is wrong with it."""
    message, _ = await chat(messages, [form_tool(Steps)], temperature)
    found, problem = forms_in(message, Steps)
    return (found[0], "") if found else (None, f"{problem}\nCall Steps again.")


def left_out(steps: list[Step], tried: list[Tried], about: set[str], saved: list[SavedSpend]) -> list[str]:
    """What the message talks about and no step uses. If code already knows which one to delete, the rest does not matter."""
    problems = []
    new_values = any(step.do in ("add", "change") for step in steps)
    stuck = [one for one in tried if one.stuck]
    for one in SPEND.fields:
        used = any(field == one for step in steps for *_, field in parts(step, SPEND))
        helps = any(here.stuck != "several" or separates(one.name, here.numbers, saved) for here in stuck)
        if one.left_out and one.name in about and not used and (new_values or helps):
            problems.append(f"The message says something about {one.about}, but no step uses it. " + (f"{one.old} in old is for the saved purchase, and {one.name} in new is for the new value." if one.old else f"It is {one.name} in new."))
    if "every" in about and any(one.stuck == "several" for one in stuck) and not any(step.old and step.old.every for step in steps):
        problems.append("The message seems to mean more than one. If so, set every to true.")
    if "delete" in about and not any(step.do in ("delete", "join") for step in steps):
        problems.append("The message asks to remove something, but no step does that.")
    if "join" in about and not any(step.do == "join" for step in steps):
        problems.append("The message asks to make several saved purchases into one. That is one join step, without delete and add. Code adds up the prices.")
    return problems


def without(step: Step, wrong: list[tuple[str, str]]) -> Step:
    """The step without the values that nobody said."""
    parts_of = {part: {name: None for where, name in wrong if where == part and name not in ("which", SPEND.name)} for part in ("old", "new")}
    return step.model_copy(update={part: getattr(step, part).model_copy(update=names) for part, names in parts_of.items() if names})


def is_in(text: str, language: str) -> bool:
    """The model sometimes asks in English when the person speaks Kannada."""
    return bool(text) and text.isascii() == (language == "en-IN" or not language)


async def finish(builder: Builder, step: Step, tried: Tried, ask: str, message: str, history: list[str], today: str, language: str, about: set[str]) -> tuple[Done | None, str]:
    """Code always ends it: a card, options to pick from, or a question."""
    maybe_new = step.do == "add" and "add" not in about and any(same_name(spend.item) == same_name(step.new.item) for spend in builder.saved)
    if maybe_new and tried.done:  # "The gym fee was 1250" can be a new one or a saved one, so the person picks
        change = Step(do="change", old=Old(which=step.new.item), new=step.new.model_copy(update={"item": None, "category": None}))
        found = await builder.attempt(change)
        if found.numbers and has(change.new) and builder.as_new(change):
            step, tried = change, Tried(stuck="several", numbers=found.numbers)
    if tried.done:
        return tried.done, ""
    entry = builder.as_new(step) if tried.stuck in ("several", "none") else None
    if tried.stuck not in ("several", "none") or step.do == "join":
        return None, ""
    if not tried.numbers:
        if entry:
            return Done(words="", fixes=[{"ids": [], "delete": False, "changes": {}, "edit": False, "missing": True, "entry": entry}]), ""
        return None, fixed_sentence("not_in_list", language)
    some = tried.numbers[:MOST_CHOICES]
    if tried.stuck == "several":  # one more look, before the person sees them
        tell("Looking for the right one", f"{len(some)} can be it")
        day = lambda one: f", bought on {one.date_posted:%A} {one.date_posted}" if one.date_posted else ""
        more = lambda one: "".join(f", {part}" for part in (one.brand, one.description) if part)
        some = await could_be(message, history, today, {number: f"{builder.one(number).item}{more(builder.one(number))}{day(builder.one(number))}" for number in some},
                              {number: f"{builder.one(number).item} {number if about & set(SPEND.identify().values()) else ''}" for number in some})
    try:
        cards = getattr(builder, step.do)(step.new, step.old, some)
    except ToolError:  # it has that value already
        return None, ""
    if len(some) == 1 and tried.stuck == "several" and not entry:
        return cards, ""
    question = ask if is_in(ask, language) and tried.stuck == "several" else fixed_sentence("none_fits" if tried.stuck == "none" else "which_delete" if step.do == "delete" else "which_change", language)
    fix = {**cards.fixes[0], "ids": [one["ids"][0] for one in cards.fixes], "question": question, "new_entry": entry}
    return Done(words="", fixes=[fix]), ""


async def is_order(message: str, history: list[str]) -> bool:
    """After an answer, a remark on a total can look like an order, so it needs a yes on both questions."""
    chances = await ask_prism({"chat_history": history or ["nothing"], "message": message}, ORDER)
    return min(chances.values()) >= 0.5


async def change_list(asks: ChangeList, text: str, message: str, said: str, chat_lines: list[str], history: list[str], in_chat: set[int], saved: list[SavedSpend],
                      cards: dict[str, str], today: str, speaks: str, language: str, known: set[float], may_ask: bool, after_answer: bool) -> dict:
    """Cards for all the steps. text is what they say now, message also has what it is a reply to, and said also what they said before.
    The model writes the steps, and code tries them. If code is stuck or something does not fit with the message, the model hears exactly what, at most MAX_RETRIES times.
    The model sees the names in the list here, but no brands and notes, because it copied those into new purchases."""
    if after_answer and not await is_order(message, history):
        raise NotAChange
    names = ", ".join(sorted({spend.item for spend in saved if spend.item})) or "nothing"
    messages = [
        {"role": "system", "content": load_prompt("plan_change", today=today)},
        {"role": "user", "content": "\n".join([f"Item names in the list: {names}", "Chat history:", *([f"- {line}" for line in chat_lines] or ["- nothing"]), "", f"The person says, in {speaks}: {message}", "Call Steps."])},
    ]
    # A day in a question is not a day of the purchase. But the model makes up questions, and then its own words are not what they said
    also_asks = asks.question and (await ask_prism({"message": text}, {"asks": ALSO_ASKS}))["asks"] >= 0.6
    order = asks.what if also_asks else message
    builder = Builder(saved, cards, said, in_chat)
    best, last, ask = None, None, ""
    for number in range(1 + MAX_RETRIES):
        writing = "That was not right yet, so I try again" if number else "Writing the steps"
        tell(writing)
        form, problem = await write_steps(messages, 0.5 if number else 0)  # at 0, it writes the same again
        if not form:
            messages = [*messages, {"role": "user", "content": problem}]
            continue
        if form.ask and not fill_in(form.ask, [], known)[1]:
            ask = form.ask
        steps = whole_joins(form.steps)
        for step in steps:
            if step.do == "change" and step.new and (twice := same_twice(step.old, step.new, SPEND)):
                step.old = step.old.model_copy(update=twice)
        if last == (last := [step.model_dump() for step in steps]):
            break  # the same steps give the same result
        tell("Comparing the steps with your words")
        (wrong, about), *tried = await asyncio.gather(compare(order, numbers_said(message), history, today, steps, SPEND), *[builder.attempt(step) for step in steps])
        tell(writing, "; ".join(one.done.words if one.done else f"{len(one.numbers)} purchases fit" if one.stuck == "several" else "nothing fits exactly" for one in tried))
        if also_asks:  # then Prism read the words of the model, "Add a new auto", and gave 0.42
            about.add("add")
        problems = [f"Step {i}: {one.problem}" for i, one in enumerate(tried, start=1) if one.problem]
        problems += [f"Step {i + 1}: {reason}" for i, _, _, reason in wrong]
        problems += [f"Step {i}: the message does not ask to remove anything." for i, step in enumerate(steps, start=1) if step.do == "delete" and "delete" not in about]
        problems += filter(None, [clash([(step.do, one.numbers) for step, one in zip(steps, tried) if one.done])])
        problems += left_out(steps, tried, about, saved)
        unused = unused_numbers(message, asks.question, steps, tried)
        if unused and (any(one.stuck for one in tried) or any(step.do in ("add", "change") for step in steps)):
            problems.append(f"No step uses {', '.join(f'{n:g}' for n in sorted(unused))} from the message.")
        rank = (-len(problems), sum(one.done is not None for one in tried))
        if best is None or rank > best[0]:
            best = (rank, steps, tried, wrong, unused, about)
        if not problems:
            break
        review = REVIEW
        for name, value in {"$does": "\n".join(f"{i}. {builder.says(step, one)}" for i, (step, one) in enumerate(zip(steps, tried), start=1)), "$problem": "\n".join(f"- {one}" for one in problems), "$message": message}.items():
            review = review.replace(name, value)
        messages = [*messages[:2], {"role": "assistant", "content": form.model_dump_json(exclude_none=True, exclude_defaults=True)}, {"role": "user", "content": review}]

    done, questions, unused = [], [], set()
    if best:
        _, steps, tried, wrong, unused, about = best
        made_up = {i for i, part, name, _ in wrong if steps[i].do == "add" and (part, name) == ("new", SPEND.name)}
        if len(made_up) < len(steps):  # a purchase that nobody spoke of gets no card, if there is another step
            kept = [i for i in range(len(steps)) if i not in made_up]
            steps, tried = [steps[i] for i in kept], [tried[i] for i in kept]
            wrong = [(kept.index(i), part, name, reason) for i, part, name, reason in wrong if i in kept]
        for i, step in enumerate(steps):
            if bad := [(part, name) for j, part, name, _ in wrong if j == i]:  # nobody said these, so they do not count
                steps[i] = without(step, bad)
                tried[i] = await builder.attempt(steps[i])
        ends = await asyncio.gather(*[finish(builder, step, one, ask if len(steps) == 1 else "", order, history, today, language, about) for step, one in zip(steps, tried)])
        done, questions = [one for one, _ in ends if one], [question for _, question in ends if question]
    entries, fixes = together(done)
    await fill_categories([*entries, *(entry for fix in fixes for entry in (fix.get("entry"), fix.get("new_entry")) if entry)], saved)
    result = {**nothing(), "entries": entries, "fixes": fixes}
    if questions:
        result["question"] = questions[0]
    elif not done:
        result["question"] = ask if may_ask and is_in(ask, language) else fixed_sentence("not_sure", language)
    elif unused and may_ask:
        result["question"] = fixed_sentence("missed", language, numbers=", ".join(f"{n:g}" for n in sorted(unused)))
    return result
