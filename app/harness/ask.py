"""The chat flow. The model says what it understood, Prism picks the best, the model writes code, and Prism checks the result."""
import json
import re
from datetime import date, datetime
from typing import Literal

from fastapi import HTTPException
from pydantic import BaseModel, Field

from app.harness.access import A_TOTAL, ABOUT_TOTAL
from app.harness.data_tools import MEANING, ReadData, about_list, read_data
from app.harness.judge import LANGUAGES, OUR_SENTENCE, UNSURE, fill_in, judge, nothing
from app.harness.models import ToolError
from app.prompts import fixed_sentence, load_prompt
from app.schemas.entry import SavedSpend
from app.services.sarvam_gateway import ask_prism, chat

UNDERSTOOD = 0.5  # below this, ask the person what they mean. Measured on 10 messages: right 0.82 or more, wrong 0.2 or less
# First guesses. Measure them before you trust them.
LOOKED_UP = 0.7  # good code got 0.74 or more, and code with facts written in got 0.60 or less
RIGHT = 0.7  # below this, the model writes new code
SHOW = 0.5  # the best result must get at least this, or we say that we are not sure
MOST_ROUNDS = 3
MOST_DRAFTS = 3  # of the answer in words
MOST_ROWS = 10  # in a sentence. More than this only goes to the screen
MOST_ON_SCREEN = 100
LONGEST_FOR_SCREEN = 12000  # letters
MOST_IN_ROWS = 8  # a chart with more bars than this stands up


class Understand(BaseModel):
    """They want to know something about their spends, or say something about an answer. Say in three different ways what they may want."""
    understandings: list[str] = Field(min_length=2, max_length=3, description="In English, one full sentence each, clear without the chat.")
    ask: str = Field(description="A short question to the person, in their language, for when none of these is clear.")


class WriteCode(ReadData):
    """Write Python that reads the data and works out what the person wants."""
    check: str = Field(description="One yes or no question in English about result. Yes means that it gives what the person wants.")
    show: Literal["words", "chart", "table"] = Field("words", description="chart or table only if the person asks for one.")


# The chat can take a purchase or a greeting for a question. Measured before: purchases got 0.61 or more on "tells" and
# questions 0.15 or less. A greeting got 0.59 or more on "just_talk" and questions 0.25 or less.
WRONG_WAY = {
    "tells": "Does the message give a new purchase, or an order to add, change or delete an expense?",
    "just_talk": "Is message only a greeting, thanks, or a question about what this app can do?",
    "total": ABOUT_TOTAL,
}
NOT_A_QUESTION = {
    "tells": "The message is not a question. It tells about a purchase or a change in the list. Call AskToUpdate.",
    "just_talk": "The message is only a greeting, thanks, or about the app. Call no function. Write a short friendly reply, without facts about their spends.",
}


class NotAQuestion(Exception):
    """The chat called Understand, but the message needs something else."""


# In the same request, because the shared text is billed once
FOOD_LABEL = {
    "judges": "Does message use a word that judges food or items, such as healthy, unhealthy, junk or bad for health?",
    "about_food": "Does message ask about unhealthy, healthy or junk food, or ask to see such items?",
    "names_nutrient": "Does message name something that is inside food, such as sugar, salt, fat, fibre, protein, calories or vitamins?",
}


def rules(today: str, language: str) -> str:
    return load_prompt("chat", today=today, meaning="\n\n".join(MEANING.values()), python=load_prompt("python"), language=LANGUAGES.get(language, "the language of the person"))


def form_tool(form: type[BaseModel]) -> dict:
    return {"type": "function", "function": {"name": form.__name__, "description": form.__doc__, "parameters": form.model_json_schema()}}


async def fill_form(messages: list[dict], form: type[BaseModel]) -> BaseModel:
    """The model fills in one form. If it is wrong, it gets one more chance."""
    messages = list(messages)
    for _ in range(2):
        message, _ = await chat(messages, [form_tool(form)])
        calls = message.get("tool_calls") or []
        try:
            if not calls:
                raise ValueError("nothing was called")
            return form.model_validate_json(calls[0]["function"]["arguments"])
        except ValueError as error:  # a wrong form is a ValueError too
            messages += [{"role": "assistant", "content": message.get("content") or json.dumps([call["function"] for call in calls], ensure_ascii=False)},
                         {"role": "user", "content": f"That did not work: {str(error)[:400]}\nCall {form.__name__} again."}]
    raise ToolError("The model did not fill in the form.")


async def pick_meaning(text: str, history: list[str], understandings: list[str], first_try: bool) -> tuple[str, float, bool]:
    """The best meaning, how sure Prism is of it, and if they ask us to call food healthy or unhealthy."""
    names = [f"U{i}" for i in range(1, len(understandings) + 1)]
    chances = await ask_prism(
        {"chat_history": history or ["nothing"], "message": text, **dict(zip(names, understandings))},
        {**{name: f"Is {name} what the person means with message?" for name in names}, **FOOD_LABEL, **(WRONG_WAY if first_try else {})},
    )
    if first_try:
        for name, reason in NOT_A_QUESTION.items():
            if chances[name] >= 0.5 and (name == "just_talk" or chances["total"] < A_TOTAL):
                raise NotAQuestion(reason)
    best = max(names, key=chances.get)
    food_label = min(chances["judges"], chances["about_food"]) >= 0.6 and chances["names_nutrient"] < 0.5
    return understandings[names.index(best)], chances[best], food_label


async def check_result(text: str, meaning: str, plan: WriteCode, result: dict) -> tuple[float, bool]:
    """The model wrote its own check, but it could make it too easy. So our question must also get a yes.
    Also gives back if the code looked things up. Code with made-up facts in it can give a result that looks right."""
    chances = await ask_prism(
        {"message": text, "wanted": meaning, "data_meaning": {name: MEANING[name] for name in plan.needs}, "code": plan.code, "result": for_model(result)},
        {"own": plan.check, "ours": "Does result give what wanted asks for, and does code work it out correctly from the data?",
         "looked_up": "Would code still give the right answer if the purchases in data were different?"},
    )
    return min(chances["own"], chances["ours"]), chances["looked_up"] >= LOOKED_UP


def amount_in(row: dict) -> float:
    number = re.search(r"\d+(\.\d+)?", str(row["value"]))
    return float(number[0]) if number else 0


def rows_in(result: dict) -> list[dict]:
    return [row for row in result.get("rows") or [] if isinstance(row, dict) and "label" in row and "value" in row]


def with_weekday(value):
    """2026-12-24 and 24 Dec 2026 become Thursday, 24 Dec 2026. The model does not know the weekday, and must not guess it."""
    if isinstance(value, dict):
        return {with_weekday(key): with_weekday(one) for key, one in value.items()}
    if isinstance(value, list):
        return [with_weekday(one) for one in value]
    for form in ("%Y-%m-%d", "%d %b %Y"):
        try:
            day = datetime.strptime(value, form)
            return f"{day:%A}, {day.day} {day:%b %Y}"
        except (ValueError, TypeError):
            pass
    return value


def for_model(result: dict) -> dict:
    """The screen shows every row. The model only gets a few of them, and the highest and lowest."""
    rows = rows_in(result)
    if len(rows) <= MOST_ROWS:
        return result
    rest = {key: value for key, value in result.items() if key != "rows"}
    return {**rest, "rows_on_screen": len(rows), "first_rows": rows[:3], "last_rows": rows[-3:], "highest": max(rows, key=amount_in), "lowest": min(rows, key=amount_in)}


def all_the_same(result: dict) -> bool:
    """A loop that forgets to pick out one day gives every day the total of the week."""
    amounts = [amount_in(row) for row in rows_in(result)]
    return len(amounts) >= 3 and amounts[0] > 0 and len(set(amounts)) == 1


def check_rows(result: dict, show: str) -> None:
    on_screen = show != "words" and rows_in(result)
    if on_screen and (wrong := [row["value"] for row in on_screen if not re.fullmatch(r"-?₹?\d+(\.\d+)?( [a-zA-Z]+)?", str(row["value"]))]):
        raise ToolError(f"A chart needs a number as value in each row, like rupees(x), and not {wrong[0]!r}.")
    for value in result.values():
        most = MOST_ON_SCREEN if on_screen and value is result.get("rows") else MOST_ROWS
        if isinstance(value, (list, dict)) and len(value) > most:
            raise ToolError(f"The result has {len(value)} rows, and {most} is the most. Return a total, an average or the top ones, and say in left_out what is missing.")


def day_name(label: str) -> tuple[str, str]:
    """2026-10-01 becomes 1 Oct 2026, and 1 Oct under a bar."""
    try:
        day = date.fromisoformat(label)
    except ValueError:
        return label, label[:6]
    return f"{day.day} {day:%b %Y}", f"{day.day} {day:%b}"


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


async def answer_question(text: str, thought: Understand | None, saved: list[SavedSpend], history: list[str], today: str, language: str, known: set[float], may_ask: bool = True, is_reply: bool = False, first_try: bool = False) -> dict:
    not_sure = {**nothing(), "question": fixed_sentence("not_sure", language)}
    speaks = LANGUAGES.get(language, "the language of the person")
    system = {"role": "system", "content": rules(today, language)}
    chat_so_far = [f"- {line}" for line in history] or ["- nothing"]
    user = {"role": "user", "content": "\n".join([about_list(saved), "Chat history:", *chat_so_far, "", f"The person says, in {speaks}: {text}"])}

    # 1. What do they mean? The chat has often said it already
    try:
        thought = thought or await fill_form([system, user, {"role": "user", "content": "Call Understand."}], Understand)
    except ToolError:
        return not_sure
    meaning, sure, food_label = await pick_meaning(text, history, thought.understandings, first_try)
    if food_label and not is_reply:
        return {**nothing(), "question": fixed_sentence("health", language)}
    if sure < UNDERSTOOD and may_ask:
        return {**nothing(), "question": thought.ask}

    # 2. Code reads the data, and Prism checks the result
    messages = [system, user, {"role": "user", "content": f"What they want: {meaning}\nEvery part of that must be in the code: which items or categories, and exactly those days.\nNow call WriteCode."}]
    best, charts, best_score = None, [], 0
    for round_number in range(1, MOST_ROUNDS + 1):
        plan = None
        try:
            plan = await fill_form(messages, WriteCode)
            limits = {"longest": LONGEST_FOR_SCREEN}  # check_rows keeps it short if it is not for the screen
            result = await read_data(plan, saved, **limits)
            if plan.show == "words" and result.get("title") and rows_in(result):
                plan.show = "chart"  # only a chart or a table has a title and rows
            check_rows(result, plan.show)
            if round_number < MOST_ROUNDS and all_the_same(result):
                raise ToolError("every row has the same amount. Does the loop take only the spends of that one day or category? If they are really the same, call it again.")
            score, looked_up = await check_result(text, meaning, plan, result)
            if not looked_up:
                raise ToolError("the code seems to have facts about their purchases written into it. Where do you know them from? Let the code find them in the data.")
            if score > best_score:
                best, charts, best_score = result, draw(result, plan.show), score
            if score >= RIGHT:
                break
            problem = f"The result was {json.dumps(for_model(result), ensure_ascii=False)}. A checker is not sure that this is what they want ({score:.2f})."
        except ToolError as error:
            problem = f"It did not work: {error}"
        messages += [{"role": "assistant", "content": plan.code if plan else "(no code)"}, {"role": "user", "content": f"{problem}\nCall WriteCode again, with better code."}]
    if best_score < SHOW:
        return not_sure

    # 3. Words from the model, numbers from the code, and then the guard lines
    best = with_weekday(for_model(best))
    facts = f"{meaning} Code read the data and gave: {json.dumps(best, ensure_ascii=False)}"
    on_screen = f"\nThe app shows the rows as a {plan.show} above your answer. Say in one sentence what stands out." if charts else ""
    messages = [
        {"role": "system", "content": load_prompt("reply", guard=load_prompt("guard", language=speaks))},
        {"role": "user", "content": "Chat history:\n" + "\n".join(chat_so_far) + f"\n\nNow they say: {text}\nWhat they want: {meaning}\nResult 1: {json.dumps(best, ensure_ascii=False)}{on_screen}\nWrite the answer."},
    ]
    for draft_number in range(1, MOST_DRAFTS + 1):
        message, _ = await chat(messages, [])
        draft = (message.get("content") or "").strip()
        if not draft:
            break
        filled, wrong = fill_in(draft, [best], known)
        if not wrong:
            one = {**nothing(), "answer": filled, "charts": charts, "facts": [facts]}
            try:
                one["score"] = await judge(one, f"{text} (This means: {meaning})" if history else text, history[-4:] or ["nothing"], today, language)
            except HTTPException as error:
                if error.status_code == 402:
                    raise
            if one["answer"] and one.get("score", 1) < UNSURE and one["score"] != OUR_SENTENCE:
                if draft_number == MOST_DRAFTS:
                    return not_sure
                wrong = "A checker says that this does not fit the result or the question. Keep it simple: say only what the result says."
            else:
                return one
        messages += [{"role": "assistant", "content": draft}, {"role": "user", "content": f"{wrong}\nWrite the answer again."}]
    return not_sure
