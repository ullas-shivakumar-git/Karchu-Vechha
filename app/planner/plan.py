"""The plan says how the question will be answered. The model fills it in, Prism checks it, and code carries it out."""
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, Field, PrivateAttr, model_validator

from app.planner.periods import Period
from app.planner.work_out import WEEKDAYS
from app.services.sarvam_gateway import ask_prism

EVERYTHING = "everything"


class Plan(BaseModel):
    """The plan for answering the person."""
    meaning: str = Field(description="One full sentence in English: what the person wants to know.")
    wanted: str = Field(EVERYTHING, description='Which things count, in a few words, like "food and drinks". Or "everything".')
    missed_before: list[str] = Field([], description="Only item names that they say an earlier answer missed.")
    leave_out: list[str] = Field([], description="Item names that the person said must not be in it, like rice for \"without rice\" or \"it should not have rice\".")
    periods: list[Period] = Field([], max_length=12)
    weekdays: list[Literal[tuple(WEEKDAYS)]] = Field([], description="Only if they ask about some days of the week.")
    more_than: Decimal | None = Field(None, description="Only purchases of more rupees than this.")
    less_than: Decimal | None = Field(None, description="Only purchases of fewer rupees than this.")
    split_by: Literal["nothing", "item", "category", "brand", "day", "weekday", "week", "month", "purchase"] = "nothing"
    nutrient: str | None = Field(None, max_length=60, description="Only if they ask what is inside the food they bought: one nutrient in English, like sugar, saturated fat, protein, calories or vitamin B12. The numbers come from USDA and the web.")
    per_rupees: Decimal | None = Field(None, gt=0, description="Only with nutrient, if they ask how much of it their money buys: 100 for \"how much protein did 100 rupees buy me\", and also 100 for \"the most protein for my money\".")
    who_search: str | None = Field(None, max_length=150, description='Only if they also ask what WHO says or how much is too much: English search words for the pages of WHO, like "daily sugar intake limit adults".')
    repeats: bool = Field(False, description="True if they ask what comes back every month, or on the same day of the month.")
    top: int | None = Field(None, ge=1, le=100, description='Only if they ask for a number of them, like 10 for "the top 10".')
    show: Literal["words", "table", "chart"] = "words"
    doubted_answer: str | None = Field(None, description='An earlier answer that they say is wrong, or want to have checked again, like "answer 1".')

    _by_name: bool = PrivateAttr(False)  # wanted is one thing, like milk, so only the words of the person count

    @model_validator(mode="before")
    @classmethod
    def small_mistakes(cls, values):
        """The model writes "null" as a word, or an empty value for a list. The rest of the plan is still good."""
        if not isinstance(values, dict):
            return values
        return {key: value for key, value in values.items() if value not in (None, "", "null", "None", "none")}

    @model_validator(mode="after")
    def earlier_time_first(self):
        """What grew and what fell goes from the first time to the second."""
        self.periods.sort(key=lambda one: (one.first_day, one.last_day))
        return self

    @model_validator(mode="after")
    def repeats_are_items(self):
        if self.repeats:
            self.split_by = "item"
        return self

    def in_words(self) -> dict:
        """Only what is set, for Prism and for the model."""
        return {"wanted": self.wanted, **self.model_dump(mode="json", exclude_defaults=True)}

    def to_keep(self) -> dict:
        """For the next messages. The days stay the same there, also after midnight, when "yesterday" is another day."""
        days = [{"first_day": str(one.first_day), "last_day": str(one.last_day)} for one in self.periods]
        return {**self.in_words(), **({"periods": days} if days else {})}

    def what_it_does(self, only_words: bool = False) -> str:
        """What the code will really do, in words. The checks read this and not the meaning: the meaning can promise more than the plan does."""
        gives = "the total, how many purchases, the average purchase, the biggest and smallest purchase, and the first and last one"
        if self.nutrient and self.per_rupees:
            gives = f"how much {self.nutrient} ₹{self.per_rupees:f} bought in each of these foods, the most first, and on average, where the weight is known."
        elif self.nutrient:
            gives = f"how much {self.nutrient} is in all of these foods that they bought and in each one, where the amount is known, and how much is in 100 g of each, the most first. If the app does not know how much they bought, it asks them."
        elif self.split_by == "nothing":
            gives += ". Nothing for each month, day or item."
        elif self.split_by == "purchase":
            gives += ", and each single purchase" + (", the most expensive first." if self.top else ".")
        else:
            gives += f", and the same for each {self.split_by}, with the average, the highest and the lowest {self.split_by}."
        if self.split_by == "item" and not self.nutrient:
            gives += " Also which items were bought in every full month, and which come back once a month on about the same day."
        if self.split_by in ("item", "category", "brand") and len(self.periods) == 2:
            gives += f" Also which {self.split_by} grew the most and fell the most from the first time to the second."
        if self.who_search:
            gives += f" Also what WHO says about: {self.who_search}."
        lines = [
            f"Counts: {self.wanted}." + (f" Always counts: {', '.join(self.missed_before)}." if self.missed_before else "") + (f" Leaves out: {', '.join(self.leave_out)}." if self.leave_out else " Leaves nothing out."),
            f"Days: {' and, as a separate result, '.join(one.time if only_words and one.time else one.in_words() for one in self.periods) if self.periods else 'the whole list'}" + (f", only on {', '.join(self.weekdays)}." if self.weekdays else "."),
            "Amounts: " + (" and ".join([*([f"only purchases of more than ₹{self.more_than:f}"] if self.more_than is not None else []), *([f"only purchases of less than ₹{self.less_than:f}"] if self.less_than is not None else [])]) or "purchases of any amount") + ".",
            f"Gives: {gives}" + (f" Only the top {self.top}." if self.top else ""),
            f"Shows: {'only words' if self.show == 'words' else 'words and a ' + self.show}.",
        ]
        return "\n".join(lines)


class PlanIsRight(BaseModel):
    """The plan is right. For each thing that the checker was not sure of, say if it counts."""
    count: list[str] = Field([], description="The numbers of the unsure things that count, like T1.")
    leave_out: list[str] = Field([], description="The numbers of the unsure things that do not count.")


def wrong_names(plan: Plan, items: set[str]) -> str | None:
    """count and leave_out work with item names only. Without this, a brand or a kind of thing in them would do nothing."""
    unknown = [name for name in plan.missed_before + plan.leave_out if " ".join(name.lower().split()) not in items]
    return f"{', '.join(unknown)}: no item in the list has this name, so missed_before and leave_out cannot use it. It can be a brand, a shop, a note or a kind of thing. Say it in wanted instead, like \"things from that shop\" or \"food, but no snacks\"." if unknown else None


PLAN_QUESTIONS = {
    "answers": "Would carrying out plan give what the person asks for with message, or the facts to reply to a remark in it?",
    "days": "Are the days in plan the days that the person means? The whole list is right if they name no time.",
    "things": "Does plan count the purchases that the person means, with every limit that they gave, and not more or fewer?",
}


def only_day(today: str) -> str:
    """Without the days of each week. The model copied those, and Prism then took "this week (28 to 29 Dec)" for a wrong time."""
    return today.split(". ")[0]


NAMES_A_TIME = "Is there a word in message for a time, such as today, week, month, a weekday or a date?"  # yes 0.86 or more, no 0.04 or less


async def check_plan(text: str, history: list[str], today: str, plan: Plan) -> dict[str, float]:
    """Prism reads "this week" and not its days, because it is bad at sums with dates. The right plan for this week got 0.09 with the days, 0.48 with the words, and 0.94 without the calendar."""
    if all(one.time for one in plan.periods):
        today = only_day(today)
    asks = PLAN_QUESTIONS | ({"named": NAMES_A_TIME} if plan.periods and not history else {})  # with words only, it did not see a time that the model made up. A chat can have the time in it
    chances = await ask_prism({"today": today, "chat_history": history or ["nothing"], "message": text, "plan": plan.what_it_does(only_words=True)}, asks)
    chances["days"] = min(chances["days"], chances.pop("named", 1))
    return chances
