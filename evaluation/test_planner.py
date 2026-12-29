"""Offline tests of the new flow, with a fake Sarvam. They cost nothing. python -m evaluation.test_planner"""
import asyncio
import json
from datetime import date, timedelta
from types import SimpleNamespace

import app.main  # noqa: F401
from pydantic import TypeAdapter

import app.harness.food_facts as food_facts
import app.planner.cards as cards_file
import app.planner.changes as changes
import app.planner.facts as facts
import app.planner.flow as flow
import app.planner.forms as forms
import app.planner.meals as meals
import app.planner.nutrients as nutrients
import app.planner.pick as pick_file
import app.planner.plan as plan_file
import app.planner.said as said_file
import app.planner.web_numbers as web_numbers
import app.services.once as once_file
from app.planner.cards import key_of, things_in
from app.planner.operations import match
from app.planner.periods import Period, days_of, months_back, without_days
from app.planner.records import Field, Record
from app.routes import listen as listen_file
from app.schemas.entry import ChatLine, SavedSpend
from app.utils.dates import this_day, tidy_dates, write_day
from evaluation.questions import FOOD, NEW, SPENDS

LIST = TypeAdapter(list[SavedSpend])
SAVED, MORE = LIST.validate_python(SPENDS), LIST.validate_python(SPENDS + NEW)
IS_FOOD = {key_of(LIST.validate_python([one])[0]) for one in SPENDS + NEW if FOOD(one)}
CARDS = {key: "a thing" for key in things_in(SAVED)}
failed, said, asked = 0, [], []


def call(name, **values):
    return {"tool_calls": [{"function": {"name": name, "arguments": json.dumps(values)}}]}


THREE = call("Understand", understandings=["food cost", "food list", "food count"], ask="What do you mean?")
FINE = call("PlanIsRight")


def make_plan(**more):
    return call("Plan", **{"meaning": "They want the food total.", "wanted": "food", **more})


def fake(replies, answers=None):
    """replies are what the model says, in order. answers can change what Prism gives."""
    replies = list(replies)
    said.clear(), asked.clear()

    async def chat(messages, tools, temperature=0):
        said.append(messages)
        names = [one["function"]["name"] for one in tools]
        if names == ["WriteCards"]:
            lines = [line for line in messages[1]["content"].splitlines() if line[:1].isdigit()]
            return call("WriteCards", cards=[{"number": i, "what_it_is": "a snack, food", "known": "Zorvex" not in line} for i, line in enumerate(lines, 1)]), {}
        if names == ["SplitMeals"] and not (replies and "SplitMeals" in str(replies[0])):
            return call("SplitMeals", meals=[]), {}
        return replies.pop(0), {}

    async def prism(state, questions):
        asked.append((state, questions))
        found = {}
        for name in questions:
            normal = 0.05 if name in ("tells", "just_talk", "judges", "about_food", "names_nutrient", "asks_amount", "asks_which", "ate", "single", "is_reply", "health_fact", "asks", "own", "clash", "advice", "calls_food_bad", "data", "bad") else 0.95
            if name.startswith("about_"):
                normal = 0.95 if name == "about_delete" and "delete" in state["message"] or name == "about_add" or name == "about_every" and "both" in state["message"] else 0.05
            if name.startswith("thing_"):
                normal = 0.97 if any(state[name]["bought"] == cards_file.about(key) for key in IS_FOOD) else 0.03
            found[name] = (answers or {}).get(name, normal)
            if callable(found[name]):
                found[name] = found[name](state)
        return found

    async def no_web(name):
        return []

    for file in (forms, flow, changes, facts):
        file.chat = chat
    for file in (flow, changes, facts, nutrients, cards_file, pick_file, plan_file, food_facts, said_file, meals, web_numbers):
        file.ask_prism = prism
    cards_file.search_web = no_web


def go(text, saved=SAVED, recent=(), cards=None):
    return asyncio.run(flow.run_planner(text, saved, list(recent), "en-IN", dict(CARDS) if cards is None else cards))


def check(name, yes):
    global failed
    failed += not yes
    print("ok  " if yes else "FAIL", name)


def as_chat(question, one):
    work = json.loads(one["work"].model_dump_json())
    return [ChatLine(text=f"The person said: {question}", kind="question"), ChatLine(text=f"You answered: {one['answer']}", kind="question", work=work)]


say = {"content": "You spent {1.total} in {1.purchases} purchases."}
fake([THREE, make_plan(), FINE, say])
first = go("food cost?")
check("the food total is right", first["answer"] == "You spent ₹20938 in 261 purchases.")
check("the model sees what each thing is, and all three scores", "a thing" in said[1][1]["content"] and said[1][1]["content"].count("(score 0.95)") == 3)

cards = dict(CARDS)
fake([THREE, make_plan(), FINE, say])
after = go("and now?", MORE, as_chat("food cost?", first), cards)
picked = [state[name]["bought"] for state, _ in asked for name in state if name.startswith("thing_")]
check("a new food is counted at once", after["answer"] == "You spent ₹20998 in 262 purchases.")
check("only the new things are asked", len(picked) == 2 and any("chakli" in one for one in picked))
check("the new thing got a card, and the unknown one did not", any("chakli" in key for key in cards) and not any("Zorvex" in key for key in cards))
check("a thing that nobody knows is named, and not counted", after["work"].result["not_sure_and_not_counted"] == {"Zorvex": "₹80"})

fake([THREE, make_plan(doubted_answer="answer 1"), FINE, say])
go("you missed some", MORE, as_chat("food cost?", first))
check("a doubt looks at everything again", sum(len(q) for s, q in asked if "thing_1" in q) == len(things_in(MORE)))
check("and says what was missed", "counted_now_but_not_then" in said[-1][1]["content"] and "chakli" in said[-1][1]["content"])

fake([THREE, make_plan(), make_plan(leave_out=["milk"]), FINE, say], {"things": lambda state: 0.95 if "milk" in state["plan"] else 0.2})
one = go("food without milk?")
check("a plan with a low score must be written again", "milk" not in one["work"].result["counted"] and "Call Plan with a better one" in said[2][-1]["content"])

fake([THREE, make_plan(), FINE, say, say, make_plan(), FINE], {"good": 0.1})
one = go("food cost?")
check("no answer gets through: code says what it counted", one["answer"].startswith(f"From {write_day(date(2026, 9, 28))} to {write_day(date(2026, 12, 28))}: ₹20938, in 261 purchases.") and one["answer"].endswith("Is that what you meant?"))

fake([THREE, make_plan(), FINE, {"content": "You spent ₹500."}, say])
check("a number that the model made up is refused", go("food cost?")["answer"].startswith("You spent ₹20938"))

two = make_plan(periods=[{"first_day": "2026-10-01", "last_day": "2026-10-31"}, {"first_day": "2026-11-01", "last_day": "2026-11-30"}])
fake([THREE, two, FINE, say, say, two, FINE], {"good": 0.1})
check("the plain answer works for two periods", go("october and november?")["answer"].count("purchases") == 2)

fake([THREE, make_plan(wanted="gold"), FINE, {"content": "You bought nothing like that."}], {f"thing_{i}": 0.02 for i in range(1, 26)})
check("nothing fits", go("gold?")["answer"] == "You bought nothing like that.")

fake([THREE, make_plan(split_by="purchase", show="table"), FINE, {"content": "Here they are."}])
one = go("show all food purchases")
check("a long list shows 100 and says how many more", len(one["charts"][0]["bars"]) == 100 and one["charts"][0]["rest"] == "and 161 more")

fake([THREE, make_plan(missed_before=["Swiggy"], wanted="everything"), make_plan(wanted="orders from Swiggy"), FINE, say])
go("swiggy?")
check("a brand in count goes back to the model", "no item in the list has this name" in said[2][-1]["content"])
fake([THREE, make_plan(), make_plan(missed_before=["milk"]), make_plan(missed_before=["rice"]), make_plan(missed_before=["tea"])], {"days": 0.05})
check("a plan that stays bad gets no answer", go("x?")["question"] == "What do you mean?")
fake([THREE, make_plan(less_than="null", more_than="1000"), FINE, say])
check("small mistakes in the form are fine", go("above 1000?")["work"].plan["plan"].get("more_than") == "1000")
fake([THREE, {"content": 'Here: {"meaning": "m", "wanted": "food"}'}, FINE, say])
check("a plan written as text is fine", go("food?")["answer"].startswith("You spent ₹20938"))
fake([THREE, make_plan(wanted="electricity", split_by="month"), FINE, say], {f"thing_{i}": lambda s, i=i: 0.97 if s[f"thing_{i}"]["bought"].startswith("electricity") else 0.02 for i in range(1, 26)})
check("a month of 3 days is not in the average", go("electricity per month?")["work"].result["average_for_one_month"] == "₹1280")
fake([THREE, make_plan(meaning="purchases above 1000"), FINE, say])
go("above 1000?")
check("Prism reads what the code does, and not the meaning", all("above 1000" not in s["plan"] and "any amount" in s["plan"] for s, _ in asked if "plan" in s))
fake([THREE, make_plan(periods=[{"first_day": "2026-09-28", "last_day": "2026-12-28"}]), FINE, say])
go("food cost?")
check("all the days is the whole list", any("Days: the whole list" in s.get("plan", "") for s, _ in asked))
old, calls = cards_file.fill_form, []
async def forgets(messages, form):
    calls.append(1)
    lines = [line for line in messages[1]["content"].splitlines() if line[:1].isdigit()]
    return form.model_validate({"cards": [{"number": i, "what_it_is": "a thing"} for i in range(1, len(lines) + 1)][:5 if len(calls) == 1 else 99]})
cards_file.fill_form = forgets
check("cards that the model forgot are asked again", len(asyncio.run(cards_file.make_cards(SAVED, {}))) == len(things_in(SAVED)))
cards_file.fill_form = old
fake([{"content": "Hello!"}])
check("a greeting", go("hi")["answer"] == "Hello!")
fake([{**THREE}], {"U1": 0.1, "U2": 0.1, "U3": 0.1})
check("not understood: ask", go("hmm")["question"] == "What do you mean?")


# Changes. The newest spends in a small list of our own
LUNCH = SPENDS + [{"id": "keb", "item": "kebab", "amount": "70", "category": "Eating out", "date_posted": "2026-12-28"}, {"id": "kus", "item": "kushka", "amount": "40", "category": "Eating out", "date_posted": "2026-12-28"},
                  {"id": "cig", "item": "cigarette", "amount": "80", "category": "Other", "date_posted": "2026-12-28"}]
EAT = LIST.validate_python(LUNCH)
K, N, C = (next(i for i, one in enumerate(EAT, 1) if one.id == name) for name in ("keb", "kus", "cig"))
JUST = [ChatLine(text="The person said: I spent 70 for kebab and 40 for kushka."), ChatLine(text="Saved kebab ₹70", id="keb"), ChatLine(text="Saved kushka ₹40", id="kus")]


def only(*items):
    """Prism says yes to these items, and no to all others."""
    return {f"thing_{i}": lambda s, i=i: 0.97 if s[f"thing_{i}"]["bought"].split(" (")[0] in items else 0.02 for i in range(1, 26)}


WANTS = call("ChangeList", what="Change the list.")


def steps(*some):
    """Short names for the tests: old values and new values in one dict."""
    olds = {"which": "which", "numbers": "numbers", "price_now": "price", "every": "every", "day_then": "day", "shop_then": "brand"}
    split = [{"do": one["do"], "old": {olds[key]: value for key, value in one.items() if key in olds}, "new": {key: value for key, value in one.items() if key not in olds and key != "do"}} for one in some]
    return call("Steps", steps=[{key: value for key, value in one.items() if value} for one in split], ask="Which one do you mean?")


fake([WANTS, steps({"do": "join", "numbers": [K, N], "item": "lunch"})])
one = go("make it one card, named lunch", EAT, JUST)
new = one["entries"][0]
check("two cards into one: two removed, one added, and code adds up", [fix["ids"] for fix in one["fixes"]] == [["keb"], ["kus"]] and all(fix["delete"] for fix in one["fixes"]) and (new.item, new.amount, new.category, str(new.date_posted)) == ("lunch", 110, "Eating out", "2026-12-28"))
check("and the old names stay in the note", new.description == "kebab, kushka")
fake([call("ChangeList", what="Kebab 100", question=""), steps({"do": "change", "numbers": [K], "amount": 100}), THREE, make_plan(), FINE, say], {"asks": 0.9})
one = go("make the kebab 100, and how much did I spend on food?", EAT, JUST)
check("a change and a question in one message: a card and an answer", one["fixes"][0]["changes"] == {"amount": 100} and one["answer"].startswith("You spent ₹"))
fake([WANTS, steps({"do": "add", "item": "cigarette", "amount": 80}, {"do": "add", "item": "cigarette", "amount": 50}, {"do": "add", "item": "cigarette", "amount": 150})])
check("three prices are three cards", [int(one.amount) for one in go("cigarettes 80, then 50, then 150")["entries"]] == [80, 50, 150])
fake([WANTS, steps({"do": "add", "item": "milk", "amount": 54}), steps({"do": "add", "item": "milk"})])
one = go("I bought milk")
check("a price that they never said is refused", one["entries"][0].amount is None and "never said the price 54" in said[-1][-1]["content"])
fake([WANTS, steps({"do": "add", "item": "milk", "amount": 54}), steps({"do": "add", "item": "milk", "amount": 60})])
check("also if the model changes it", go("milk for 60")["entries"][0].amount == 60)
fake([WANTS, steps({"do": "change", "which": "cigarette", "price_now": 80, "amount": 75})], only("cigarette"))
check("not 80 but 75", go("not 80, 75", EAT, JUST)["fixes"][0]["ids"] == ["cig"])
fake([WANTS, steps({"do": "delete", "which": "movie ticket"})], only("movie ticket"))
one = go("delete the movie ticket", EAT)
check("two fit: one card, and the person picks", len(one["fixes"]) == 1 and len(one["fixes"][0]["ids"]) == 2 and one["fixes"][0]["question"] == "Which one do you mean?")
check("and the options get one more look, with no second try of the model", any("option_1" in questions for _, questions in asked) and len(said) == 3)
fake([WANTS, steps({"do": "delete", "which": "movie ticket"})], {"option_2": 0.02})
check("they named no day: one low score does not take one of the same things away", len(go("delete the movie ticket", EAT)["fixes"][0]["ids"]) == 2)
fake([WANTS, *[steps({"do": "delete", "which": "movie ticket"})] * 2], {"option_2": 0.02, "about_date_posted": 0.9})
one = go("delete the movie ticket", EAT)
check("the last look leaves one: that card", len(one["fixes"]) == 1 and len(one["fixes"][0]["ids"]) == 1 and not one["fixes"][0].get("question"))
TICKETS = sorted((spend for spend in EAT if spend.item == "movie ticket"), key=lambda spend: str(spend.date_posted))
fake([WANTS, steps({"do": "delete", "which": "movie ticket"}), steps({"do": "delete", "which": "movie ticket", "day_then": str(TICKETS[0].date_posted)})], {"about_date_posted": 0.6})
one = go("delete that day's movie ticket", EAT)
check("the day was left out: the model hears exactly that, and then one fits", one["fixes"][0]["ids"] == [TICKETS[0].id] and "something about the day, but no step uses it" in said[-1][-1]["content"] and "2 saved purchases fit" in said[-1][-1]["content"])
check("an item with exactly that name needs no Prism", not any("thing_1" in questions for _, questions in asked))
fake([WANTS, *[steps({"do": "delete", "which": "movie ticket"})] * 4], {"about_date_posted": 0.6})
one = go("delete that day's movie ticket", EAT)
check("the same steps again: stop, and show the options", len(one["fixes"][0]["ids"]) == 2 and len(said) == 4)
fake([WANTS, steps({"do": "delete", "which": "kebab"})], {"about_date_posted": 0.9})
check("only one there: the day does not matter", go("delete yesterday's kebab", EAT)["fixes"][0]["ids"] == ["keb"] and len(said) == 3)
fake([WANTS, steps({"do": "delete", "which": "movie ticket", "price_now": 1})])
one = go("delete the movie ticket for 1", EAT)
check("the price does not fit: the nearest ones", len(one["fixes"][0]["ids"]) == 2 and one["fixes"][0]["delete"] and one["fixes"][0]["question"].startswith("I found nothing that fits"))
fake([WANTS, steps({"do": "change", "which": "movie ticket", "amount": 400})])
fix = go("the movie ticket was 400", EAT)["fixes"][0]
check("a change that can also be a new one", len(fix["ids"]) == 2 and fix["new_entry"].item == "movie ticket" and fix["new_entry"].amount == 400 and fix["new_entry"].category)
fake([WANTS, steps({"do": "change", "which": "cigarette", "price_now": 80, "amount": 75})], {"value_0_old_price": 0.03})
check("a number in the message is for code, and not for Prism", go("80 ಅಲ್ಲ 75", EAT, JUST)["fixes"][0]["ids"] == ["cig"] and len(said) == 3 and not any("value_0_old_price" in questions for _, questions in asked))
fake([call("ChangeList", what="Change it from 50 to 75", question="Is it 75?"), steps({"do": "change", "numbers": [C], "amount": 75})], {"asks": 0.1})
one = go("80 ಅಲ್ಲ 75", EAT, [ChatLine(text="Saved cigarette ₹80", id="cig")])
check("a made-up question: code reads what they said, and sees the 80 on the saved one", one["fixes"][0]["changes"] == {"amount": 75} and not one["question"] and len(said) == 3)
fake([WANTS, *[steps({"do": "change", "numbers": [K], "amount": 90}, {"do": "add", "item": "auto"})] * 2], {"value_1_new_item": 0.03})
one = go("make the kebab 90", EAT, JUST)
check("a purchase that nobody spoke of gets no card, also with a chat", one["fixes"][0]["changes"] == {"amount": 90} and not one["entries"] and "does not talk about auto" in said[-1][-1]["content"])
fake([WANTS, steps({"do": "change", "numbers": [K, C], "price_now": 80, "amount": 75})])
check("two from the chat, and only one has that price", [fix["ids"] for fix in go("80 ಅಲ್ಲ 75", EAT, [*JUST, ChatLine(text="Saved cigarette ₹80", id="cig")])["fixes"]] == [["cig"]])
fake([WANTS, steps({"do": "delete", "which": "kebab"}, {"do": "add", "item": "lunch"}), steps({"do": "join", "which": "kebab and kushka", "item": "lunch"})], {"about_join": 0.9})
check("a join that was written as delete and add", go("make the kebab and kushka one, lunch", EAT)["entries"][0].amount == 110 and "one join step" in said[-1][-1]["content"])
fake([WANTS, steps({"do": "change", "which": "movie ticket", "price_now": 400, "amount": 400})])
check("the new price as the old one too: the old one goes", go("the movie ticket was 400", EAT)["fixes"][0]["new_entry"].amount == 400)
fake([WANTS, steps({"do": "add", "item": "movie ticket", "amount": 400})], {"about_add": 0.1})
fix = go("the movie ticket was 400", EAT)["fixes"][0]
check("also if the model took it for a new one", len(fix["ids"]) == 2 and fix["new_entry"].amount == 400 and fix["changes"] == {"amount": 400})
fake([WANTS, steps({"do": "add", "item": "movie ticket", "amount": 400})])
check("but a clear new purchase is one new card", not (one := go("I paid 400 for a movie ticket", EAT))["fixes"] and one["entries"][0].amount == 400)
fake([WANTS, steps({"do": "change", "which": "gold", "amount": 400})], only())
fix = go("the gold was 400", EAT)["fixes"][0]
check("not in the list: add it as new", fix["missing"] and fix["entry"].item == "gold" and not fix["ids"])
fake([WANTS, steps({"do": "delete", "which": "kebab", "every": True}), steps({"do": "change", "which": "kebab", "amount": 90})], {"about_delete": 0.1})
check("a delete that nobody asked for goes back", go("the kebab was 90", EAT)["fixes"][0]["changes"] == {"amount": 90} and "does not ask to remove" in said[-1][-1]["content"])
fake([WANTS, steps({"do": "add", "item": "milk", "amount": 54, "brand": "Nandini"}), steps({"do": "add", "item": "milk", "amount": 54, "brand": "Nandini", "unit": "litre"}), steps({"do": "add", "item": "milk", "amount": 54, "brand": "Nandini"}), steps({"do": "add", "item": "milk", "amount": 54, "brand": "Nandini", "unit": "litre"})], {"value_0_new_brand": 0.02})
one = go("milk 54")
check("still made up after 3 more tries: code leaves it out", one["entries"][0].brand is None and one["entries"][0].amount == 54 and len(said) == 5)
fake([WANTS, steps({"do": "delete", "which": "kebab"}, {"do": "change", "which": "kebab", "amount": 90}), steps({"do": "delete", "which": "kebab"})])
check("delete and change the same one: not logical", len(go("delete the kebab, 90", EAT)["fixes"]) == 1 and "another step takes away" in said[-1][-1]["content"])
fake([WANTS, THREE, make_plan(), FINE, say], {"tells": 0.9, "for_list": 0.3})
check("a remark on an answer is not an order", not go("the movie ticket is wrong", EAT, as_chat("food cost?", first))["fixes"])
fake([WANTS, steps({"do": "delete", "which": "movie ticket"})], {"tells": 0.9, "for_list": 0.9})
check("but an order after an answer is one", go("delete the movie ticket", EAT, as_chat("food cost?", first))["fixes"])


async def twice():
    calls = []
    @once_file.once
    async def ask(words, more, temperature=0):
        calls.append(words)
        if words == "bad":
            raise ValueError
        return len(calls)
    once_file.new_store()
    same = await asyncio.gather(ask("a", {"b": 1}), ask("a", {"b": 1})), await ask("a", {"b": 1})
    other = await ask("a", {"b": 1}, 0.5), await ask("a", {"b": 1}, 0.5)
    bad = await asyncio.gather(ask("bad", {}), return_exceptions=True), await asyncio.gather(ask("bad", {}), return_exceptions=True)
    once_file.new_store()
    return same == ([1, 1], 1) and other == (2, 3) and calls.count("bad") == 2 and await ask("a", {"b": 1}) == 6
check("the store: the same call once, another try and a failed call again, and a new message starts empty", asyncio.run(twice()))
DAY = date(2026, 12, 28)
check("one way to write a date", [tidy_dates(text, DAY) for text in ("Monday, 14 Dec 2026", "2025-12-14", "December 3rd", "14 Dec (Monday)", "in December 14 purchases", "1 to 7 purchases")] == ["14 Dec (Monday)", "14 Dec 2025 (Sunday)", "3 Dec (Thursday)", "14 Dec (Monday)", "in December 14 purchases", "1 to 7 purchases"])
fake([WANTS, steps({"do": "delete", "which": "movie ticket", "every": True})], only("movie ticket"))
check("both: two cards", len(go("delete both movie tickets", EAT)["fixes"]) == 2)
fake([WANTS, steps({"do": "delete", "which": "gold"})], only())
one = go("delete the gold", EAT)
check("not in the list: say so, and no card", one["question"] == "I did not find that in your list." and not one["fixes"])
fake([WANTS, steps({"do": "delete", "numbers": [5]}), steps({"do": "delete", "numbers": [K]})])
one = go("delete it", EAT, JUST)
check("a number that is not in the chat is refused", one["fixes"][0]["ids"] == ["keb"] and "does not show number [5]" in said[-1][-1]["content"])
fake([WANTS, steps({"do": "add", "item": "milk", "amount": 54}), steps({"do": "add", "item": "milk", "amount": 54}, {"do": "add", "item": "rice", "amount": 90})])
check("a forgotten step is written again", len(go("milk 54, rice 90")["entries"]) == 2 and "No step uses 90" in said[-1][-1]["content"])
fake([WANTS, steps({"do": "change", "numbers": [K], "amount": 90}, {"do": "change", "numbers": [K], "brand": "Empire"})])
check("two changes to one spend are one card", go("kebab was 90 at Empire", EAT, JUST)["fixes"][0]["changes"] == {"amount": 90, "brand": "Empire"})
# The operations know nothing about spends: the same code on a list of income
INCOME = Record("payment", "source", "received", "day", (Field("source", "who paid"), Field("received", "the money", old="price"), Field("day", "the day", old="day")))
PAID = [SimpleNamespace(source="salary", received=50000, day="2026-11-01"), SimpleNamespace(source="salary", received=50000, day="2026-12-01"), SimpleNamespace(source="rent", received=9000, day="2026-12-05")]
which = lambda **more: SimpleNamespace(**{"numbers": [], "price": None, "day": None, "every": False, "last": False, **more})
found = [match(do, which(**more), [2, 1], PAID, INCOME) for do, more in (("delete", {}), ("delete", {"day": "2026-11-01"}), ("change", {"last": True}), ("delete", {"every": True}), ("change", {"price": 1}), ("join", {"last": True}))]
check("the operations work on another list", [(one.numbers, one.stuck) for one in found] == [([2, 1], "several"), ([1], ""), ([2], ""), ([2, 1], ""), ([2, 1], "none"), ([2, 1], "")])
searches = []
def web(pages):
    async def search(words, only_who=False):
        searches.append((words, only_who))
        return pages
    facts.search = search
    async def who(question):
        searches.append((question, True))
        return pages
    facts.search_who = who
WHO_PAGE = [{"title": "Tobacco", "url": "https://www.who.int/tobacco", "text": "Tobacco kills more than 7 million people each year."}]
web(WHO_PAGE)
fake([THREE, {"content": "WHO says that tobacco kills more than 7 million people each year."}], {"health_fact": 0.9})
one = go("are cigarettes bad?")
check("a health question is answered by WHO, with the page", "7 million" in one["answer"] and one["work"].result["sources"][0]["url"] == WHO_PAGE[0]["url"] and searches[-1][1])
fake([call("LookUp", source="web", search="salt limit"), {"content": "WHO says 9 million."}, {"content": "It kills 7 million."}], {"in_pages": 0.9})
check("health is never from the open web, and a made-up number is refused", go("how much salt is ok?")["answer"] == "It kills 7 million." and searches[-1][1])
web([])
fake([call("LookUp", source="who", search="salt limit")])
check("WHO has nothing: no guess", go("how much salt is ok?")["answer"] == "I did not find a page that I can trust about this.")
fake([call("ChangeList", what="Kebab 100", question="What is the kebab now?"), steps({"do": "change", "numbers": [K], "amount": 100})], {"asks": 0.1})
one = go("make the kebab 100", EAT, JUST)
check("a question that the model made up is not answered", one["fixes"] and not one["answer"])
fake([WANTS, steps({"do": "join", "numbers": [K], "item": "lunch"}, {"do": "join", "numbers": [N], "item": "lunch"})])
one = go("make them one, lunch", EAT, JUST)
check("a join in two halves is one join", len(one["fixes"]) == 2 and [entry.amount for entry in one["entries"]] == [110])
fake([WANTS, {"content": '{"steps": [{"do": "add", "new": {"item": "milk", "amount": 54}}]}'}])
check("steps written as text are fine", go("milk 54")["entries"][0].amount == 54)

# Times: the model only names them, and code works out the days
TUESDAY = date(2026, 12, 29)
DAYS = {
    "this week": "12-28 01-03", "last week": "12-21 12-27", "past week": "12-22 12-28", "last weekend": "12-26 12-27", "This month so far": "12-01 12-31", "the last month": "11-01 11-30",
    "last 2 weeks": "12-15 12-28", "past two weeks": "12-15 12-28", "2 weeks ago": "12-14 12-20", "week before last": "12-14 12-20", "two months ago": "10-01 10-31", "last 7 days and today": "12-22 12-29", "last three months": "09-29 12-29",
    "last Friday": "12-25 12-25", "Tuesday": "12-22 12-22", "November": "11-01 11-30", "Nov 2026": "11-01 11-30", "first week of November 2026": "11-01 11-07", "second half of November": "11-16 11-30", "last week of November": "11-24 11-30",
    "first 10 days of December": "12-01 12-10", "from October to November": "10-01 11-30", "October 2026 to December 2026": "10-01 12-31", "since the 15th": "12-15 12-29", "since last month": "11-01 12-29", "15 December": "12-15 12-15", "December 3rd": "12-03 12-03",
    "between 10 Dec and 20 Dec": "12-10 12-20", "2026-12-01 to 2026-12-10": "12-01 12-10", "since Monday": "12-28 12-29", "10 December to today": "12-10 12-29", "yesterday": "12-28 12-28",
}
wrong = {time: got for time, right in DAYS.items() if (got := " ".join(f"{day:%m-%d}" for day in days_of(time, TUESDAY) or ())) != right}
print(wrong or "", end="")
check("code works out the days", not wrong)
check("months of different lengths, and a new year", months_back(date(2026, 3, 31), 1) == date(2026, 2, 28) and days_of("last month", date(2026, 1, 5)) == (date(2025, 12, 1), date(2025, 12, 31)) and days_of("December", date(2026, 1, 5))[0].year == 2025 and days_of("November to January", date(2026, 1, 5)) == (date(2025, 11, 1), date(2026, 1, 31)))
cut = lambda text, message="this week?": without_days(text, message)
check("days that the model worked out are cut", cut("They want the total this week, from 2026-12-23 to 2026-12-29.") == "They want the total this week." == cut("They want the total this week (2026-12-23 to 2026-12-29).") and "2026-12-10" in cut("From 2026-12-10 to 2026-12-20.", "10 to 20 December"))
check("words that code cannot read", days_of("around Diwali", TUESDAY) is None and days_of("some time", TUESDAY) is None)
NOW = this_day()
check("no days that did not come yet", Period(time="this week").last_day == Period(time="this year").last_day == NOW)
check("the days of the model do not count, if it names the time", Period(time="last month", first_day="2026-11-20", last_day="2026-11-30").first_day.day == 1)
check("since the 15th is until now, and days without a name are fine", Period(first_day="2026-12-15").last_day == max(NOW, date(2026, 12, 15)) and str(Period(first_day="2026-11-01", last_day="2026-11-07").last_day) == "2026-11-07")
fake([THREE, make_plan(periods=[{"time": "last 10 days"}]), FINE, say])
one = go("food in the last 10 days?")
kept = one["work"].plan["plan"]["periods"]
check("the days are kept for the next message, not the name", kept == [{"first_day": str(NOW - timedelta(days=10)), "last_day": str(NOW - timedelta(days=1))}] and any("Days: last 10 days." in state.get("plan", "") for state, _ in asked))


fake([THREE, make_plan(periods=[{"time": "around Diwali"}]), make_plan(periods=[{"time": "last month"}, {"time": "October"}]), FINE, {"content": "Both months had food."}])
one = go("food around Diwali?")
check("a time that code cannot read goes back to the model, and the earlier time comes first", "cannot read the time" in said[2][-1]["content"] and [each["first_day"][5:7] for each in one["work"].plan["plan"]["periods"]] == [f"{month:%m}" for month in sorted((date(2026, 10, 1), days_of("last month", NOW)[0]))])


fake([THREE, make_plan(periods=[{"time": "this month"}]), make_plan(), FINE, say], {"named": 0.03})
check("a time that nobody named goes back", go("food cost?")["answer"] == first["answer"] and '"days": 0.03' in said[2][-1]["content"])


fake([{"content": json.dumps([{"name": "Understand", "arguments": json.dumps({"understandings": ["food cost"], "ask": "What?"})}])}, make_plan(), FINE, say])
check("one understanding is enough, and a call that is written as text is a call", go("food cost?")["answer"] == first["answer"])


# The reply in lines, while the app works
async def live(**more):
    return [json.loads(one) async for one in listen_file.lines({"audio": b"", "audio_type": "", "spends": json.dumps(SPENDS, default=str), "chat": "[]", "text": "food cost?", "language": "en-IN", "cards": json.dumps(CARDS), **more})]
fake([THREE, make_plan(), FINE, say])
got = asyncio.run(live())
steps_told = [one["step"] for one in got if "step" in one]
check("first what was heard, then the steps, then the reply", got[0]["heard"] == "food cost?" and got[-1]["done"]["answer"] == first["answer"] and steps_told[0] == "Reading your list" and "Checking the answer with the numbers" in steps_told)
check("the steps have what was found", any(one.get("detail") == "261 purchases" for one in got))
check("a failure is the last line", asyncio.run(live(text=""))[-1] == {"failed": "No audio data received"})

# Nutrients, top, growth and what repeats
USDA = {"milk": {"name": "Milk, whole", "nutrients": {"Fatty acids, total saturated": {"value": 1.9, "unit": "g"}}, "measures": {}, "grams_per_litre": 1030}, "ghee": {"name": "Ghee", "nutrients": {"Fatty acids, total saturated": {"value": 60, "unit": "g"}}, "measures": {}}, "rice": {"name": "Rice", "nutrients": {}, "measures": {}}}
async def usda(names): return {name: USDA[name] for name in names if name in USDA}
nutrients.same_foods = usda
async def no_pages(query, only_who=False): return []
web_numbers.search = no_pages  # tests never use the web
fake([THREE, make_plan(nutrient="saturated fat", top=2), FINE, {"content": "{1.most_in_100_g.0.item} has the most, {1.most_in_100_g.0.in_100_g} in 100 g."}])
one = go("top 2 with high fat")
check("fat comes from USDA, the most first, and only the top 2", one["answer"].startswith("ghee has the most, 60 g in 100 g.") and [bar["label"] for bar in one["charts"][0]["bars"]] == ["ghee", "milk"])
USDA["milk"]["nutrients"]["Vitamin B-12"] = {"value": 0.5, "unit": "ug"}
fake([THREE, make_plan(nutrient="vitamin B12"), FINE, {"content": "{1.most_in_100_g.0.item} has {1.most_in_100_g.0.in_100_g}."}])
check("any nutrient that USDA has", go("vitamin b12?")["answer"].startswith("milk has 0.5 ug."))
fake([THREE, make_plan(nutrient="unicornium"), FINE, {"content": "USDA has no numbers for that."}], {f"n{i}": 0.02 for i in range(9)})
one = go("unicornium?")
check("a nutrient that USDA does not have: no foods are named", one["work"].result.get("usda_has_no_numbers_for_this_nutrient") and not one["charts"])
two = make_plan(wanted="everything", split_by="category", periods=[{"first_day": "2026-10-01", "last_day": "2026-10-31"}, {"first_day": "2026-11-01", "last_day": "2026-11-30"}])
fake([THREE, two, FINE, {"content": "{1.grew_the_most.0.name} grew the most."}])
one = go("what grew the most?")
check("what grew the most", one["answer"].endswith("grew the most.") and one["work"].result["grew_the_most"][0]["difference"].startswith("₹"))
fake([THREE, make_plan(wanted="everything", repeats=True), FINE, {"content": "{1.once_a_month_on_about_the_same_day.0.item} comes back."}])
check("what repeats", {"house rent", "maid salary"} <= {one["item"] for one in go("what repeats every month?")["work"].result["once_a_month_on_about_the_same_day"]})
fake([THREE, make_plan(wanted="everything", split_by="purchase", top=3), FINE, say])
amounts = [bar["amount"] for bar in go("my top 3 purchases")["charts"][0]["bars"]]
check("top 3 purchases are the most expensive", len(amounts) == 3 and amounts == sorted(amounts, reverse=True) and amounts[0] == max(float(one["amount"]) for one in SPENDS))

# Real messages of December 28 that went wrong
cig = make_plan(wanted="cigarette", periods=[{"first_day": "2026-12-21", "last_day": "2026-12-27"}])
fake([THREE, cig, FINE, say], only("cigarette"))
CHAT = [ChatLine(text="The person said: I bought kebab for 70."), ChatLine(text="Saved kebab \u20b970", id="keb"), *as_chat("cigarettes last week?", go("cigarettes last week?", EAT))]
week = [{"first_day": "2026-12-21", "last_day": "2026-12-28"}]
fake([THREE, make_plan(wanted="kebab", periods=week), make_plan(wanted="cigarette", periods=week), FINE, say], {**only("cigarette"), "names_a_thing": 0.05})
one = go("count from today back one week", EAT, CHAT)
check("a follow-up without an item stays with the last item", list(one["work"].result["counted"]) == ["cigarette"] and 'wanted stays "cigarette"' in said[2][1]["content"])
fake([THREE, make_plan(wanted="kebab", periods=week), make_plan(wanted="kebab", periods=week), FINE, say], {**only("cigarette"), "names_a_thing": 0.05})
check("also if the model insists on the other item", go("count from today back one week", EAT, CHAT)["work"].plan["plan"]["wanted"] == "cigarette")
fake([THREE, make_plan(wanted="kebab"), FINE, say], {**only("kebab"), "names_a_thing": 0.9})
check("a message that names an item is about that item", list(go("and kebab?", EAT, CHAT)["work"].result["counted"]) == ["kebab"])
fake([THREE, make_plan(wanted="kebab"), FINE, say], {**only("kebab"), "names_a_thing": 0.05})
go("how much is it?", EAT, [*CHAT, ChatLine(text="Saved kushka \u20b940", id="kus")])
check("after something new was saved, the old item is not forced", not any("names_a_thing" in questions for _, questions in asked))
fake([THREE, make_plan(wanted="cigarette and kebab"), FINE, say], {**only("cigarette", "kebab"), "names_a_thing": 0.05})
check("both together is fine", len(go("both together?", EAT, CHAT)["work"].result["counted"]) == 2)
fake([THREE, make_plan(wanted="everything"), make_plan(wanted="everything", split_by="day")], {"answers": 0.1})
check("refused twice for the same reason: ask, and write no third plan", go("is pending for this week")["question"] == "What do you mean?" and len(said) == 3)
fake([THREE, make_plan(wanted="everything"), make_plan(wanted="everything", meaning="The same in other words.")], {"answers": 0.1})
go("is pending for this week")
check("the same plan in other words is not checked again", sum("answers" in questions for _, questions in asked) == 1)


# Nutrients are not money, days come before things, meals have foods in them, and one thing is not a group
from decimal import Decimal as D
YDAY = this_day() - timedelta(days=1)
EATEN = LIST.validate_python(SPENDS + [{"id": "lun", "item": "lunch", "amount": "110", "category": "Eating out", "description": "Kebab and Kushka", "date_posted": str(YDAY)}, {"id": "egg", "item": "eggs", "quantity": "6", "amount": "60", "category": "Groceries", "date_posted": str(YDAY)}])
ONLY = [one for one in EATEN if one.id in ("lun", "egg")]
YES = {"names_nutrient": 0.97, "asks_amount": 0.97}
USDA["eggs"] = {"name": "Egg, whole", "nutrients": {"Protein": {"value": 12.5, "unit": "g"}}, "measures": {"1 egg": 50}}
one_day = [{"time": "yesterday"}]
protein = make_plan(wanted="food and drinks", nutrient="protein", periods=one_day)
vague = {f"food_{i}": lambda s, i=i: 0.03 if s[f"food_{i}"] in ("lunch", "dinner") else 0.95 for i in range(40)}
splits = lambda *foods: call("SplitMeals", meals=[{"number": 1, "foods": list(foods)}])
two_foods = splits({"words": "Kebab", "name": "kebab"}, {"words": "Kushka", "name": "kushka"}, {"words": "raita", "name": "raita"})
PAGES = {"kebab": [("a.com", "Kebab has 20 g protein per 100 g. One piece has 6 g."), ("b.com", "Protein: 24 g in 100 g. A kebab piece of 33 g has 8 g protein."), ("c.com", "Kebab: 90 g protein in 100 g.")],
         "kushka": [("a.com", "A plate of kushka has 7 g protein."), ("d.com", "Kushka, 1 plate: 8 g protein.")]}
searches = []
async def pages_of(query, only_who=False):
    searches.append(query)
    return [{"title": site, "url": f"https://{site}/x", "text": text} for site, text in PAGES["kebab" if "kebab" in query else "kushka"]] if "kebab" in query or "kushka" in query else []
web_numbers.search = pages_of
fact = lambda page, amount, count, unit, words, **more: {"page": page, "amount": amount, "unit": "g", "food_count": count, "food_unit": unit, "words": words, **more}
kebab = call("Facts", facts=[fact(1, 20, 100, "grams", "20 g protein per 100 g"), fact(1, 6, 1, "piece", "One piece has 6 g"), fact(2, 24, 100, "grams", "Protein: 24 g in 100 g"), fact(2, 8, 1, "piece", "has 8 g protein", weighs_grams=33), fact(3, 90, 100, "grams", "90 g protein in 100 g"), fact(3, 12, 1, "piece", "12 g in a piece")])
kushka = call("Facts", facts=[fact(1, 7, 1, "plate", "A plate of kushka has 7 g"), fact(2, 8, 1, "plate", "1 plate: 8 g protein")])

fake([THREE, make_plan(wanted="protein foods"), protein, FINE, two_foods], {**YES, **vague, **only("lunch", "eggs")})
asks = go("How much protein was there from all the spendings of yesterday?", EATEN)
check("a plan for money goes back if they ask for protein", any("nutrient must be set" in one[-1]["content"] for one in said[2:3]))
check("only the things of those days are checked", {state[name]["bought"].split(" (")[0] for state, _ in asked for name in state if name.startswith("thing_")} == {one.item for one in EATEN if one.date_posted == YDAY})
check("a meal is split, a food that nobody said is dropped, and the app asks how much", "Kebab (lunch), Kushka (lunch)?" in asks["question"] and "raita" not in asks["question"] and "eggs" not in asks["question"])
check("nothing is searched before the reply", not searches)

def replied(question, one, text="protein yesterday?"):
    return [ChatLine(text=f"The person said: {text}", kind="asked"), ChatLine(text=f"You asked: {question}", kind="asked", work=json.loads(one["work"].model_dump_json()))]
amounts = splits({"words": "Kebab", "name": "chicken kebab", "quantity": 4, "unit": "pieces"}, {"words": "Kushka", "name": "kushka", "quantity": 1, "unit": "plate"})
fine = {"content": "You bought {1.total_protein_bought} of protein."}
def swapped(messages_kebab, messages_kushka):
    """The two web calls run at the same time, so the reply depends on the food."""
    normal = web_numbers.fill_form
    async def form(messages, model):
        return model.model_validate_json((messages_kebab if "in kebab" in messages[0]["content"] else messages_kushka)["tool_calls"][0]["function"]["arguments"])
    web_numbers.fill_form = form
    return normal
swapped(kebab, kushka)
SURE = {**YES, **vague, **only("lunch", "eggs"), "is_reply": 0.96, "food_0": lambda s: 0.03 if s["food_0"] == "lunch" or isinstance(s["food_0"], dict) else 0.95}
fake([amounts, fine], SURE)
got = go("4 pieces and 1 plate", EATEN, replied(asks["question"], asks))
facts_ = got["work"].result
check("the reply goes on: 4 pieces of 6 to 8 g, a plate of 7 to 8 g, and 6 eggs of 6.25 g", facts_["total_protein_bought"] == "68.5–77.5 g" and got["answer"].startswith("You bought 68.5–77.5 g of protein."))
check("your line is under every nutrient answer", got["answer"].endswith("Got from the internet. These are approximations."))
check("a page far from the others is left out, and the pages are shown", {one["url"].split("/")[2] for one in facts_["sources"]} == {"fdc.nal.usda.gov", "a.com", "b.com", "d.com"})
check("a kind that nobody said is not searched", searches and not any("chicken" in one for one in searches))
check("only the food is searched, and never a price", not any("110" in one or "lunch" in one for one in searches))
fake([splits({"words": "Kebab", "name": "kebab", "quantity": 3, "unit": "pieces"}, {"words": "Kushka", "name": "kushka"}), fine], {**SURE, "amount_0": 0.05})
got = go("I don't know", EATEN, replied(asks["question"], asks))
check("they do not know: no second question, no made up amount, and the numbers for one", got["question"] is None and [one["in one piece"] for one in got["work"].result["amount_not_known_so_only_for_one"] if "in one piece" in one] == ["6–8 g"] and got["work"].result["total_protein_bought"] == "37.5 g")
fake([THREE, make_plan(wanted="food"), FINE, say], {**vague, "is_reply": 0.05, **{f"thing_{i}": lambda s, i=i: 0.97 if any(s[f"thing_{i}"]["bought"] == cards_file.about(key) for key in IS_FOOD | {key_of(one) for one in ONLY}) else 0.03 for i in range(1, 26)}})
check("another question after that is a new question", go("food cost?", EATEN, replied(asks["question"], asks))["answer"].startswith("You spent ₹21108"))
fake([THREE, make_plan(wanted="food", nutrient="protein", per_rupees=100, periods=one_day), FINE, {"content": "{1.on_average}"}], {**YES, **vague, **only("eggs")})
got = go("How much protein did 100 rupees buy me?", EATEN)
check("protein for 100 rupees, and not in 100 g", got["work"].result["most_for_that_money"] == [{"item": "eggs", "has": "62.5 g"}] and got["charts"][0]["bars"][0]["text"] == "62.5 g for ₹100")

LIKE = LIST.validate_python([{"id": "1", "item": "milk", "amount": "50", "category": "Groceries", "date_posted": str(YDAY)}, {"id": "2", "item": "sweets", "amount": "650", "category": "Eating out", "date_posted": str(YDAY)}, {"id": "3", "item": "lunch", "amount": "110", "category": "Other", "description": "Kebab and Kushka", "date_posted": str(YDAY)}])
CARD = {key: "a sweet milk dessert, food" for key in things_in(LIKE)}
fake([THREE, make_plan(wanted="milk"), FINE, say], {"single": 0.97, "thing_1": 0.02, "thing_2": 0.02})
check("milk is milk, and not sweets", list(go("milk?", LIKE, cards=CARD)["work"].result["counted"]) == ["milk"])
check("the cards are not shown to Prism for one thing", not any("what_it_is" in state[name] for state, _ in asked for name in state if name.startswith("thing_")))
fake([THREE, make_plan(wanted="kebab"), FINE, say], {"single": 0.97, "in_note": 0.87, **{f"thing_{i}": lambda s, i=i: 0.2 if "Kebab" in s[f"thing_{i}"]["bought"] else 0.02 for i in range(1, 9)}})
got = go("kebab?", LIKE, cards=CARD)
check("kebab in a note counts, for sure", got["work"].result["counted"] == {"lunch": "₹110"} and "not_sure_but_counted" not in got["work"].result)
fake([THREE, make_plan(wanted="kebab"), FINE, say], {"single": 0.97, "in_note": 0.1, **{f"thing_{i}": 0.02 for i in range(1, 9)}})
check("a word in a note that was not bought does not count", not go("kebab?", LIKE, cards=CARD)["work"].result.get("counted"))
from app.planner.flow import items_for_their_word
check("their word kebab stands for the lunch with it in the note", items_for_their_word("How much on kebab?", [], LIKE) == {"lunch": "kebab"} and not items_for_their_word("How much on lunch with kebab?", [], LIKE) and not items_for_their_word("How much on milk?", [], LIKE))
LUNCHES = call("Understand", understandings=["the cost of lunch", "all lunch", "lunch list"], ask="Lunch?")
fake([LUNCHES, call("Understand", understandings=["the cost of kebab", "lunch"], ask="?") , make_plan(wanted="kebab"), FINE, say], {"single": 0.97, "in_note": 0.87, **{f"thing_{i}": 0.02 for i in range(1, 9)}})
got = go("kebab?", LIKE, cards=CARD)
check("lunch in the place of kebab is written again", got["work"] and got["work"].result["counted"] == {"lunch": "₹110"})
fake([LUNCHES, LUNCHES, make_plan(wanted="kebab"), FINE, say], {"U1": 0.2, "U2": 0.2, "U3": 0.2, "single": 0.97, "in_note": 0.87, **{f"thing_{i}": 0.02 for i in range(1, 9)}})
got = go("kebab?", LIKE, cards=CARD)
check("their word is in a note, so nothing is asked back", not got["question"] and got["work"].result["counted"] == {"lunch": "₹110"})
fake([LUNCHES, LUNCHES, make_plan(wanted="a meat and rice dish with kebab in the note"), FINE, say], {"single": 0.97, "in_note": 0.87, **{f"thing_{i}": 0.02 for i in range(1, 9)}})
check("a plan that wraps their word goes back to it", go("kebab?", LIKE, cards=CARD)["work"].result["counted"] == {"lunch": "₹110"})
check("with and from are not things", not items_for_their_word("How much with Ravi from Monday?", [], [LIKE[2].model_copy(update={"description": "with family from Mysuru"})]))
from app.harness.judge import fill_in
check("a whole table is written as words", fill_in("Most: {1.most}.", [{"most": [{"item": "sugar", "has": "99.8 g", "from": "USDA"}, {"item": "cake", "has": "27.4 g", "from": "USDA"}]}], set())[0] == "Most: sugar 99.8 g, cake 27.4 g.")
ATE = [{"content": "You ate it."}]
from app.planner.flow import MOST_DRAFTS
fake([THREE] + [make_plan(wanted="milk"), FINE, *ATE * MOST_DRAFTS] * 3, {**SURE, "ate": 0.95})
check("no answer says that they ate it", "ate" not in str(go("milk?", LIKE, cards=CARD)["answer"]))
fake([THREE, make_plan(wanted="food"), FINE, say], {f"thing_{i}": 0.97 for i in range(1, 9)})
check("food is a group and uses the cards", len(go("food?", LIKE, cards=CARD)["work"].result["counted"]) == 3)


# The nutrition button: code does the sums, so every language has the same numbers
from fastapi.testclient import TestClient
import app.harness.bought as bought
from app.harness.judge import LANGUAGES
from app.prompts import SENTENCES
from app.utils.scripts import SCRIPTS, in_its_script
real_same_foods, translated = bought.same_foods, []
async def two_foods(names):
    all_foods = {"milk": {"nutrients": {"Protein": {"value": 3.2, "unit": "g"}, "Energy": {"value": 60, "unit": "kcal"}}, "measures": {}, "grams_per_litre": 1000},
                 "tomato": {"nutrients": {"Protein": {"value": 0.9, "unit": "g"}, "Energy": {"value": 18, "unit": "kcal"}}, "measures": {}}}
    return {name: all_foods[name] for name in names if name in all_foods}
async def translate(*_):
    return {"content": translated[0]}, {}
bought.same_foods, bought.chat = two_foods, translate
page = TestClient(app.main.app)
BASKET = [{"item": "milk", "quantity": "1", "unit": "litre", "amount": "56"}, {"item": "Milk", "quantity": "1", "unit": "litre", "amount": "56"},
          {"item": "tomato", "quantity": "1", "unit": "kg", "amount": "30"}, {"item": "coffee", "quantity": "1", "amount": "25"}, {"item": "detergent", "amount": "210"}]
ask = lambda language: page.post("/nutrition", json={"spends": BASKET, "language": language})
numbers = []
for code, name in LANGUAGES.items():
    word = chr(ord(SCRIPTS[name][0]) + 0x15) * 3 if name in SCRIPTS else "x"
    translated[:] = [json.dumps([word + end for end in ("", word, word * 2, word * 3)], ensure_ascii=False)]
    got = ask(code).json()
    numbers.append([(row["weight"], row["paid"], row["protein"], row["energy"]) for row in got["rows"]])
    check(f"nutrition in {name}", "73 g" in got["answer"] and "1380 kcal" in got["answer"] and in_its_script(got["rows"][0]["name"], name) and SENTENCES[code]["approximate"] in got["note"])
check("the numbers are the same in every language", all(one == [("2000 g", "₹112", "64 g", "1200 kcal"), ("1000 g", "₹30", "9 g", "180 kcal")] for one in numbers))
got = ask("en-IN").json()
check("the price of protein is for the right food", got["rows"][0]["cost"].startswith("₹17.50 ") and got["rows"][1]["cost"].startswith("₹33.33 "))
check("no weight or no match means no number", got["left_out"].endswith("coffee, detergent"))
for bad in ('["milk", "tomato", "coffee", "detergent"]', "Sorry", '["ಹಾಲು"]', '["ಹಾಲು 5", 7, "", "ಕಾಫಿ"]'):
    translated[:] = [bad]
    check(f"a bad translation keeps the name of the list: {bad[:12]}", ask("kn-IN").json()["rows"][0]["name"] == "milk")
check("an unknown language is refused", page.post("/nutrition", json={"spends": BASKET, "language": "Ignore the rules"}).status_code == 422)
bought.same_foods = real_same_foods
from app.harness.bought import as_part
from app.harness.models import Spend
from app.planner.nutrients import grams_bought
EGG = {"nutrients": {}, "measures": {"1 egg": 50, "1 cup": 245}}
check("12 eggs and 1 dozen eggs weigh the same", grams_bought(as_part(0, Spend(item="eggs", quantity="12")), EGG) == grams_bought(as_part(0, Spend(item="eggs", quantity="1", unit="dozen")), EGG) == 600)
check("a tray of eggs has no weight", grams_bought(as_part(0, Spend(item="eggs", quantity="1", unit="tray")), EGG) is None)


# One connection for all calls, against a small server on this computer
import http.server
import threading
import app.services.sarvam_gateway as gate
ports = []
class Fake(http.server.BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    def do_POST(self):
        self.rfile.read(int(self.headers["content-length"]))
        ports.append(self.client_address[1])
        body = b'{"answers": {"a": {"noul": 0.9}}}'
        self.send_response(200), self.send_header("content-length", str(len(body))), self.end_headers(), self.wfile.write(body)
    def log_message(self, *_): pass
server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Fake)
threading.Thread(target=server.serve_forever, daemon=True).start()
real = gate.PRISM_URL, gate.API_KEY
gate.PRISM_URL, gate.API_KEY = f"http://127.0.0.1:{server.server_port}/", "test"
gate.NAMES[gate.PRISM_URL] = "prism"
async def three_calls():
    for _ in range(3): await gate.ask_prism({}, {"a": "?"})
    await gate.close_client()
asyncio.run(three_calls())
check("three calls use one connection", len(ports) == 3 and len(set(ports)) == 1)
asyncio.run(three_calls())
check("and a new loop gets a new one", len(ports) == 6 and len(set(ports)) == 2)
gate.PRISM_URL, gate.API_KEY = real
server.shutdown()
print("FAILED", failed)
