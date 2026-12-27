"""The chat flow. The model says what it understood, Prism picks the best, the model writes code, and Prism checks the result."""
import asyncio
import json
import re
from datetime import date, datetime
from string import Template
from typing import Literal

from fastapi import HTTPException
from pydantic import BaseModel, Field

from app.harness.access import A_TOTAL, ABOUT_TOTAL
from app.harness.data_tools import MEANING, ReadData, about_list, load_data, read_data
from app.harness.judge import LANGUAGES, OUR_SENTENCE, UNSURE, fill_in, judge, nothing
from app.harness.models import ToolError
from app.harness.sandbox import run_code
from app.prompts import fixed_sentence, load_prompt
from app.schemas.entry import SavedSpend
from app.services.sarvam_gateway import ask_prism, chat

UNDERSTOOD = 0.5  # below this, ask the person what they mean. Measured on 10 messages: right 0.82 or more, wrong 0.2 or less
# First guesses. Measure them before you trust them.
LOOKED_UP = 0.45  # in our logs, honest code got 0.47 or more. changed_data finds most amounts that are written in
RIGHT = 0.7  # below this, the model writes new code
SHOW = 0.5  # the best result must get at least this, or we say that we are not sure
MOST_ROUNDS = 3
MOST_DRAFTS = 3  # of the answer in words
MOST_ROWS = 10  # in a sentence. More than this only goes to the screen
MOST_ON_SCREEN = 100
LONGEST_FOR_SCREEN = 12000  # letters
LONGEST_LOOK = 3000  # letters of a result that the model gets to see
MOST_IN_ROWS = 8  # a chart with more bars than this stands up


class Understand(BaseModel):
    """They want to know something about their spends, or say something about an answer. Say in three different ways what they may want."""
    understandings: list[str] = Field(min_length=2, max_length=3, description="In English, one full sentence each, clear without the chat.")
    ask: str = Field(description="A short question to the person, in their language, for when none of these is clear.")


class WriteCode(ReadData):
    """Write Python that reads the data and works out what the person wants."""
    rule: str = Field(description="What the code really does, read from the code and not from the question: every condition in it, with its numbers.")
    check: str = Field(description="One yes or no question in English about result. Yes means that it gives what the person wants.")
    show: Literal["words", "chart", "table"] = Field("words", description="chart or table only if the person asks for one.")


class ResultIsRight(BaseModel):
    """You looked at the result of your code, and it gives what the person wants."""
    why: str = Field(description="One short sentence: which value in the result answers them.")


LOOK = """Your code ran. This is its result:
$result

The rule that you wrote for it: $rule
What the person wants: $meaning

Now look at the result. Is the rule the same as what they want, and not looser or stricter? Can the values be true: the days, the counts, the names? Is anything missing, or in it that they did not ask for?
If all is right, call ResultIsRight. If not, call WriteCode with better code."""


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


async def check_result(text: str, meaning: str, plan: WriteCode, result: dict) -> dict[str, float]:
    """The model wrote its own check, but it could make it too easy. So our question must also get a yes.
    Also gives back if the code looked things up. Code with made-up facts in it can give a result that looks right."""
    return await ask_prism(
        {"message": text, "wanted": meaning, "data_meaning": {name: MEANING[name] for name in plan.needs}, "code": plan.code, "result": for_model(result)},
        {"own": plan.check, "ours": "Does result give what wanted asks for, and does code work it out correctly from the data?",
         "looked_up": "Would code still give the right answer if the purchases in data were different?"},
    )


async def look_at_result(messages: list[dict], meaning: str, plan: WriteCode, result: dict) -> WriteCode | None:
    """The model sees what its own code gave. It says that this is right, or writes better code."""
    look = Template(LOOK).substitute(result=shown(result), rule=plan.rule, meaning=meaning)
    message, _ = await chat([*messages, {"role": "assistant", "content": plan.code}, {"role": "user", "content": look}], [form_tool(ResultIsRight), form_tool(WriteCode)])
    for call in message.get("tool_calls") or []:
        if call["function"]["name"] == "WriteCode":
            try:
                return WriteCode.model_validate_json(call["function"]["arguments"])
            except ValueError:
                return None  # Prism still checks the result
    return None


async def changed_data(plan: WriteCode, saved: list[SavedSpend], result: dict, known: set[float]) -> set[str]:
    """Run the same code on other amounts. An amount that stays the same was written into the code, and not looked up."""
    amounts = amounts_in(result, known)
    if not amounts or plan.needs != ["spends"]:
        return set()
    others = [spend if spend.amount is None else spend.model_copy(update={"amount": spend.amount * 3 + 1}) for spend in saved]
    try:
        after = amounts_in(await run_code(plan.code, await load_data(plan.needs, [], others), longest=LONGEST_FOR_SCREEN), known)
        return {amount for place, amount in amounts.items() if after.get(place) == amount}
    except ToolError:
        return set()  # it cannot tell


def amounts_in(value, known: set[float], place: str = "") -> dict[str, str]:
    """Every amount in rupees and its place in the result, but not zero, and not one that the person said."""
    if isinstance(value, (dict, list)):
        inside = value.items() if isinstance(value, dict) else enumerate(value)
        return {where: amount for key, one in inside if key != "rule" for where, amount in amounts_in(one, known, f"{place}.{key}").items()}
    found = re.findall(r"₹[\d,]*\d(?:\.\d+)?", str(value))
    return {f"{place}/{i}": amount for i, amount in enumerate(found) if float(amount[1:].replace(",", "")) not in known | {0}}


def shown(result: dict) -> str:
    """The result as the model sees it, with the weekday of each date."""
    text = json.dumps(with_weekday(for_model(result)), ensure_ascii=False)
    return text if len(text) <= LONGEST_LOOK else text[:LONGEST_LOOK] + " ... (cut here)"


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
    ends = {"highest": max(rows, key=amount_in), "lowest": min(rows, key=amount_in)} if len(rows) >= 3 else {}
    if len(rows) <= MOST_ROWS:
        return {**result, **ends}
    rest = {key: value for key, value in result.items() if key != "rows"}
    return {**rest, "rows_on_screen": len(rows), "first_rows": rows[:3], "last_rows": rows[-3:], **ends}


def all_the_same(result: dict) -> bool:
    """A loop that forgets to pick out one day gives every day the total of the week."""
    amounts = [amount_in(row) for row in rows_in(result)]
    return len(amounts) >= 3 and amounts[0] > 0 and len(set(amounts)) == 1


def check_rows(result: dict, show: str) -> dict:
    """Refuse a chart without numbers, and keep a long list short. The model sees how many there are in all."""
    on_screen = show != "words" and rows_in(result)
    if on_screen and (wrong := [row["value"] for row in on_screen if not re.fullmatch(r"-?₹?\d+(\.\d+)?( [a-zA-Z]+)?", str(row["value"]))]):
        raise ToolError(f"A chart needs a number as value in each row, like rupees(total), and not {wrong[0]!r}. label is the day or the name, and value is the amount that belongs to it.")
    short = {}
    for key, value in result.items():
        most = MOST_ON_SCREEN if on_screen and key == "rows" else MOST_ROWS
        if isinstance(value, (list, dict)) and len(value) > most:
            short[f"number_of_{key}"] = len(value)
            value = value[:most] if isinstance(value, list) else dict(list(value.items())[:most])
            key = f"first_{most}_{key}"
        short[key] = value
    return short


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
    best, charts, best_score, plan = None, [], 0, None
    for round_number in range(1, MOST_ROUNDS + 1):
        better, result = None, None
        try:
            plan = plan or await fill_form(messages, WriteCode)
            limits = {"longest": LONGEST_FOR_SCREEN}  # check_rows keeps it short if it is not for the screen
            result = await read_data(plan, saved, **limits)
            if plan.show == "words" and result.get("title") and rows_in(result):
                plan.show = "chart"  # only a chart or a table has a title and rows
            result = check_rows(result, plan.show)
            if round_number < MOST_ROUNDS and all_the_same(result):
                raise ToolError("every row has the same amount. Does the loop take only the spends of that one day or category? If they are really the same, call it again.")
            result = {"rule": plan.rule, **result}
            chances, better, typed = await asyncio.gather(
                check_result(text, meaning, plan, result), look_at_result(messages, meaning, plan, result), changed_data(plan, saved, result, known))
            if typed:
                raise ToolError(f"{', '.join(sorted(typed))} stayed the same when we changed the amounts in the data. So it is written into the code. Where do you know it from? Let the code find it.")
            if chances["looked_up"] < LOOKED_UP:
                raise ToolError("the code seems to have facts about their purchases written into it. Where do you know them from? Let the code find them in the data.")
            score = min(chances["own"], chances["ours"])
            if score > best_score or (score >= RIGHT and not better):
                best, charts, best_score = result, draw(result, plan.show), score
            if score >= RIGHT and not better:
                break
            problem = f"A checker compared it with what they want and gave {chances['ours']:.2f} of 1. Your own check got {chances['own']:.2f}. Look for what does not fit: the rule, the counting, the days, or what is left out."
        except ToolError as error:
            problem = f"It did not work: {error}"
        ran = f"The rule was: {plan.rule}\nThe result was: {shown(result)}\n" if plan and result else ""
        messages += [{"role": "assistant", "content": plan.code if plan else "(no code)"}, {"role": "user", "content": f"{ran}{problem}\nCall WriteCode again, with better code."}]
        plan = better
    if best_score < SHOW:
        return not_sure

    # 3. Words from the model, numbers from the code, and then the guard lines
    how = best.pop("rule")
    best = with_weekday(for_model(best))
    facts = f"{meaning} Code read the data ({how}) and gave: {json.dumps(best, ensure_ascii=False)}"
    on_screen = f"\nThe app shows the rows as a {plan.show} above your answer. Say in one sentence what stands out." if charts else ""
    messages = [
        {"role": "system", "content": load_prompt("reply", guard=load_prompt("guard", language=speaks))},
        {"role": "user", "content": "Chat history:\n" + "\n".join(chat_so_far) + f"\n\nNow they say: {text}\nWhat they want: {meaning}\nHow it was worked out, only for you: {how}\nResult 1: {json.dumps(best, ensure_ascii=False)}{on_screen}\nWrite the answer."},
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
