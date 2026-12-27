"""The update flow. It only runs after Prism gave access. It changes nothing by itself: it makes cards, and the person confirms them."""
import json
import re

from fastapi import HTTPException

from app.harness.data_tools import MEANING, READ_SCHEMA, about_list, run_read_data
from app.harness.judge import LANGUAGES, OUR_SENTENCE, UNSURE, fill_in, judge, pick_best
from app.harness.list_tools import LIST_SCHEMAS, LIST_TOOLS, MOST_CHOICES, Cards, run_list_tool
from app.harness.loop import numbers_in
from app.prompts import fixed_sentence, load_prompt
from app.schemas.entry import ChatLine, SavedSpend
from app.services.fixes import numbers_said
from app.services.sarvam_gateway import ask_prism, chat

MAX_TURNS = 5
SCHEMAS = [READ_SCHEMA, *LIST_SCHEMAS]
MOST_REMINDERS = 2

SMALL_WORDS = {"", "the", "a", "for", "with", "of", "to", "and", "on", "in", "my", "at"}
NAMED = 0.12  # Prism gave the right item at least 0.18 in nine languages, and a wrong one at most 0.07
# The model can find only the first of two movie tickets, and not say that there is another one
WHICH_ONE = {
    "which": "Does message say which one of several expenses it means, for example by its day, place or price?",
    "detail": "Does message name a day, a date, a place, a person or an old price of the expense?",
}
SAYS_WHICH = 0.25  # measured on 14 messages: 0.39 or more if they say it, 0.16 or less if not
NOT_ASKED = 0.3  # below this, Prism says that the person did not ask for this function


def words(text: str) -> set[str]:
    return {word.rstrip("s") for word in re.findall(r"\w+", text.lower())}


def not_clear(number: int, cards: Cards, listings: list[list[int]], changing: set[int]) -> str | None:
    """Plain code checks that a change is about the right spend. Gives back what is wrong, or None."""
    found = [listing for listing in listings if number in listing]
    if not found:
        if number in cards.just_before:
            return None
        this = cards.saved[number - 1]
        listings.append([other for other, spend in enumerate(cards.saved, start=1) if (spend.item, spend.date_posted) == (this.item, this.date_posted)])
        return f"You did not look up number {number}. It is {this.item} for {this.amount} rupees on {this.date_posted}. If that is the one they mean, make the same call again. If not, find it with read_data."
    this = cards.saved[number - 1]
    fit = {other for other in min(found, key=len) if cards.saved[other - 1].item == this.item}
    if fit <= changing:
        return None  # one, or all of them

    def details(spend: SavedSpend) -> set[str]:
        return words(f"{spend.brand or ''} {spend.description or ''} {spend.amount or ''} {spend.quantity or ''}")

    others = set().union(*(details(cards.saved[other - 1]) for other in fit - {number}))
    if words(cards.text) & (details(this) - others - SMALL_WORDS):
        return None  # they named something that only this spend has
    return f"More than one {this.item} fits: numbers {sorted(fit)}. If they said both or all, change every one, one call each. If not, call ask_which with these numbers and the same change."


def unnamed(number: int, cards: Cards, about: dict[str, bool]) -> str:
    """What to ask Prism before a change to this spend, or "" if it is clear that they mean it."""
    if about["replied"] or (about["last_one"] and number == cards.last):
        return ""
    spend = cards.saved[number - 1]
    named = {word for word in words(f"{spend.item} {spend.brand or ''} {spend.description or ''}") - SMALL_WORDS if not word.isdigit()}
    if words(cards.text) & named:
        return ""
    return f"Does a word in message mean {spend.item}, in any language or script?"


async def refused(text: str, just_before: list[str], calls: list[dict], cards: Cards, listings: list[list[int]],
                  about: dict[str, bool], approved: set[str]) -> dict[str, str]:
    """The calls that must not run, and why. Code checks what it can, and Prism gets one exact question for each of the rest."""
    reasons, questions = {}, {}
    numbers = {call["id"]: number_in(call["function"]["arguments"]) for call in calls if call["function"]["name"] in ("change_spend", "delete_spend")}
    changing = {number for number in numbers.values() if number} | cards.changing()
    for call in calls:
        name, call_id = call["function"]["name"], call["id"]
        question = f"Does message say that the person bought or paid for {item_in(call)}, as something new?" if name == "add_spend" else ""
        if name in ("change_spend", "delete_spend", "ask_which") and not about["changes"]:
            reasons[call_id] = "They did not ask to change or remove anything. If they told about a new purchase, call add_spend. If not, call no function."
        elif name == "ask_which" and (unknown := not_found(call, cards, listings)):
            reasons[call_id] = f"You did not look up {unknown}. Find the spends that fit with read_data first, and use their numbers."
        elif numbers.get(call_id) and numbers[call_id] <= len(cards.saved) and (problem := not_clear(numbers[call_id], cards, listings, changing)):
            reasons[call_id] = problem
        elif numbers.get(call_id) and numbers[call_id] <= len(cards.saved):
            if question := unnamed(numbers[call_id], cards, about):
                questions[call_id] = question
        elif question and question not in approved:
            questions[call_id] = question
    twins = {call_id: same_item(number, cards, changing) for call_id, number in numbers.items()
             if number and number <= len(cards.saved) and call_id not in reasons and not about["replied"] and number not in cards.just_before}
    twins = {call_id: others for call_id, others in twins.items() if others}
    if not questions and not twins:
        return reasons
    try:
        chances = await ask_prism({"just_before": just_before, "message": text}, {**{f"q{i}": question for i, question in enumerate(questions.values())}, **(WHICH_ONE if twins else {})})
    except HTTPException as error:
        if error.status_code == 402:
            raise
        return reasons  # the person still confirms every card
    if twins and max(chances[name] for name in WHICH_ONE) < SAYS_WHICH:
        for call_id, others in twins.items():
            listings.append(others)
            reasons[call_id] = f"The list has more than one {cards.saved[numbers[call_id] - 1].item}, and they did not say which one. Call ask_which with the numbers {others} and the same change."
    for i, (call_id, question) in enumerate(questions.items()):
        changes_one = call_id in numbers
        if chances[f"q{i}"] >= (NAMED if changes_one else NOT_ASKED):
            approved.add(question)
        elif changes_one:
            last = f" If they go on about the last expense, that is number {cards.last}." if about["last_one"] and cards.last else ""
            reasons[call_id] = f"They did not name {cards.saved[numbers[call_id] - 1].item}, so do not guess.{last} Otherwise call ask_person, and ask which expense they mean, naming the one or two that fit best."
        else:
            reasons[call_id] = "The person did not ask for this. Use another function, or explain in words without numbers."
    return reasons


def same_item(number: int, cards: Cards, changing: set[int]) -> list[int]:
    """All the spends with this item, the newest ones, if there are more than what they are changing."""
    all_of_them = [other for other, spend in enumerate(cards.saved, start=1) if spend.item == cards.saved[number - 1].item]
    return [] if set(all_of_them) <= changing else all_of_them[-MOST_CHOICES:]


def not_found(call: dict, cards: Cards, listings: list[list[int]]) -> list[int]:
    """The numbers in ask_which that no code found."""
    try:
        numbers = [int(number) for number in json.loads(call["function"]["arguments"]).get("numbers") or []]
    except (ValueError, TypeError, AttributeError):
        return []  # the function itself says what is wrong
    return sorted(set(numbers) - cards.just_before - set().union(*listings))


def item_in(call: dict) -> str:
    try:
        return str(json.loads(call["function"]["arguments"]).get("item"))
    except (ValueError, AttributeError):
        return "it"  # the function itself says what is wrong


def number_in(arguments: str) -> int | None:
    try:
        number = json.loads(arguments).get("number")
        return int(number) if number and int(number) > 0 else None
    except (ValueError, TypeError, AttributeError):
        return None  # the function itself says what is wrong


async def run_once(messages: list[dict], text: str, saved: list[SavedSpend], just_before: list[str], known: set[float], about: dict[str, bool], recent_numbers: list[int], used_before: set[float], may_ask: bool, temperature: float) -> dict:
    """One try. It changes nothing by itself: it gives back cards and an answer."""
    cards = Cards(text, saved, just_before=set(recent_numbers), last=recent_numbers[-1] if recent_numbers else 0)
    offered = {"add_spend"}  # the model gets only the functions that it got access for
    if about["changes"]:
        offered |= {"read_data", "change_spend", "delete_spend", "ask_which"}
    if may_ask:
        offered.add("ask_person")
    schemas = [schema for schema in SCHEMAS if schema["function"]["name"] in offered]
    results, facts = [], []
    done_before, approved, listings = set(), set(), []
    used = used_before  # numbers they said that are already in a function or on an old card
    reminders, looked = 0, False

    def finish(answer: str | None) -> dict:
        return {"answer": answer, "charts": [], "facts": facts, "entries": cards.entries, "fixes": cards.fixes, "question": cards.question, "missed": (missed_prices(text, cards) & about["scope"]) - used if about["adds"] else set()}

    for _ in range(MAX_TURNS):
        try:
            message, _ = await chat(messages, schemas, temperature)
        except HTTPException:
            if cards.entries or cards.fixes:
                return finish(None)  # keep what is ready
            raise
        calls = message.get("tool_calls")
        said = (message.get("content") or "").strip()

        if not calls:
            messages.append({"role": "assistant", "content": said})
            has_cards = bool(cards.entries or cards.fixes)
            missed = (missed_prices(text, cards) & about["scope"]) - used if has_cards or about["adds"] else set()
            if missed and reminders < MOST_REMINDERS:
                reminders += 1
                messages.append({"role": "user", "content": f"You did not use {', '.join(f'{n:g}' for n in sorted(missed))} from what they said. That is on no card. If it is a new purchase, call add_spend. If it is a change, call change_spend. If it is neither, reply again."})
                continue
            if has_cards and (not looked or re.fullmatch(r"\W*DONE\W*", said, re.I)):
                return finish(None)  # the cards say it all
            answer, problem = fill_in(re.sub(r"\s*\bDONE\b\W*$", "", said), results, known)
            if said and not problem:
                return finish(answer)
            messages.append({"role": "user", "content": problem or "Write the answer."})
            continue

        messages.append({"role": "assistant", "content": message.get("content") or "", "tool_calls": calls})
        reasons = await refused(text, just_before, calls, cards, listings, about, approved)
        for call in calls:
            name, arguments = call["function"]["name"], call["function"]["arguments"]
            if call["id"] in reasons:
                result = {"error": reasons[call["id"]]}
            elif (name, arguments) in done_before:
                result = {"error": "You already made this exact call. Change it, or finish."}
            elif name in LIST_TOOLS:
                result = run_list_tool(name, arguments, cards)
                if "error" not in result and (problem := check_question(cards, name, results, known)):
                    result = {"error": problem}
            elif name == "read_data":
                result = await run_read_data(arguments, saved)
                if "error" not in result:
                    looked = True
                    listings.append(sorted(spends_in(result)))
                    facts.append(f"{name} {arguments} gave {json.dumps(result, ensure_ascii=False)}"[:4000])
            else:
                result = {"error": f"There is no function named {name}"}
            if call["id"] not in reasons:
                done_before.add((name, arguments))
            if "error" not in result:  # only what worked gets a number, so {1.total} is always the first real result
                results.append(result)
                result = {"result": len(results), **result}
                if name not in LIST_TOOLS:
                    used = used | numbers_in(arguments)
            messages.append({"role": "tool", "tool_call_id": call["id"], "content": json.dumps(result, ensure_ascii=False)})
        if cards.question:
            return finish(None)  # wait for what they say
    return finish(None)


def spends_in(result) -> set[int]:
    """The numbers of the spends that the code found."""
    if isinstance(result, list):
        return set().union(*map(spends_in, result))
    if not isinstance(result, dict):
        return set()
    here = {int(value) for key, value in result.items() if str(key).lower().endswith("number") and str(value).isdigit()}  # also auto_number
    return here.union(*map(spends_in, result.values()))


def check_question(cards: Cards, name: str, results: list[dict], known: set[float]) -> str | None:
    """A question to the person may not have made-up numbers either."""
    if name == "ask_person":
        cards.question, problem = fill_in(cards.question, results, known)
        if problem:
            cards.question = None
        return problem
    if name == "ask_which" and cards.fixes[-1].get("question"):
        filled, problem = fill_in(cards.fixes[-1]["question"], results, known)
        cards.fixes[-1]["question"] = None if problem else filled  # the card works without it
    return None


def missed_prices(text: str, cards: Cards) -> set[float]:
    """Numbers they said that are on no card, because the model may have lost a purchase."""
    used = numbers_said(json.dumps([[entry.model_dump(mode="json") for entry in cards.entries], [fix["changes"] for fix in cards.fixes]], default=str))
    for spend in cards.saved:
        if any(spend.id in fix["ids"] for fix in cards.fixes):
            used |= {float(n) for n in (spend.quantity, spend.amount, spend.per_unit_cost) if n is not None}
    return numbers_said(text) - used


async def update_list(text: str, scope: str, said: str, what: str, access: dict[str, bool], saved: list[SavedSpend], recent: list[ChatLine], before: list[str], today: str, language: str, known: set[float], replied: bool, may_ask: bool) -> dict:
    """Makes the cards for what Prism gave access to."""
    just_before = [line.text for line in recent[-4:]] or ["nothing"]
    speaks = LANGUAGES.get(language, "the language of what they said")
    messages = [
        {"role": "system", "content": load_prompt("update", today=today, meaning=MEANING["spends"], python=load_prompt("python"), language=speaks)},
        {"role": "user", "content": "\n".join([about_list(saved), "Just before:", *[f"- {line}" for line in before], "", said, f"You have access to do this: {what}"])},
    ]
    number_of = {spend.id: number for number, spend in enumerate(saved, start=1)}
    recent_numbers = [number_of[line.id] for line in recent if line.id in number_of]
    used_before = numbers_in(" ".join(line.text for line in recent if line.id)) if replied else set()
    about = {**access, "replied": replied, "scope": numbers_said(scope)}
    best = await pick_best(
        lambda temperature: run_once(list(messages), text, saved, just_before, known, about, recent_numbers, used_before, may_ask, temperature),
        lambda one: judge(one, text, just_before, today, language),
    )
    if best["question"] or not may_ask:
        return best
    if best["missed"]:
        best["question"] = fixed_sentence("missed", language, numbers=", ".join(f"{number:g}" for number in sorted(best["missed"])))
    elif best["answer"] and best.get("score", 1) < UNSURE and not best["entries"] and not best["fixes"] and best["score"] != OUR_SENTENCE:
        best.update(answer=None, question=fixed_sentence("not_sure", language))
    return best
