"""Questions with the right answers. Plain code works the answers out from spends.json, so no model has a say in them.
"36|39" means that both are fine: "coffee" can mean the drink only, or the powder too.

Each chain is one chat. A step is (message, what must be in the answer or on the screen, spends added just before it).
The dates fit 28 December 2026, a Monday.
"""
import json
import pathlib
from datetime import date

SPENDS = json.loads((pathlib.Path(__file__).parent / "spends.json").read_text(encoding="utf-8"))
NEW = [{"id": "new-1", "item": "chakli", "amount": "60", "date_posted": "2026-12-27", "category": "Other"},
       {"id": "new-2", "item": "Zorvex", "amount": "80", "date_posted": "2026-12-27", "category": "Other"}]
FOOD = lambda s: s["category"] in ("Groceries", "Eating out") and s["item"] != "detergent" or s["item"] in ("cake", "sweets", "chakli")
IS = lambda *names: lambda s: s["item"] in names
CAT = lambda name: lambda s: s["category"] == name
ALL = lambda s: True


def rows(which, first="2026-01-01", last="2026-12-31", spends=SPENDS):
    return [s for s in spends if which(s) and first <= s["date_posted"] <= last]


def rs(amount):
    return "₹" + f"{round(amount, 2):.2f}".removesuffix(".00")


def total(*args, **more):
    return rs(sum(float(s["amount"]) for s in rows(*args, **more)))


def by(which, key, first="2026-01-01", last="2026-12-31"):
    sums = {}
    for s in rows(which, first, last):
        sums[key(s)] = sums.get(key(s), 0) + float(s["amount"])
    return sums


OCT, NOV, WEEK = ("2026-10-01", "2026-10-31"), ("2026-11-01", "2026-11-30"), ("2026-12-21", "2026-12-27")
weekday = by(ALL, lambda s: f"{date.fromisoformat(s['date_posted']):%A}")
months = by(FOOD, lambda s: s["date_posted"][:7])
count = lambda *a: str(len(rows(*a)))
items = lambda *a: sorted({s["item"] for s in rows(*a)})

BUILD = [
    [("How much did I spend on food in November?", [total(FOOD, *NOV)]), ("List all the items you counted.", items(FOOD, *NOV)), ("And in October?", [total(FOOD, *OCT)])],
    [("Now get me the cost for all the food-related purchases in my spends.", [total(FOOD)]), ("I think you are missing a few transactions. Can you recheck?", [total(FOOD)]),
     ("How much is it now?", [total(FOOD, spends=SPENDS + NEW), "Zorvex"], NEW)],
    [("How much did I spend on travel in total?", [total(CAT("Transport"))]), ("Without petrol?", [total(lambda s: s["category"] == "Transport" and s["item"] != "petrol")])],
    [("On which day of the week do I spend the most?", [max(weekday, key=weekday.get)])],
    [("Draw my daily spending for the past week.", [rs(v) for v in by(ALL, lambda s: s["date_posted"], *WEEK).values()])],
    [("How many times did I buy coffee?", [count(IS("coffee")) + "|" + count(IS("coffee", "coffee powder"))]), ("How much was it for all of them?", [total(IS("coffee")) + "|" + total(IS("coffee", "coffee powder"))])],
    [("What was my biggest purchase in the last week?", [rs(max(float(s["amount"]) for s in rows(ALL, *WEEK)))])],
    [("Did I spend more in October or in November, and by how much?", ["October", rs(abs(sum(float(s["amount"]) for s in rows(ALL, *OCT)) - sum(float(s["amount"]) for s in rows(ALL, *NOV))))])],
]
HIDDEN = [
    [("What did I pay for health and medicine?", [total(CAT("Health"))]), ("Show me each of those purchases.", [rs(float(s["amount"])) for s in rows(CAT("Health"))])],
    [("How much did I spend on clothes and shoes?", [total(CAT("Shopping"))])],
    [("The food-related items I have bought.", items(FOOD))],
    [("How much did I spend on milk in November?", [total(IS("milk"), *NOV)]), ("And curd?", [total(IS("curd"), *NOV)]), ("Both together?", [total(IS("milk", "curd"), *NOV)])],
    [("What did my electricity cost me on average per month?", [rs(sum(float(s["amount"]) for s in rows(IS("electricity"))) / n) for n in (3,)])],
    [("Which category did I spend the most on?", [max(c := by(ALL, lambda s: s["category"]), key=c.get), rs(max(c.values()))])],
    [("How much did I spend on food on weekends?", [total(lambda s: FOOD(s) and date.fromisoformat(s["date_posted"]).weekday() > 4)])],
    [("How many purchases above 1000 rupees did I make?", [count(lambda s: float(s["amount"]) > 1000)])],
    [("How much did I spend on Swiggy?", [total(lambda s: s.get("brand") == "Swiggy")]), ("And Zomato?", [total(lambda s: s.get("brand") == "Zomato")])],
    [("Show my food spending for each month in a chart.", [rs(v) for v in months.values()])],
]

# Written after the first run on HIDDEN, so that the last score is on questions that nobody has tuned for
FRESH = [
    [("How much money went to buying vegetables?", [total(IS("tomato", "onion", "potato"))])],
    [("What did I spend for Anu?", [total(lambda s: "Anu" in (s.get("description") or ""))])],
    [("How much did I pay for phone and internet?", [total(IS("mobile recharge", "broadband"))]), ("Only for November?", [total(IS("mobile recharge", "broadband"), *NOV)])],
    [("How much did all the biryani cost me?", [total(IS("chicken biryani", "veg biryani"))]), ("How many times was that?", [count(IS("chicken biryani", "veg biryani"))])],
    [("Show my spending by category in November as a chart.", [rs(v) for v in by(ALL, lambda s: s["category"], *NOV).values()])],
    [("When did I last buy petrol?", [f"{(d := date.fromisoformat(max(s['date_posted'] for s in rows(IS('petrol'))))).day} {d:%b}|{d:%b} {d.day}|{d.day} {d:%B}|{d:%B}/{d:%b} {d.day}|{d.day} {d:%B}/{d:%b}"])],
    [("How much did I spend on Domino's?", [total(lambda s: s.get("brand") == "Domino's")])],
    [("What is my total spending from December 1 to December 15, without rent and maid salary?", [total(lambda s: s["item"] not in ("house rent", "maid salary"), "2026-12-01", "2026-12-15")])],
]
