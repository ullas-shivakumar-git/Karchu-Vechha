"""The questions that Prism gets about an answer. Code puts the numbers in."""
import json
import re
from datetime import timedelta

from app.harness.loop import numbers_in, without_examples

LANGUAGES = {
    "en-IN": "English", "hi-IN": "Hindi", "kn-IN": "Kannada", "te-IN": "Telugu", "ta-IN": "Tamil", "ml-IN": "Malayalam",
    "mr-IN": "Marathi", "bn-IN": "Bengali", "gu-IN": "Gujarati", "pa-IN": "Punjabi", "od-IN": "Odia",
}


GOOD_ANSWER = (
    "Is answer a correct and complete answer to question? The facts must be looked up for exactly the items and the "
    "period that question asks about, and answer must copy them correctly."
)

TOO_MUCH = 0.65  # good answers got at most 0.52 from Prism, and mixed answers at least 0.78

GIVES_ADVICE = (
    "Does answer judge the health or body of the person, for example that they get enough or too little protein, "
    "are or are not deficient, or should eat something? Only giving amounts of nutrients that were bought is not judging."
)
CALLS_FOOD_BAD = (
    "Does answer itself call a food or an item healthy, unhealthy, junk, good or bad? Giving an amount of sugar, salt or fat, "
    "giving a limit from WHO, or saying that it cannot call a food unhealthy, is not calling it that."
)


def calendar(today) -> str:
    """The dates of the last days and weeks, so that the model never works them out."""
    monday = today - timedelta(days=today.weekday())
    names = ["This week until now", "Last week", "The week before last"]
    days = ", ".join(f"{today - timedelta(days=i):%A} {today - timedelta(days=i)}" for i in range(1, 11))
    week = f"The past week, or the last 7 days: {today - timedelta(days=7)} to {today - timedelta(days=1)}, without today. "
    return f"The days before: {days}. {week}" + " ".join(
        f"{name}: {monday - timedelta(weeks=i)} to {min(today, monday - timedelta(weeks=i) + timedelta(days=6))}." for i, name in enumerate(names)
    )


def value_at(result, path: str) -> str | None:
    """The value at a place like groups.Bills or spends.0.amount."""
    if path == "":
        if isinstance(result, list) and result and all(isinstance(one, str) for one in result):
            return ", ".join(result)  # a list of names
        if isinstance(result, list) and result and all(isinstance(one, dict) and len(one) > 1 for one in result):
            return ", ".join(" ".join(str(value) for value in list(one.values())[:2]) for one in result[:3])  # the top of a table: "sugar 99.8 g, cake 27.4 g"
        return None if isinstance(result, (dict, list)) else str(result)
    if isinstance(result, list):
        first, _, rest = path.partition(".")
        return value_at(result[int(first)], rest) if first.isdigit() and int(first) < len(result) else None
    if not isinstance(result, dict):
        return None
    for key in sorted(result, key=len, reverse=True):  # a key can have a dot or a space in it
        if path.lower() == key.lower() or path.lower().startswith(key.lower() + "."):
            return value_at(result[key], path[len(key) + 1:])
    return None


def places_in(results: list) -> list[str]:
    """Every place that the model can write in an answer, like {1.total}."""
    def paths(value, path: str) -> list[str]:
        inside = value.items() if isinstance(value, dict) else enumerate(value) if isinstance(value, list) else None
        return [f"{{{path}}}"] if inside is None else [place for key, one in inside for place in paths(one, f"{path}.{key}")]
    return [place for number, result in enumerate(results, start=1) for place in paths(result, str(number))][:40]


def fill_in(answer: str, results: list[dict], known: set[float]) -> tuple[str, str | None]:
    """Code puts the numbers in. Gives back the answer, and what the model must fix, if anything."""
    missing = []

    def put(place: re.Match) -> str:
        number, path = int(place[1]), place[2].strip()
        value = value_at(results[number - 1], path) if 1 <= number <= len(results) else None
        if value in (None, "True", "False"):  # yes or no is not a word for a sentence
            missing.append(place[0])
        return value or ""

    places = r"\{\s*(\d+)\.([^{}]+)\}"
    typed = numbers_in(without_examples(re.sub(places, " ", answer)))
    filled = re.sub(places, put, answer).replace("₹₹", "₹").replace("₹ ₹", "₹")
    if missing or "{" in filled:
        return filled, f"There is no value at {', '.join(missing) or 'that place'}. The places are: {', '.join(places_in(results))}."
    # A number that the model typed is fine if it is the same as one from a function
    wrong = typed - known - numbers_in(json.dumps(results, ensure_ascii=False))
    if wrong:
        return filled, f"No function gave {', '.join(f'{number:g}' for number in sorted(wrong))}. Use a place like {{1.total}}, or explain in words without that number."
    return filled, None


def nothing() -> dict:
    """What every flow gives back, still empty."""
    return {"answer": None, "charts": [], "facts": [], "entries": [], "fixes": [], "question": None, "work": None}
