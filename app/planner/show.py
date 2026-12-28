"""What the screen shows: a chart or a table. All the numbers in it come from code."""
import re
from datetime import date, datetime

from app.utils.dates import write_day

MOST_IN_ROWS = 8  # a chart with more bars than this stands up  # a chart with more bars than this stands up


def amount_in(row: dict) -> float:
    number = re.search(r"\d+(\.\d+)?", str(row["value"]))
    return float(number[0]) if number else 0


def rows_in(result: dict) -> list[dict]:
    return [row for row in result.get("rows") or [] if isinstance(row, dict) and "label" in row and "value" in row]


def day_name(label: str) -> tuple[str, str]:
    """2026-10-01 becomes 1 Oct (Thursday), and 1 Oct under a bar."""
    try:
        day = date.fromisoformat(label)
    except ValueError:
        return label, label[:6]
    return write_day(day), f"{day.day} {day:%b}"


def with_weekday(value):
    """2026-12-24 and 24 Dec 2026 become 24 Dec (Thursday). The model does not know the weekday, and must not guess it."""
    if isinstance(value, dict):
        return {with_weekday(key): with_weekday(one) for key, one in value.items()}
    if isinstance(value, list):
        return [with_weekday(one) for one in value]
    for form in ("%Y-%m-%d", "%d %b %Y"):
        try:
            return write_day(datetime.strptime(value, form).date())
        except (ValueError, TypeError):
            pass
    return value


def draw(result: dict, show: str) -> list[dict]:
    """The chart that the code gave. The numbers in it all come from the code."""
    rows = rows_in(result)
    if show == "words" or not rows:
        return []
    bars = []
    for row in rows:
        label, short = day_name(str(row["label"]))
        bars.append({"label": label, "short": short, "amount": amount_in(row), "text": str(row["value"])})
    return [{"title": str(result.get("title") or "What you asked for"), "kind": "parts" if len(bars) <= MOST_IN_ROWS else "columns",
             "about": "money", "table": show == "table", "bars": bars, "rest": str(result.get("rest") or "")}]
