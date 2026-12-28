"""Prism compares the steps with the message, in both directions: is every value said, and is something that they said left out?

All the questions are about the message, so they are in one request, and the store has the answers when a step comes back.
"""
from app.planner.records import Record
from app.services.sarvam_gateway import ask_prism

SAID = 0.3  # right 0.48 or more, wrong 0.09 or less
ALL = "Is there a word in message like all, both, every or these two?"  # yes 0.86 or more, no 0.07 or less
ORDERS = {"add": "Does message tell about a new {word}, that is to be added to the list?", "delete": "Does message ask to remove a saved {word}?", "join": "Does message ask to make several saved {word}s into one?"}  # Prism cannot tell a change from these, so that is not asked
IN_CHAT = "Does message or chat_history talk about {value}?"  # "add one more" gets its name from the chat
COULD_BE = "Could message be about {name}? The price was left out here on purpose."
CAN_BE = 0.15  # right 0.23 or more, wrong 0.07 or less. With the price in it, Prism likes the new price better than the old one


def parts(step, record: Record) -> list[tuple[str, str, object, object]]:
    """Every value in a step that can be checked: where it is, its name there, the value and the field."""
    found = []
    old, new = step.old, step.new
    if old and old.which and not old.numbers:
        found.append(("old", "which", old.which, record.fields[0]))
    for one in record.fields:
        if old and one.old and getattr(old, one.old) is not None:
            found.append(("old", one.old, getattr(old, one.old), one))
        if new and getattr(new, one.name) is not None:
            found.append(("new", one.name, getattr(new, one.name), one))
    return found


async def compare(message: str, numbers: set[float], chat: list[str], today: str, steps: list, record: Record) -> tuple[list[tuple[int, str, str, str]], set[str]]:
    """Gives back the values that nobody said, as (step, part, name, reason), and the names of what the message talks about: fields, "every", "add", "delete" and "join".
    numbers are the ones in the message."""
    asks = {f"about_{one.name}": one.left_out for one in record.fields if one.left_out}
    asks |= {"about_every": ALL} | {f"about_{do}": question.format(word=record.word) for do, question in ORDERS.items()}
    values = {}
    for i, step in enumerate(steps):
        for part, name, value, one in parts(step, record):
            if name == "which" and chat or name == record.name and step.do == "join":
                continue  # "it" is in the chat, and the new name of a join can be anything
            if hasattr(value, "as_tuple") and abs(float(value)) in numbers:
                continue  # code can see it. Prism gave 0.03 for the 80 in "80 ಅಲ್ಲ 75"
            shown = f"{value:f}" if hasattr(value, "as_tuple") else str(value)
            values[f"value_{i}_{part}_{name}"] = (i, part, name, f"The message does not talk about {shown}. Use the name that they said, also if the list does not have it." if one is record.fields[0] else f"The message does not say {name} {shown}. Leave it out.")
            asks[f"value_{i}_{part}_{name}"] = IN_CHAT.format(value=shown) if chat and one is record.fields[0] else one.said.format(value=shown)
    chances = await ask_prism({"today": today, "chat_history": chat or ["nothing"], "message": message}, asks)
    wrong = [values[name] for name in values if chances[name] < SAID]
    limits = {f"about_{record.day}": SAID}
    about = {name.removeprefix("about_") for name in asks if name.startswith("about_") and chances[name] >= limits.get(name, 0.5)}
    return wrong, about


async def could_be(message: str, chat: list[str], today: str, options: dict[int, str], kinds: dict[int, str]) -> list[int]:
    """The last look at the options, before the person sees them. If Prism likes none of them, all stay.
    kinds is what must be the same to stay or go together: if they named no day, one milk is as good as another."""
    names = {f"option_{i}": number for i, number in enumerate(options, start=1)}
    chances = await ask_prism({"today": today, "chat_history": chat or ["nothing"], "message": message, **{name: options[number] for name, number in names.items()}},
                              {name: COULD_BE.format(name=name) for name in names})
    fine = {kinds[number] for name, number in names.items() if chances[name] >= CAN_BE}
    return [number for number in options if kinds[number] in fine] or list(options)
