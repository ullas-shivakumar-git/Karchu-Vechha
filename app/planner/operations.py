"""The four operations on a list, in plain code: which steps make sense, and which saved records a step means.

Nothing here knows what a spend is. It reads the Record, so it works for any list.
"""
from dataclasses import dataclass, field

from app.planner.records import Record

MOST_AT_ONCE = 20  # cards for "all of them"


@dataclass
class Match:
    """What code found for a step. stuck says why it cannot go on alone."""
    numbers: list[int] = field(default_factory=list)
    stuck: str = ""  # "", "several", "none" or "too few"


def has(part) -> bool:
    return any(value not in (None, "", [], False) for _, value in part or ())


def not_logical(do: str, old, new, record: Record) -> str | None:
    """Some steps can never be right. Then the model gets the reason."""
    if do == "add" and has(old):
        return "add is for a new one, so it has no old. To change a saved one, use change."
    if do == "delete" and has(new):
        return "delete has no new. To change a saved one, use change."
    if do in ("add", "join") and not getattr(new, record.name, None):
        return f"{do} needs {record.name} in new."
    if do != "add" and not has(old):
        return f"{do} needs old."
    if do in ("change", "join") and not has(new):
        return f"{do} needs new."
    return None


def fits(saved, old, record: Record) -> bool:
    for part, name in record.identify().items():
        wanted, there = getattr(old, part, None), getattr(saved, name, None)
        if wanted is None:
            continue
        if isinstance(wanted, str):
            if wanted.lower() not in str(there or "").lower():
                return False
        elif wanted != there:
            return False
    return True


def same_twice(old, new, record: Record) -> dict:
    """The model sometimes writes the new price as the old one too. A change from 1250 to 1250 is none, so the old one goes."""
    return {part: None for part, name in record.identify().items() if getattr(old, part, None) is not None and getattr(old, part) == getattr(new, name, None)}


def match(do: str, old, named: list[int], saved: list, record: Record) -> Match:
    """named has the numbers of the records with the right name, the newest first. Code keeps those that fit with the rest of old."""
    exact = [number for number in named if fits(saved[number - 1], old, record)]
    if old.numbers and not exact:
        exact = named  # the chat shows which one, so that counts more than a wrong price
    if old.last and do != "join":  # one alone cannot be joined
        exact = exact[:1]
    if not exact:
        return Match(named, "none")
    if do == "join":
        return Match(exact, "" if len(exact) > 1 else "too few")
    return Match(exact, "" if len(exact) == 1 or old.every or old.numbers else "several")


def clash(steps: list[tuple[str, list[int]]]) -> str | None:
    """steps has the operation and the records of each step. A record that goes away cannot also be changed."""
    gone = set()
    for do, numbers in steps:
        if do in ("delete", "join"):
            if gone & set(numbers):
                return "Two steps take away the same one. Use only one of them."
            gone |= set(numbers)
    if any(do == "change" and gone & set(numbers) for do, numbers in steps):
        return "One step changes something that another step takes away. Use only one of them."
    return None


def separates(name: str, numbers: list[int], saved: list) -> bool:
    """Is this field different in these records? If not, it cannot help to pick one."""
    return len({str(getattr(saved[number - 1], name, None)) for number in numbers}) > 1
