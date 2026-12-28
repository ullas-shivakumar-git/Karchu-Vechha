"""Every date that the person sees is written here, so that all of them look the same: 14 Dec (Monday).

The year is there only if it is not this year: 14 Dec 2025 (Sunday).
"""
import re
from datetime import date, datetime, timedelta, timezone

INDIA = timezone(timedelta(hours=5, minutes=30))
SHORT = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
MONTH = "(?:Jan(?:uary)?|Feb(?:ruary)?|Mar(?:ch)?|Apr(?:il)?|May|June?|July?|Aug(?:ust)?|Sept?(?:ember)?|Oct(?:ober)?|Nov(?:ember)?|Dec(?:ember)?)"
WEEKDAY = "(?:Mon|Tues|Wednes|Thurs|Fri|Satur|Sun)day"
# "December 14" needs a year or "th", because "in December 14 purchases" is not a date
A_DATE = re.compile(
    rf"(?<![\d₹.,-])(?:{WEEKDAY},? )?(?:(?P<iso>\d{{4}}-\d\d-\d\d)(?![\d-])"
    rf"|(?P<d1>\d{{1,2}})(?:st|nd|rd|th)? (?:of )?(?P<m1>{MONTH})\b(?:,? (?P<y1>\d{{4}})\b)?"
    rf"|(?P<m2>{MONTH}) (?P<d2>\d{{1,2}})(?:(?:st|nd|rd|th)\b(?:,? (?P<y2>\d{{4}})\b)?|,? (?P<y3>\d{{4}})\b))"
    rf"(?: \({WEEKDAY}\))?")


def this_day() -> date:
    return datetime.now(INDIA).date()


def write_day(day: date, today: date | None = None) -> str:
    year = "" if day.year == (today or this_day()).year else f" {day.year}"
    return f"{day.day} {SHORT[day.month - 1]}{year} ({day:%A})"


def tidy_dates(text: str, today: date | None = None) -> str:
    """The model writes dates in many ways. Code writes them all again in one way."""
    today = today or this_day()

    def again(found: re.Match) -> str:
        try:
            if found["iso"]:
                return write_day(date.fromisoformat(found["iso"]), today)
            month = SHORT.index((found["m1"] or found["m2"])[:3]) + 1
            year = found["y1"] or found["y2"] or found["y3"] or today.year
            return write_day(date(int(year), month, int(found["d1"] or found["d2"])), today)
        except ValueError:  # there is no such day, like 31 Feb
            return found[0]

    text = A_DATE.sub(again, text)
    text = re.sub(rf"\b({MONTH}),? {today.year}\b", r"\1", text)  # November 2026
    return re.sub(rf"(?<=[^\x00-\x7f₹]) {today.year}\b", "", text)  # the name of a month in another script


def tidy_reply(found: dict) -> None:
    """All the words in a reply that the person reads."""
    for name in ("answer", "question"):
        if found.get(name):
            found[name] = tidy_dates(found[name])
    for fix in found.get("fixes") or []:
        if fix.get("question"):
            fix["question"] = tidy_dates(fix["question"])
    for chart in found.get("charts") or []:
        chart["title"] = tidy_dates(chart["title"])
        for bar in chart.get("bars") or []:
            bar["label"] = tidy_dates(bar["label"])
