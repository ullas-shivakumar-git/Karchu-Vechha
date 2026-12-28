"""Times like "this month" or "the last 3 weeks". The model writes the time in English words, and code works out the days."""
import calendar
import re
from datetime import date, timedelta

from pydantic import BaseModel, Field, model_validator

from app.utils.dates import this_day

MONTHS = [name.lower() for name in calendar.month_name][1:]
DAYS = [name.lower() for name in calendar.day_name]
NUMBERS = {word: str(i) for i, word in enumerate("zero one two three four five six seven eight nine ten eleven twelve".split())} | {"a": "1", "an": "1", "couple": "2"}
ORDER = {"first": 1, "1st": 1, "second": 2, "2nd": 2, "third": 3, "3rd": 3, "fourth": 4, "4th": 4}
HOW = 'Write it like "last month", "this week", "last 10 days", "2 weeks ago", "last Friday", "November", "first week of November", "October to December", "since 15 December" or "2026-12-01 to 2026-12-10".'
MONTH = "(?P<month>" + "|".join(rf"{name[:3]}(?:{name[3:]})?" for name in MONTHS) + r"|sept)(?:,? (?P<year>\d{4}))?"
Days = tuple[date, date]


def months_back(day: date, n: int) -> date:
    """The same day n months before. 31 December and one month back is 30 November."""
    months = day.year * 12 + day.month - 1 - n
    year, month = months // 12, months % 12 + 1
    return date(year, month, min(day.day, calendar.monthrange(year, month)[1]))


def month_of(day: date) -> Days:
    return day.replace(day=1), day.replace(day=calendar.monthrange(day.year, day.month)[1])


def year_of(day: date) -> Days:
    return date(day.year, 1, 1), date(day.year, 12, 31)


def month_named(found: re.Match, today: date) -> date:
    """The first day of a month with a name. Without a year it is the last one: December, asked in January, was last year."""
    month = [name[:3] for name in MONTHS].index(found["month"][:3]) + 1
    if found["year"]:
        return date(int(found["year"]), month, 1)
    return date(today.year - (month > today.month), month, 1)


def ago(unit: str, n: int, today: date) -> Days:
    """The day, week, month or year that was n before this one. A week starts on Monday."""
    if unit == "day":
        return (today - timedelta(days=n),) * 2
    if unit == "month":
        return month_of(months_back(today, n))
    if unit == "year":
        return year_of(months_back(today, 12 * n))
    monday = today - timedelta(days=today.weekday() + 7 * n)
    return (monday + timedelta(days=5) if unit == "weekend" else monday), monday + timedelta(days=6)


def rolling(n: int, unit: str, today: date, with_today: bool) -> Days:
    """The last n days are full days, so today is not one of them, unless they say so."""
    if unit in ("month", "year"):
        return months_back(today, n * (12 if unit == "year" else 1)), today
    return today - timedelta(days=n * (7 if unit == "week" else 1)), today if with_today else today - timedelta(days=1)


def days_of(time: str, today: date) -> Days | None:
    """The first and last day of a time in words, or None if code cannot read it."""
    words = re.sub(r"\([^)]*\)|\b(?:the|in|on|during|from|only|so far|calendar|of)\b|[.\"]", " ", time.lower().replace("\N{EN DASH}", " to "))
    words = " ".join(NUMBERS.get(word, word) for word in words.split())
    unit = "(?P<unit>day|week|weekend|month|year)"
    is_like = lambda pattern: re.fullmatch(pattern, words)

    if words in ("today", "now"):
        return today, today
    if words == "yesterday":
        return ago("day", 1, today)
    if found := is_like(r"(?:since|starting|after) (.+?)(?: (?:until|till|to) (?:now|today))?"):
        start = days_of(found[1], today)
        return (start[0], max(today, start[0])) if start else None
    if found := is_like(rf"(?:this|current) {unit}"):
        return ago(found["unit"], 0, today)
    if found := is_like(rf"(?:last|previous) {unit}"):
        return ago(found["unit"], 1, today)
    if found := is_like(r"(day|week|month|year) before (?:last|yesterday)"):
        return ago(found[1], 2, today)
    if found := is_like(rf"(?P<n>\d+) {unit}s? (?:ago|before|back)"):
        return ago(found["unit"], int(found["n"]), today)
    if found := is_like(rf"(?:last|past|previous) (?:(?P<n>\d+) )?(?P<unit>day|week|month|year)s?(?P<today>,? (?:and|including|with|until|till|to|up to) (?:today|now))?"):
        return rolling(int(found["n"] or 1), found["unit"], today, bool(found["today"]))
    if found := is_like(rf"(?:last |previous |this )?({'|'.join(DAYS)})"):
        return ago("day", (today.weekday() - DAYS.index(found[1]) - 1) % 7 + 1, today)
    if found := is_like(rf"(?P<which>\w+) (?P<part>week|half) {MONTH}"):
        first, last = month_of(month_named(found, today))
        size = 7 if found["part"] == "week" else 15
        if found["which"] == "last":
            return (last - timedelta(days=6) if size == 7 else first.replace(day=16)), last
        if number := ORDER.get(found["which"]):
            start = first + timedelta(days=size * (number - 1))
            return start, last if size == 15 and number == 2 else start + timedelta(days=size - 1)
    if found := is_like(rf"(?P<which>first|last) (?P<n>\d+) days {MONTH}"):
        first, last = month_of(month_named(found, today))
        n = timedelta(days=int(found["n"]) - 1)
        return (first, first + n) if found["which"] == "first" else (last - n, last)
    if found := is_like(MONTH):
        return month_of(month_named(found, today))
    if found := is_like(r"\d{4}-\d\d-\d\d"):
        return (date.fromisoformat(words),) * 2
    if found := is_like(rf"(?P<day>\d{{1,2}})(?:st|nd|rd|th)? {MONTH}") or is_like(MONTH.replace("(?:,?", r" (?P<day>\d{1,2})(?:st|nd|rd|th)?(?:,?", 1)):
        return (month_named(found, today).replace(day=int(found["day"])),) * 2
    if found := is_like(r"(\d{1,2})(?:st|nd|rd|th)"):  # the 15th is the last day with that number
        day = int(found[1])
        return (today.replace(day=day) if day <= today.day else months_back(today, 1).replace(day=day),) * 2
    if found := is_like(r"(20\d\d)"):
        return year_of(date(int(words), 1, 1))
    if found := is_like(r"(?:between )?(.+?) (?:to|until|till|and|-|through) (.+)"):
        first, last = days_of(found[1], today), days_of(found[2], today)
        if first and last:
            if first[0] > last[1]:  # November to January
                first = tuple(months_back(day, 12) for day in first)
            return first[0], last[1]
    return None


ITS_DAYS = re.compile(rf",? ?\(?(?:which (?:is|are|means|would be) )?\b(?:from |between |covering )?\d{{4}}-\d\d-\d\d (?:to|and|until|through) \d{{4}}-\d\d-\d\d\)?", re.I)


def without_days(text: str, message: str) -> str:
    """The model works out days on its own, like "this week, from 2026-12-23 to 2026-12-29", and they are often wrong. If the person said no number, those are not their words."""
    return text if re.search(r"\d", message) else ITS_DAYS.sub("", text)


class Period(BaseModel):
    """One time that they ask about."""
    time: str = Field("", max_length=80, description=f"The time in English words, as they said it. {HOW} Code works out the days.")
    first_day: date | None = Field(None, description="Only if words cannot say it.")
    last_day: date | None = Field(None, description="Only if words cannot say it.")

    @model_validator(mode="after")
    def work_out_the_days(self):
        today = this_day()
        try:
            days = days_of(self.time, today) if self.time else None
        except ValueError:  # there is no such day, like 31 November
            days = None
        if days:
            self.first_day, self.last_day = days
        elif not self.first_day:
            raise ValueError(f'Code cannot read the time "{self.time}". {HOW}')
        self.last_day = self.last_day or max(today, self.first_day)
        if self.first_day > self.last_day:
            raise ValueError("first_day must be before last_day")
        if self.first_day <= today:  # days that did not come yet would make the average for one day too small
            self.last_day = min(self.last_day, today)
        return self

    def in_words(self) -> str:
        """last month (2026-11-01 to 2026-11-30)"""
        days = f"{self.first_day} to {self.last_day}"
        return f"{self.time} ({days})" if self.time else days
