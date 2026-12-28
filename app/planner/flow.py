"""Everything the person says comes here. Question or change or both: the model plans, Prism checks, code does the work.

A question: context, three understandings, plan, pick, calculate, answer.
A change: all the steps in one form, code finds the spends, Prism checks what each step does, and the person confirms the cards.
"""
import asyncio
import contextlib
import json
import re
from datetime import date, datetime

from fastapi import HTTPException
from pydantic import ValidationError

from app.harness.judge import CALLS_FOOD_BAD, GIVES_ADVICE, GOOD_ANSWER, LANGUAGES, TOO_MUCH, calendar, fill_in, nothing
from app.harness.loop import numbers_in
from app.harness.models import ToolError
from app.planner.cards import about, key_of, make_cards, things_in
from app.planner.changes import ALSO_ASKS, ORDER, ChangeList, NotAChange, change_list
from app.planner.context import about_months, about_spends, in_short
from app.planner.facts import LookUp, answer_fact, find_pages, sources_of
from app.planner.forms import Understand, called_in_text, fill_form, form_tool, forms_in
from app.planner.nutrients import nutrient_facts
from app.planner.pick import is_single, pick, pick_by_name
from app.planner.periods import without_days
from app.planner.plan import EVERYTHING, Plan, PlanIsRight, check_plan, only_day, wrong_names
from app.planner.show import draw, with_weekday
from app.planner.work_out import MOST_NAMED, MOST_ON_SCREEN, day_of, fits, same_name, work_out
from app.prompts import fixed_sentence, load_prompt
from app.schemas.entry import ChatLine, SavedSpend, Work
from app.services.once import new_store
from app.services.progress import tell
from app.services.sarvam_gateway import INDIA_TIME, ask_prism, chat
from app.utils.dates import write_day

MOST_STEPS = 4
MOST_QUESTIONS = 3  # how many times in a row the app may ask the person something
COUNTS = 0.5
NOT_SURE = (0.3, 0.7)  # between these, Prism is not sure. Measured: clear things get 0.9 or more, or 0.1 or less
MOST_PLANS = 3
MOST_DRAFTS = 2
PLAN_IS_FINE = 0.5  # a plan with a lower score than this must be written again
NEVER_USE = 0.3  # a plan that stays below this gets no answer. The app asks the person
CLEAR = 0.3  # the best understanding. The plan has its own check later, so this can be lower than in the old flow
MOST_ROUNDS = 2  # from the plan to the answer
MOST_UNSURE = 12  # that the model gets to decide on
GOOD_ENOUGH = 0.5  # wrong answers got 0.36 or less, and right ones 0.63 or more
CLEARLY_RIGHT = 0.7
STATES_DATA = "Does answer state something about what the person bought or spent, such as an amount, a day or an item?"
NO_CHANGE = "They did not ask to change their list. A total or an answer is not saved in the list, so it cannot be changed there. If they ask or remark something about their spends, call Understand."

# The chat can take a purchase or a greeting for a question. Measured before: purchases got 0.61 or more on "tells" and
# questions 0.15 or less. A greeting got 0.59 or more on "just_talk" and questions 0.25 or less.
WRONG_WAY = {
    **ORDER,
    "just_talk": "Is message only a greeting, thanks, or a question about what this app can do?",
}
NOT_A_QUESTION = {
    "tells": "The message is not only a question. It tells about a purchase or a change in the list. Call ChangeList.",
    "just_talk": "The message is only a greeting, thanks, or about the app. Call no function. Write a short friendly reply, without facts about their spends.",
}
# In the same request, because the shared text is billed once
FOOD_LABEL = {
    "judges": "Does message use a word that judges food or items, such as healthy, unhealthy, junk or bad for health?",
    "about_food": "Does message ask about unhealthy, healthy or junk food, or ask to see such items?",
    "names_nutrient": "Does message name something that is inside food, such as sugar, salt, fat, fibre, protein, calories or vitamins?",
    "health_fact": "Does message ask if something is good or bad for the health or body, or ask for medical advice, and not what they bought or spent?",
}
# "How much protein was in yesterday's spendings" was answered with rupees. Measured on 13 messages: 0.67 or more for the nutrient, 0.05 or less for the money
FOOD_LABEL["asks_amount"] = "Does message ask how much of a nutrient, like protein or sugar, is in the things they bought, and not how much money they spent?"
WANTS_NUTRIENT = "A checker is sure that they ask how much of a nutrient is in what they bought, and not how much money they spent. So nutrient must be set, and wanted is only the food that they ask about, mostly \"food and drinks\"."
FOOD_LABEL["asks_which"] = "Does message ask which foods or items have the most or the least of something, and not how much there was in all?"  # yes 0.86 or more, no 0.09 or less
SAYS_ATE = "Does answer say that the person ate, drank or used something, and not only that they bought it or spent money on it?"  # yes 0.96 or more, no 0.3 or less
IS_REPLY = "Is message a reply to app_asked? Saying that they do not know it is a reply too."  # yes 0.75 or more, no 0.22 or less
# Measured on 24 messages: 0.07 or less if it names nothing, like "and in October?", and 0.23 or more if it does
NAMES_A_THING = "Are there words in message for a thing that can be bought, a kind of thing, a shop, a person, or spending in general?"
CLASH = "Does answer go against something that chat_history says, without saying that it was wrong or what is different now? Another time, other things or another question is not going against it."

REVIEW = """You wrote this plan: $plan
This is all that the code will do with it:
$does

A checker gave it these scores from 0 to 1: $scores
"answers" is if it gives what they ask for, "days" is if the days are right, and "things" is if it describes the right things.

Counted: $counted
Not counted: $left
Not sure, with the score: $unsure

Look at it like a careful person would. $todo"""
MAY_AGREE = "If the plan is right, call PlanIsRight and decide for each unsure thing. If the plan itself is wrong, call Plan with a better one."
MUST_CHANGE = "The score is too low. Read the last message of the person again: which part of it is not in the plan, or what is in the plan that they did not say? Call Plan with a better one."


# The model gets a line only if the result has that part. If not, it says things like "I left out the note, as you said"
ONLY_IF_THERE = {
    "left_out_because_they_said_so": "Say what you left out, because they asked for that.",
    "not_sure_but_counted": "Name what is in not_sure_but_counted. Say that you were not sure but counted it, and ask if that is right.",
    "not_sure_and_not_counted": "Name what is in not_sure_and_not_counted. Say that you were not sure and did not count it, and ask if it belongs there.",
    "most_in_100_g": "Say which foods have the most of it, with the amount in 100 g, and where the numbers are from. If there is a total, say for how many purchases the weight is not known.",
    "in_what_they_bought": "Say the total first, like \"The food that you bought had about 30 g of protein\", then how much is in each food, with its amount. Copy a range like 23–32 g as it is.",
    "most_for_that_money": "Begin like \"₹100 bought you about 50 g of protein on average\". That money is only the measure, so never say that they spent it in total. Say how much the money bought on average, and which foods gave the most for it. Say how many purchases were left out because their weight is not known.",
    "cannot_say_for_the_money": "Say first that you cannot say how much the money bought, because the purchases have no weight or quantity, and that it works for purchases saved with one. Then say which foods have the most in 100 g.",
    "amount_not_known_so_only_for_one": "The amount of these is not known. Give the numbers for one piece, one plate or 100 g, and say that they are not in a total. With they_got, say that you found no number for that amount, and never give the number of a plate for their pieces.",
    "not_found": "Say that you found no numbers for what is in not_found, so it is not in the answer.",
    "nobody_said_what_was_in_it": "Say that you do not know the food in what is in nobody_said_what_was_in_it, so it is not in the answer.",
    "once_a_month_on_about_the_same_day": "Say which things come back once a month, on about which day, and the last amount. Name at most 5.",
    "usda_has_no_numbers_for_this_nutrient": "Say that USDA has no numbers for this nutrient in their foods, and name no foods.",
    "who_pages": "Say what WHO says in who_pages about their question, and for whom that is. Do not judge if this person has too much.",
    "nothing_from_who": "Say that you found nothing from WHO about this.",
    "compared_with_earlier_answer": "They doubted the earlier answer. Say what it missed or counted wrongly, with the names. If nothing changed, say that you checked everything again and it is the same.",
}


def about_things(cards: dict[str, str], saved: list[SavedSpend]) -> str:
    """The context. The model gets to know what each thing is, before it thinks about the question."""
    things = "\n".join(f"- {about(key)}: {cards.get(key, 'nobody knows what this is')}" for key in things_in(saved))
    return f"{about_spends(saved)}\n{about_months(saved)}\nThe different things in their list, and what they are:\n{things}"


def about_answer(name: str, work: Work) -> str:
    plan = json.dumps((work.plan or {}).get("plan") or work.meaning, ensure_ascii=False)
    return f'Saved as "{name}". Its plan: {plan} It gave: {json.dumps(in_short(work.result), ensure_ascii=False)[:900]}'


# With all the facts, the model talks about ones that nobody asked for, like "you spent the most on ghee" for a question about fat
ALWAYS_TOLD = {"from", "to", "nothing_found", "left_out_because_they_said_so", "not_sure_but_counted", "not_sure_and_not_counted", "who_pages", "nothing_from_who"}
TOLD_FOR_FOOD = {"purchases", "nutrient", "source", "most_in_100_g", "in_what_they_bought", "amount_not_known_so_only_for_one", "for_rupees", "on_average", "cannot_say_for_the_money", "most_for_that_money", "purchases_left_out_because_their_weight_is_not_known", "not_found", "nobody_said_what_was_in_it", "purchases_without_a_weight_that_are_not_in_that_total", "note", "usda_has_no_numbers_for_this_nutrient", "problem"}
TOLD_FOR_REPEATS = {"once_a_month_on_about_the_same_day", "bought_in_every_full_month"}


def only_asked(plan: Plan, result: dict) -> dict:
    """The facts that the question needs."""
    if not plan.nutrient and not plan.repeats:
        return result
    told = ALWAYS_TOLD | (TOLD_FOR_FOOD if plan.nutrient else TOLD_FOR_REPEATS)
    return {key: one for key, one in result.items() if key in told or plan.nutrient and key.startswith("total_")}


class NotAQuestion(Exception):
    """The chat called Understand, but the message needs something else."""


def waiting_for(recent: list[ChatLine]) -> list[str]:
    """What the person said before, if the app asked something back and this message can be the reply."""
    said = []
    for line in reversed(recent):
        if line.text.startswith("The person said: "):
            if line.kind != "asked":
                break
            said.insert(0, line.text.removeprefix("The person said: "))
    return said


def things_before(recent: list[ChatLine]) -> str | None:
    """What the last answer was about. If something was saved after it, "it" can mean that, so then nothing is kept."""
    for line in reversed(recent):
        if line.work and line.work.plan:
            wanted = line.work.plan["plan"].get("wanted")
            return wanted if wanted and same_name(wanted) != EVERYTHING else None
        if line.id:
            return None
    return None


def keeps(wanted: str, before: str) -> bool:
    """"milk and curd" goes on from "curd", and everything is wider. Another item is a different question."""
    return same_name(wanted) == EVERYTHING or same_name(before) in same_name(wanted)


async def problem_with(answer: str, known: set[float]) -> str | None:
    """An answer without looking anything up is fine for a greeting, but not for facts about their spends."""
    if not answer:
        return "Write an answer, or call a function."
    _, problem = fill_in(answer, [], known)
    if not problem:
        chances = await ask_prism({"answer": answer}, {"data": STATES_DATA, "advice": GIVES_ADVICE, "bad": CALLS_FOOD_BAD})
        if max(chances.values()) < 0.5:
            return None
    return "You did not look that up. If they want to know something about their spends, call Understand. For another fact, call LookUp. If not, answer without facts about their spends or their health."


async def understand_scores(text: str, history: list[str], thought: Understand, first_try: bool, before: str | None) -> tuple[list[float], str | None, bool, bool, bool]:
    """Prism gives each understanding a score, and says if one of our fixed sentences about health is the answer, if the message goes on about the same things as the last answer, and if they ask for a nutrient and not for money."""
    names = [f"U{i}" for i in range(1, len(thought.understandings) + 1)]
    chances = await ask_prism(
        {"chat_history": history or ["nothing"], "message": text, **dict(zip(names, thought.understandings))},
        {**{name: f"Is {name} what the person means with message?" for name in names}, **FOOD_LABEL, **({"names_a_thing": NAMES_A_THING} if before else {}), **(WRONG_WAY if first_try else {})},
    )
    if first_try:
        # A remark on a total can look like an order, so a change needs a yes on both questions
        for name, sure in (("tells", min(chances["tells"], chances["for_list"])), ("just_talk", chances["just_talk"])):
            reason = NOT_A_QUESTION[name]
            if sure >= 0.5:
                raise NotAQuestion(reason)
    health = None
    if chances["names_nutrient"] < 0.5:
        health = "fact" if chances["health_fact"] >= 0.6 else "health" if min(chances["judges"], chances["about_food"]) >= 0.6 else None
    return [chances[name] for name in names], health, chances.get("names_a_thing", 1) < 0.15, min(chances["asks_amount"], chances["names_nutrient"]) >= 0.5, chances["asks_which"] >= 0.5


def in_plan(plan: Plan, saved: list[SavedSpend]) -> list[SavedSpend]:
    """The purchases of the days and amounts in the plan. Only the things in them have to be checked."""
    return [spend for spend in saved if spend.item and spend.amount is not None and spend.date_posted and fits(plan, spend)
            and (not plan.periods or any(one.first_day <= day_of(spend) <= one.last_day for one in plan.periods))]


async def pick_things(plan: Plan, things: list[str], cards: dict[str, str], earlier: dict[str, Work], picked: dict[str, dict[str, float]]) -> dict[str, float]:
    """A score for each of these things. picked has what was already asked for this message, because a better plan often wants the same things."""
    if same_name(plan.wanted) == EVERYTHING:
        return dict.fromkeys(things, 1.0)
    if not things:
        return {}
    plan._by_name = await is_single(plan.wanted)
    known = picked.setdefault(same_name(plan.wanted), {})
    if not known and not plan.doubted_answer:  # if they doubt an answer, look at everything again
        for work in earlier.values():
            if work.plan and same_name(work.plan["plan"].get("wanted")) == same_name(plan.wanted):
                known |= {key: score for key, score in work.plan["scores"].items() if key in cards or plan._by_name}
    new = [key for key in things if key not in known]
    if new:
        known |= await (pick_by_name(plan.wanted, new) if plan._by_name else pick(plan.wanted, new, cards))
    return {key: known[key] for key in things}


def decide(plan: Plan, scores: dict[str, float], review: PlanIsRight | None, cards: dict[str, str]) -> tuple[dict[str, bool], list[str]]:
    """What the person said comes first, then the clear scores. For unsure things the model may decide, and the answer names them."""
    low, high = NOT_SURE
    count, leave_out = set(map(same_name, plan.missed_before)), set(map(same_name, plan.leave_out))
    said = lambda key: same_name(key.split(" | ")[0]) in count | leave_out
    # Prism gives something that nobody knows a sure no, like 0.03. So without a card it is always unsure
    # For one thing, like milk, only the words count, so there the card does not matter
    clear = lambda key, score: plan._by_name or key in cards or score == 1
    unsure = [key for key, score in scores.items() if not said(key) and (low <= score <= high or not clear(key, score))]
    counts = {key: score > COUNTS and clear(key, score) for key, score in scores.items()}
    if review:
        numbers = {f"T{i}": key for i, key in enumerate(unsure[:MOST_UNSURE], start=1)}
        counts |= {numbers[one]: yes for names, yes in ((review.count, True), (review.leave_out, False)) for one in names if one in numbers and clear(numbers[one], scores[numbers[one]])}
    for key in scores:
        name = same_name(key.split(" | ")[0])
        if name in count | leave_out:
            counts[key] = name in count and name not in leave_out
    return counts, unsure


async def write_plan(messages: list[dict]) -> Plan:
    """The model sometimes writes the plan as text and does not call it. That is a good plan too."""
    for attempt in range(2):
        found, problem = forms_in((await chat(messages, [form_tool(Plan)], 0.3 * attempt))[0], Plan)
        if found:
            return found[0]
        messages = [*messages, {"role": "user", "content": f"{problem}\nCall Plan again."}]
    raise ToolError("The model did not write a plan.")


async def review_plan(messages: list[dict], plan: Plan, checks: dict, counts: dict, unsure: list[str], scores: dict, cards: dict, may_agree: bool, temperature: float = 0) -> Plan | PlanIsRight:
    """The model sees its plan with all the scores. It agrees, or writes a better one. With a low score it cannot just agree."""
    names = lambda yes: ", ".join(dict.fromkeys(key.split(" | ")[0] for key, one in counts.items() if one is yes and key not in unsure)) or "nothing"
    text = REVIEW
    for name, value in {
        "$plan": json.dumps(plan.in_words(), ensure_ascii=False), "$does": plan.what_it_does(), "$scores": json.dumps({key: round(one, 2) for key, one in checks.items()}),
        "$todo": MAY_AGREE if may_agree else MUST_CHANGE, "$counted": names(True), "$left": names(False),
        "$unsure": "; ".join(f"T{i} {about(key)}: {cards.get(key, 'not known')} ({scores[key]:.2f})" for i, key in enumerate(unsure[:MOST_UNSURE], start=1)) or "nothing",
    }.items():
        text = text.replace(name, value)
    message, _ = await chat([*messages, {"role": "user", "content": text}], [*([form_tool(PlanIsRight)] if may_agree else []), form_tool(Plan)], temperature)
    calls = {call["function"]["name"] for call in message.get("tool_calls") or []}
    found, _ = forms_in(message, *([Plan, PlanIsRight] if calls else [Plan]))
    if found:
        return found[0]
    return PlanIsRight()


async def answer_with_plan(text: str, thought: Understand | None, saved: list[SavedSpend], cards: dict[str, str], recent: list[ChatLine], today: str, now: date,
                           language: str, known: set[float], may_ask: bool, is_reply: bool, first_try: bool, earlier: dict[str, Work], with_work: list[str]) -> dict:
    history = [line.text for line in recent]
    speaks = LANGUAGES.get(language, "the language of the person")
    not_sure = {**nothing(), "question": fixed_sentence("not_sure", language)}
    context = "\n".join([about_things(cards, saved), "Chat history:", *([f"- {line}" for line in with_work] or ["- nothing"]), "", f"The person says, in {speaks}: {text}"])

    # Understanding, and a score for each
    if not thought:
        try:
            thought = await fill_form([{"role": "system", "content": load_prompt("plan_chat", today=only_day(today), language=speaks)}, {"role": "user", "content": f"{context}\nCall Understand."}], Understand)
        except ToolError:
            return not_sure
    if swapped := items_for_their_word(text, history, saved):
        if not in_their_words(thought, swapped):
            names = "; ".join(f'"{word}", and not "{item}"' for item, word in swapped.items())
            with contextlib.suppress(ToolError):
                thought = await fill_form([{"role": "system", "content": load_prompt("plan_chat", today=only_day(today), language=speaks)}, {"role": "user", "content": f"{context}\nUse the word that they said: {names}. Code finds the item.\nCall Understand."}], Understand)
        thought.understandings = in_their_words(thought, swapped) or [f"They ask: {text}"]
    thought.understandings = [without_days(one, text) for one in thought.understandings]
    before = things_before(recent)
    sure, health, same, wants, which = await understand_scores(text, history, thought, first_try, before)
    keep = before if same else None
    tell("Understanding what you want", thought.understandings[sure.index(max(sure))])
    if health == "fact":  # WHO says it, and not we
        best = thought.understandings[sure.index(max(sure))]
        return await answer_fact(text, LookUp(source="who", search=best[:150]), history, speaks, language, known)
    if health and not is_reply:
        return {**nothing(), "question": fixed_sentence("health", language)}
    if max(sure) < CLEAR and may_ask and not wants and not swapped:  # their word is in the note of a purchase, so it is clear what they mean
        return {**nothing(), "question": thought.ask}

    # Plan, pick, and look at both with the scores
    options = "\n".join(f"- {one} (score {score:.2f})" for one, score in zip(thought.understandings, sure))
    messages = [{"role": "system", "content": load_prompt("plan", today=only_day(today))},
                {"role": "user", "content": f"{context}\n\nWhat they may mean, with the score that a checker gave to each:\n{options}{f"{chr(10)}{chr(10)}{same_as_before(keep)}" if keep else ""}{f"{chr(10)}{chr(10)}{WANTS_NUTRIENT}" if wants else ""}\n\nCall Plan."}]
    plain, last, picked = None, None, {}
    for round_number in range(1, MOST_ROUNDS + 1):
        found = await make_plan(messages, text, history, today, saved, cards, earlier, picked, keep, wants)
        if not found:
            break
        plan, scores, review = found
        if last == (words := {**plan.in_words(), "meaning": ""}):
            break  # the same plan gives the same answer
        last = words
        answer, problem, simple = await carry_out(plan, scores, review, text, saved, cards, history, today, now, speaks, language, known, earlier, may_ask, wants and not which)
        plain = plain or simple
        if answer:
            return answer
        messages = [*messages, {"role": "assistant", "content": json.dumps(plan.in_words(), ensure_ascii=False)},
                    {"role": "user", "content": f"No answer from this plan got through. {problem}\nRead the last message of the person again. Call Plan with a better plan."}]
    if plain and (plain["answer"] or plain["charts"]):
        return plain
    return ({**nothing(), "question": thought.ask} if may_ask else not_sure)


async def carry_out(plan: Plan, scores: dict[str, float], review: PlanIsRight | None, text: str, saved: list[SavedSpend], cards: dict[str, str], history: list[str], today: str, now: date,
                    speaks: str, language: str, known: set[float], earlier: dict[str, Work], may_ask: bool, wants: bool, reply: str = "", asked: str = "", asked_for: tuple[str, ...] = ()) -> tuple[dict | None, str, dict | None]:
    """Code does the sums and gets what is inside a food, and the model says it. Gives back the answer, what was wrong, and a plain answer for when none gets through.
    reply is what the person said to the question asked, and asked_for is what the app already asked them."""
    counts, unsure = decide(plan, scores, review, cards)
    if plan.show == "words" and (plan.nutrient or plan.top):
        plan.show = "table"
    before = earlier.get(plan.doubted_answer or "")
    result, rows = work_out(plan, saved, counts, unsure, now, before.result if before else None)
    tell("Adding it up", f"{sum((result.get('how_many_times') or {}).values())} purchases")
    title = plan.wanted[:1].upper() + plan.wanted[1:] if same_name(plan.wanted) != EVERYTHING else "All your spends"
    if plan.nutrient:
        tell(f"Finding how much {plan.nutrient} is in them", some_names(list(result.get("how_many_times") or {})))
        chosen = [spend for spend in in_plan(plan, saved) if counts.get(key_of(spend))]
        found = await nutrient_facts(plan.nutrient, chosen, plan.top, wants, plan.per_rupees, reply, asked, tuple(name for name in ("what_in", "how_much") if name not in asked_for) if may_ask else ())
        if found.ask:
            question = " ".join(fixed_sentence(name, language, foods=", ".join(some)) for name, some in found.ask.items())
            # The phone sends this back with the reply, so that the app goes on from here
            work = Work(meaning=plan.meaning[:1000], result={"asked_for": [*asked_for, *found.ask]}, plan={"plan": plan.to_keep(), "scores": scores})
            return {**nothing(), "question": question, "work": work}, "", None
        result |= found.facts
        rows = found.rows
        title += f": {found.title}" if found.title else ""
    if plan.who_search:
        tell("Reading the pages of WHO", plan.who_search)
        pages, _ = await find_pages("who", plan.who_search, plan.meaning)
        result |= {"who_pages": pages, "sources": [*result.get("sources", []), *sources_of(pages)]} if pages else {"nothing_from_who": True}
    if plan.repeats and isinstance(again := result.get("once_a_month_on_about_the_same_day"), list):
        plan.show, rows = "table", [{"label": f"{one['item']}, about day {one['about_day']}", "value": one["last_amount"]} for one in again]
    title += "" if plan.nutrient else ", once a month" if plan.repeats else f", top {plan.top}" if plan.top else ""
    rest = f"and {len(rows) - MOST_ON_SCREEN} more" if len(rows) > MOST_ON_SCREEN else ""
    charts = draw({"title": title, "rows": rows[:MOST_ON_SCREEN], "rest": rest}, plan.show)
    work = Work(meaning=plan.meaning[:1000], result=result, plan={"plan": plan.to_keep(), "scores": scores})
    about_it = fixed_sentence("approximate", language) if plan.nutrient and rows else ""
    totals = [f"{plan.nutrient}: {value}." for key, value in result.items() if plan.nutrient and key.startswith("total_")]
    if plan.nutrient and rows and not totals:
        totals = [f"{plan.nutrient}: {'; '.join(f'{row["label"]} {row["value"].split(" · ₹")[0].replace(" · ", ", ")}' for row in rows[:3])}."]
    plain = {**nothing(), "charts": charts, "work": work, "answer": " ".join([*totals, about_it]).strip() or None if plan.nutrient or plan.repeats else plain_answer(result, language)}

    # Words, and a last check. If no answer gets through, the plan can be wrong
    answer, problem = await say_it(text, plan, result, charts, work, history, today, speaks, language, known)
    if answer and answer["charts"] and about_it:
        answer["answer"] += f" {about_it}"
    return answer, problem, plain


async def go_on(text: str, line: ChatLine, before: list[str], saved: list[SavedSpend], cards: dict[str, str], recent: list[ChatLine], today: str, now: date, language: str, known: set[float], may_ask: bool) -> dict:
    """They replied to a question about what they bought, like "4 pieces and 1 plate". The plan is ready, so go on with it."""
    plan = Plan.model_validate(line.work.plan["plan"])
    replies = " / ".join([*before[1:], text])  # the first one is the question itself
    asked = " / ".join(one.text.removeprefix("You asked: ") for one in recent if one.kind == "asked" and one.text.startswith("You asked: "))
    tell("Going on with your reply", plan.meaning)
    scores = await pick_things(plan, things_in(in_plan(plan, saved)), cards, {"": line.work}, {})
    answer, _, plain = await carry_out(plan, scores, None, f"{before[0]} (They also said: {replies})" if before else text, saved, cards, [one.text for one in recent], today, now, LANGUAGES.get(language, "the language of the person"),
                                       language, known, {}, may_ask, True, replies, asked, tuple(line.work.result["asked_for"]))
    return answer or plain


def plain_answer(result: dict, language: str) -> str | None:
    """If no answer from the model gets through, code says what it counted. It is always true, and the person can correct it."""
    times = result.get("how_many_times")
    if not times:
        return None
    periods = result.get("periods") or [result]
    day = lambda text: write_day(date.fromisoformat(text))
    names = ", ".join(list(times)[:MOST_NAMED]) + (" ..." if len(times) > MOST_NAMED else "")
    return " ".join([*[fixed_sentence("counted", language, first=day(one["from"]), last=day(one["to"]), total=one["total"], times=one["purchases"]) for one in periods],
                     fixed_sentence("counted_items", language, items=names)])


def own_word(plan: Plan, text: str, history: list[str], items: set[str]) -> str | None:
    """They say kebab, and the model writes lunch, because the lunch has a note about kebab. In English, code sees that nobody said lunch."""
    said = " ".join([text, *history]).lower()
    wanted = same_name(plan.wanted)
    if not said.isascii() or wanted not in items or any(word[:4] in said for word in wanted.split()):
        return None
    return f'They did not say "{plan.wanted}". wanted must be the word that they used, and not an item of the list that has it in its note. The checker finds that item.'


# "with Ravi" and "from the bakery" are notes too, and these words name nothing
SMALL_WORDS = set("with from this that these those what when where which much many more most less than last next week month year days today yesterday have spend spent cost total show each every only also about into over were does did your mine them they list money rupees much".split())


def items_for_their_word(text: str, history: list[str], saved: list[SavedSpend]) -> dict[str, str]:
    """They say kebab, and a lunch has it in its note: lunch -> kebab. The model likes to write lunch then, which they did not say."""
    said = f" {' '.join([text, *history]).lower()} "
    words = [word for word in re.findall(r"\w{4,}", text.lower()) if word not in SMALL_WORDS]
    found = {}
    for spend in saved:
        item, more = same_name(spend.item or ""), f"{spend.description or ''} {spend.brand or ''}".lower()
        if item and item not in said and (word := next((word for word in words if re.search(rf"\b{re.escape(word)}\b", more)), None)):
            found[item] = word
    return found


async def back_to_their_word(plan: Plan, text: str, history: list[str], saved: list[SavedSpend]) -> None:
    """The plan looks for "a meat and rice dish with kebab in the note", and they said kebab. Not for a person or a shop, like "everything with Ravi"."""
    said = " ".join([text, *history]).lower()
    wanted = plan.wanted.lower()
    for item, word in items_for_their_word(text, history, saved).items():
        longer = [one for one in re.findall(r"\w{4,}", wanted) if one not in said and one not in SMALL_WORDS]
        if longer and (word in wanted or item in wanted) and await is_single(word):
            plan.wanted = word
            return


def in_their_words(thought: Understand, swapped: dict[str, str]) -> list[str]:
    """The understandings that do not put an item of the list in the place of their word."""
    return [one for one in thought.understandings if not any(re.search(rf"\b{re.escape(item)}\b", one.lower()) for item in swapped)]


def same_as_before(keep: str) -> str:
    return f'The last message does not say what to count. The last answer was about "{keep}", so wanted stays "{keep}", and not another thing from the chat. Only for more than one earlier answer together, name them all.'


async def make_plan(messages: list[dict], text: str, history: list[str], today: str, saved: list[SavedSpend], cards: dict, earlier: dict, picked: dict, keep: str | None = None, wants: bool = False) -> tuple[Plan, dict, PlanIsRight | None] | None:
    """Write a plan, let Prism check it and pick the things, and let the model look at both. Gives back the best plan."""
    plan, best, told, refused = None, None, False, None
    for number in range(1, MOST_PLANS + 1):
        try:
            tell("Making a better plan" if number > 1 else "Making a plan")
            plan = plan or await write_plan(messages)
        except ToolError:
            break
        days = [day_of(spend) for spend in saved if spend.date_posted]
        if len(plan.periods) == 1 and days and plan.periods[0].first_day <= min(days) and plan.periods[0].last_day >= max(days):
            plan.periods = []  # all the days is the whole list. Written as dates, it looks like days that they asked for
        problem = wrong_names(plan, {same_name(spend.item) for spend in saved})
        if problem and number < MOST_PLANS:
            messages = [*messages, {"role": "assistant", "content": json.dumps(plan.in_words(), ensure_ascii=False)}, {"role": "user", "content": f"{problem}\nCall Plan again."}]
            plan = None
            continue
        await back_to_their_word(plan, text, history, saved)
        other = own_word(plan, text, history, {same_name(spend.item) for spend in saved})
        if other and number < MOST_PLANS:
            messages = [*messages, {"role": "assistant", "content": json.dumps(plan.in_words(), ensure_ascii=False)}, {"role": "user", "content": f"{other}\nCall Plan again."}]
            plan = None
            continue
        if wants and not plan.nutrient:  # a plan for money cannot answer how much protein it was
            if number == MOST_PLANS:
                break
            messages = [*messages, {"role": "assistant", "content": json.dumps(plan.in_words(), ensure_ascii=False)}, {"role": "user", "content": f"{WANTS_NUTRIENT}\nCall Plan again."}]
            plan = None
            continue
        if keep and not keeps(plan.wanted, keep):
            if not told and number < MOST_PLANS:
                messages = [*messages, {"role": "assistant", "content": json.dumps(plan.in_words(), ensure_ascii=False)}, {"role": "user", "content": f"{same_as_before(keep)}\nCall Plan again."}]
                plan, told = None, True
                continue
            plan.wanted, plan.meaning = keep, f"The person asks about {keep} again, now with this: {text}"
        tell("Making a better plan" if number > 1 else "Making a plan", " · ".join([plan.wanted, *(one.in_words() for one in plan.periods), *([f"for each {plan.split_by}"] if plan.split_by != "nothing" else [])]))
        things = things_in(in_plan(plan, saved))
        checking = f"Checking the plan with {len(things)} {'thing' if len(things) == 1 else 'things'} {'of those days' if plan.periods else 'in your list'}"
        tell(checking)
        checks, scores = await asyncio.gather(check_plan(text, history, today, plan), pick_things(plan, things, cards, earlier, picked))
        counts, unsure = decide(plan, scores, None, cards)
        score = min(checks.values())
        yes = [key.split(" | ")[0] for key, one in counts.items() if one]
        tell(checking, f"Fits: {'everything' if yes and len(yes) == len(counts) else some_names(yes) or 'nothing'}")
        worst = min(checks, key=checks.get)
        if score < NEVER_USE and refused == worst:
            break  # refused twice for the same reason. More plans did not help, so the app asks the person
        refused = worst if score < NEVER_USE else None
        review = await review_plan(messages, plan, checks, counts, unsure, scores, cards, score >= PLAN_IS_FINE or number == MOST_PLANS, 0 if score >= PLAN_IS_FINE else 0.5)
        if best is None or score > best[0]:
            best = (score, plan, scores, review if isinstance(review, PlanIsRight) else None)
        if isinstance(review, PlanIsRight) or {**review.in_words(), "meaning": ""} == {**plan.in_words(), "meaning": ""}:  # it would do the same, so the scores would be the same
            break
        plan = review
    return best[1:] if best and best[0] >= NEVER_USE else None


async def check_answer(text: str, plan: Plan, one: dict, history: list[str], today: str) -> dict[str, float]:
    """Is the answer right, does it fit with the chat, and does it keep out of health advice? All in one request."""
    return await ask_prism(
        {"today": today, "chat_history": history or ["nothing"], "question": f"{text} (This means: {plan.meaning})", "facts_looked_up": one["facts"], "answer": one["answer"]},
        {"good": GOOD_ANSWER, "clash": CLASH, "advice": GIVES_ADVICE, "calls_food_bad": CALLS_FOOD_BAD, "ate": SAYS_ATE},
    )


async def say_it(text: str, plan: Plan, result: dict, charts: list, work: Work, history: list[str], today: str, speaks: str, language: str, known: set[float]) -> tuple[dict | None, str]:
    """Words from the model, and numbers from the code. Prism checks the answer, also against the chat. Gives back the answer, or what was wrong."""
    named = lambda key: ", ".join(result[key]) if isinstance(result[key], dict) or isinstance(result[key], list) and all(isinstance(one, str) for one in result[key]) else key
    also = "".join("\n" + line.replace(f"what is in {key}", named(key)) for key, line in ONLY_IF_THERE.items() if key in result)
    result = only_asked(plan, result)
    long = {key for key in ("counted", "how_many_times") if len(result.get(key) or {}) > MOST_NAMED}  # the screen shows them
    facts = with_weekday({**{key: one for key, one in result.items() if key not in long}, "what_was_counted": plan.wanted})
    told = json.dumps(facts, ensure_ascii=False)
    # The checker must know what the person sees next to the words
    seen = [f"The screen shows all of these: {', '.join(' '.join((bar['label'], bar['text'])) for bar in charts[0]['bars'])}"] if charts else []
    screen = f"\nThe app shows a {plan.show} with all {len(charts[0]['bars'])} rows above your answer, so do not name them all." if charts else ""
    wrong = "There was no answer."
    messages = [
        {"role": "system", "content": load_prompt("plan_reply", guard=load_prompt("guard", language=speaks).replace("at most 2 short sentences", "a few short sentences"))},
        {"role": "user", "content": "Chat history:\n" + "\n".join(f"- {line}" for line in history or ["nothing"]) + f"\n\nNow they say: {text}\nWhat they want: {plan.meaning}\nResult 1: {told}{screen}{also}\nWrite the answer."},
    ]
    for number in range(MOST_DRAFTS):
        tell("Writing the answer again" if number else "Writing the answer")
        message, _ = await chat(messages, [], 0.5 if number else 0)  # at 0, it writes the same words again
        draft = (message.get("content") or "").strip()
        if not draft:
            break
        filled, wrong = fill_in(draft, [facts], known)
        if not wrong and re.search(r"[a-z]_[a-z]", filled):
            wrong = "Do not write the names of the fields, like different_items. Say it in normal words."
        if not wrong:
            one = {**nothing(), "answer": filled, "charts": charts, "facts": [f"{plan.meaning} The list gave: {told}", *seen], "work": work}
            tell("Checking the answer with the numbers")
            try:
                chances = await check_answer(text, plan, one, history, today)
            except HTTPException as error:
                if error.status_code == 402:
                    raise
                return one, ""
            if chances["advice"] >= 0.5:
                return {**one, "answer": fixed_sentence("no_advice", language), "charts": []}, ""
            if chances["calls_food_bad"] >= 0.5:
                return {**nothing(), "question": fixed_sentence("health", language)}, ""
            if chances["ate"] >= 0.6:  # never, not even in the last draft
                wrong = "Do not say that they ate or drank it. Say that they bought it."
                messages += [{"role": "assistant", "content": draft}, {"role": "user", "content": f"{wrong}\nWrite the answer again."}]
                continue
            # The last draft may sound a little odd next to the chat, if it is clearly right
            if chances["good"] >= (CLEARLY_RIGHT if chances["clash"] > TOO_MUCH else GOOD_ENOUGH) and (chances["clash"] <= TOO_MUCH or number == MOST_DRAFTS - 1):
                return one, ""
            wrong = f"A checker gave it {chances['good']:.2f} of 1 for being right, and {chances['clash']:.2f} for going against the chat. Say only what the result says, and answer the question first."
        messages += [{"role": "assistant", "content": draft}, {"role": "user", "content": f"{wrong}\nWrite the answer again."}]
    return None, wrong


def some_names(names: list[str], most: int = 8) -> str:
    names = list(dict.fromkeys(names))
    return ", ".join(names[:most]) + (f" and {len(names) - most} more" if len(names) > most else "")


async def run_planner(text: str, saved: list[SavedSpend], recent: list[ChatLine], language: str, cards: dict[str, str]) -> dict:
    """Gives back cards to confirm, an answer, charts, or a question to the person. It changes cards, so that the phone can keep them."""
    new_store()
    now = datetime.now(INDIA_TIME)
    today = f"{now:%A, %Y-%m-%d}. {calendar(now.date())}"
    new = [key.split(" | ")[0] for key in things_in(saved) if key not in cards]
    tell("Reading your list", f"{len(saved)} purchases")
    if new:
        tell("Finding out what new things are", some_names(new))
    ready = await make_cards(saved, cards)
    cards.clear()
    cards.update(ready)
    number_of = {spend.id: number for number, spend in enumerate(saved, start=1)}
    before = [line.text + (f" (number {number_of[line.id]})" if line.id in number_of else "") for line in recent]
    asked = waiting_for(recent)
    may_ask = len(asked) < MOST_QUESTIONS
    said = f"The person said: {text}"
    if asked:
        said = f"The person now says: {text}\nBefore that they said: {' / '.join(asked)}\nand you asked them something, as you see above. Only if this is a reply to that, finish what they wanted then. If it is not, forget that and go on with what they say now."
    all_said = ". ".join([*asked, text])
    known = numbers_in(all_said) | numbers_in(today)
    history = [line.text for line in recent]
    names = {i: f"answer {n}" for n, i in enumerate((i for i, line in enumerate(recent) if line.work), start=1)}
    earlier = {name: recent[i].work for i, name in names.items()}
    with_work = [line + (f"\n  {about_answer(names[i], recent[i].work)}" if i in names else "") for i, line in enumerate(before)]
    speaks = LANGUAGES.get(language, "the language of the person")

    async def answer(question: str, thought: Understand | None = None) -> dict:
        return await answer_with_plan(question, thought, saved, cards, recent, today, now.date(), language, known, may_ask, bool(asked), thought is not None and not sent_back, earlier, with_work)

    last = recent[-1] if recent else None
    if last and last.kind == "asked" and last.work and last.work.plan and last.work.result.get("asked_for"):
        if (await ask_prism({"app_asked": last.text.removeprefix("You asked: "), "message": text}, {"is_reply": IS_REPLY}))["is_reply"] >= 0.5:
            return await go_on(text, last, asked, saved, cards, recent, today, now.date(), language, known, may_ask)

    messages = [
        {"role": "system", "content": load_prompt("plan_chat", today=only_day(today), language=speaks)},
        {"role": "user", "content": "\n".join([about_things(cards, saved), "Chat history:", *([f"- {line}" for line in with_work] or ["- nothing"]), "", said])},
    ]
    in_chat = {number_of[line.id] for line in recent if line.id in number_of}
    # A price can also be in something that they said a little earlier, like "add it" after "lunch for 110"
    said_before = ". ".join([*(line.text.removeprefix("The person said: ") for line in recent if line.text.startswith("The person said: ")), text])
    may_change, sent_back = True, False
    tell("Understanding what you want")
    for _ in range(MOST_STEPS):
        message, _ = await chat(messages, [form_tool(Understand), form_tool(LookUp), *([form_tool(ChangeList)] if may_change else [])])
        calls = [call["function"] for call in message.get("tool_calls") or []]
        reply = (message.get("content") or "").strip()
        calls = calls or called_in_text(reply)
        call = next((one for one in calls if one["name"] == "ChangeList"), calls[0] if calls else None)
        if not call:
            problem = await problem_with(reply, known)
            if not problem:
                return {**nothing(), "answer": reply}
        elif call["name"] == "ChangeList" and not may_change:
            problem = NO_CHANGE
        else:
            try:
                if call["name"] == "LookUp":
                    asks = LookUp.model_validate_json(call["arguments"])
                    # Measured on 13 messages: 0.86 or more for their own list, 0.03 or less for a general fact
                    if not sent_back and (await ask_prism({"message": text}, {"own": ABOUT_THEIR_LIST}))["own"] >= 0.5:
                        raise NotAQuestion("This is about the things in their list. Call Understand. The plan can get what is in a food, and what WHO says.")
                    tell("Reading the pages of WHO" if asks.source == "who" else "Searching the web", asks.search)
                    return await answer_fact(text, asks, history, speaks, language, known)
                if call["name"] != "ChangeList":
                    return await answer(text, Understand.model_validate_json(call["arguments"]))
                form = ChangeList.model_validate_json(call["arguments"])
                tell("Understanding what you want", form.what)
                change = lambda: change_list(form, text, all_said, said_before, before, history, in_chat, saved, cards, today, speaks, language, known | numbers_in(said_before), may_ask, bool(earlier))
                return await both(change(), text, lambda: answer(form.question.strip() or text))
            except NotAChange:
                problem, may_change, sent_back = NO_CHANGE, False, True  # without the tool, sending it back would not help
            except NotAQuestion as error:
                problem, sent_back = str(error), True
            except ValidationError as error:
                problem = f"That did not work: {str(error)[:400]}"
        messages += [{"role": "assistant", "content": reply or json.dumps(calls, ensure_ascii=False)}, {"role": "user", "content": problem}]
    return {**nothing(), "question": fixed_sentence("not_sure", language)}


ABOUT_THEIR_LIST = "Does message ask which foods or items have the most of something, or ask about things that the person bought?"


async def both(change, text: str, answer) -> dict:
    """Cards and an answer, for a message with a change and a question in it. The model can make up a question or forget it, so Prism looks for one."""
    async def if_asked() -> dict:
        return await answer() if (await ask_prism({"message": text}, {"asks": ALSO_ASKS}))["asks"] >= 0.6 else nothing()

    changed, answered = await asyncio.gather(change, if_asked(), return_exceptions=True)
    if isinstance(changed, BaseException):
        raise changed
    if isinstance(answered, HTTPException):
        return {**changed, "error": answered.detail}  # the cards are ready, so keep them
    if isinstance(answered, BaseException):
        raise answered
    return {**answered, "entries": changed["entries"], "fixes": changed["fixes"], "question": changed["question"] or answered["question"]}
