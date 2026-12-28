"""What the model gets to know about the list before it reads the question."""
import json
from datetime import date, timedelta

from app.schemas.entry import SavedSpend

MOST_DAYS_MISSING = 7  # a first month with more missing days than this is not a full month
MOST_IN_SHORT = 10  # keys of a dict inside a saved result, like the columns of a row
MOST_KEYS = 20  # of a saved result, in the chat history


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


def in_short(value, inside: bool = False):
    """What a result looks like: short values as they are, and of a long list only the first row and how many there are."""
    if inside and isinstance(value, dict) and len(value) > MOST_IN_SHORT:
        return f"a dict of {len(value)}, the first one is {json.dumps(dict(list(value.items())[:1]), ensure_ascii=False)}"
    if isinstance(value, dict):
        return {key: in_short(one, True) for key, one in list(value.items())[:MOST_KEYS]}
    if isinstance(value, list) and len(value) > 3:
        return f"a list of {len(value)}, the first one is {json.dumps(in_short(value[0], True), ensure_ascii=False)}"
    return value if inside or not isinstance(value, str) else value[:200]
