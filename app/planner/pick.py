"""Prism decides for each different thing in the list if it is one of the things that the person means."""
import asyncio
import re

from app.planner.cards import about
from app.services.sarvam_gateway import ask_prism

IN_ONE_CALL = 25
QUESTION = "Does wanted include {name}? Think of what {name} really is."

# Milk is one thing, and food is a group. Measured on 30 wishes: one thing 0.88 or more, a group 0.81 or less
SINGLE = "Is wanted one kind of product or service, like milk, kebab or petrol, and not a group of different things, like food, snacks, travel, or orders from a shop?"
IS_SINGLE = 0.85
# For one thing, only the words of the person count. Sweets are not milk because their card says "a sweet milk dessert"
BY_NAME = "Do the words in {name} name wanted itself, or say that wanted is in it? Another spelling or language is fine. Something that is only related to it or made from it is not."

# The lunch has the note "Kebab and Kushka". Measured on 20: bought there 0.83 or more, only related 0.39 or less
IN_NOTE = "By the words of purchase, was wanted itself one of the things that the person got in it?"


async def is_single(wanted: str) -> bool:
    return (await ask_prism({"wanted": wanted}, {"single": SINGLE}))["single"] >= IS_SINGLE


async def pick_by_name(wanted: str, things: list[str]) -> dict[str, float]:
    """The item with exactly this name is a sure yes. For the others Prism reads the name, brand and note, and not the card."""
    same = lambda text: " ".join(re.findall(r"\w+", text.casefold()))
    scores = {key: 1.0 for key in things if same(key.split(" | ")[0]) == same(wanted)}
    has = lambda text: f" {same(wanted)} " in f" {same(text)} "
    in_note = [key for key in things if key not in scores and has(about(key)) and not has(key.split(" | ")[0])]
    others = [key for key in things if key not in scores and key not in in_note]
    # Each note alone, as plain words: next to other things and inside a list, the same lunch got 0.49 and not 0.87
    by_name, *notes = await asyncio.gather(pick(wanted, others, None, BY_NAME), *[ask_prism({"wanted": wanted, "purchase": about(key)}, {"in_note": IN_NOTE}) for key in in_note])
    by_note = {key: chances["in_note"] for key, chances in zip(in_note, notes)}
    return scores | {key: 0.95 if score >= 0.6 else score for key, score in by_note.items()} | by_name


async def pick(wanted: str, things: list[str], cards: dict[str, str] | None, question: str = QUESTION) -> dict[str, float]:
    """How sure Prism is that each thing counts."""
    async def some(keys: list[str]) -> dict[str, float]:
        names = {f"thing_{i}": key for i, key in enumerate(keys, start=1)}
        chances = await ask_prism(
            {"wanted": wanted, **{name: {"bought": about(key), **({"what_it_is": cards.get(key, "not known")} if cards is not None else {})} for name, key in names.items()}},
            {name: question.format(name=name) for name in names},
        )
        return {key: chances[name] for name, key in names.items()}

    found = {}
    for one in await asyncio.gather(*[some(things[i:i + IN_ONE_CALL]) for i in range(0, len(things), IN_ONE_CALL)]):
        found.update(one)
    return found
