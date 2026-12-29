"""What is inside the food that they bought. The numbers come from USDA, and from web pages for what USDA does not have. Never from the model or from Prism."""
import asyncio
import re
from collections import defaultdict
from dataclasses import dataclass, field
from decimal import Decimal

from app.harness.food_facts import SUGAR_NOTE, same_foods
from app.harness.models import ToolError
from app.harness.tools import PIECES, count_of, grams_in_one, usual_measures
from app.planner.meals import Part, split_meals
from app.planner.web_numbers import FromWeb, Range, from_web
from app.planner.work_out import MOST_NAMED, rupees
from app.schemas.entry import SavedSpend
from app.services.sarvam_gateway import ask_prism

MOST_FOODS = 40  # the ones that they spent the most on
IN_ONE_CALL = 20
MOST_FOR_THE_MODEL = 10
MOST_FROM_WEB = 4  # searches take time, and 1,000 a month are free
A_FEW = 8  # for more foods than this, the web is not searched: it took 40 seconds
MOST_TO_ASK = 4  # the person will not answer for 40 foods
SALT_IN_SODIUM = Decimal("2.5")  # 1 g of sodium is in 2.5 g of salt

SAME_NUTRIENT = 0.6

# What USDA calls the ones that people ask about most. All others are searched in the names that USDA gives
NUTRIENTS = {
    "sugar": "Total Sugars", "salt": "Sodium, Na", "fat": "Total lipid (fat)", "saturated fat": "Fatty acids, total saturated",
    "fibre": "Fiber, total dietary", "protein": "Protein", "calories": "Energy", "carbohydrates": "Carbohydrate, by difference",
    "calcium": "Calcium, Ca", "iron": "Iron, Fe", "potassium": "Potassium, K", "vitamin c": "Vitamin C, total ascorbic acid", "cholesterol": "Cholesterol",
}

IN_MG = {"calcium", "iron", "potassium", "vitamin c", "cholesterol"}
USDA_LINK = {"title": "USDA FoodData Central", "url": "https://fdc.nal.usda.gov/"}


async def name_at_usda(nutrient: str, foods: list[dict]) -> str | None:
    """vitamin B12 is "Vitamin B-12" at USDA. First plain code looks for the name, and then Prism."""
    if nutrient.lower() in NUTRIENTS:
        return NUTRIENTS[nutrient.lower()]
    names = sorted({name for food in foods for name in food["nutrients"]}, key=lambda name: (len(name), name))
    letters = lambda text: re.sub(r"[^a-z0-9]", "", text.lower())
    found = next((name for name in names if letters(name).startswith(letters(nutrient))), None)
    if found or not names:
        return found
    chances = await ask_prism({"wanted": nutrient, **{f"n{i}": name for i, name in enumerate(names)}}, {f"n{i}": f"Is n{i} the same nutrient as wanted?" for i in range(len(names))})
    best = max(chances, key=chances.get)
    return names[int(best[1:])] if chances[best] >= SAME_NUTRIENT else None


def in_100_g(food: dict, nutrient: str, usda: str) -> tuple[Decimal, str] | None:
    """Our copy leaves a nutrient out if it is 0. For the well known ones that is 0. For others we cannot tell if USDA measured it."""
    found = food["nutrients"].get(usda)
    carbs = food["nutrients"].get("Carbohydrate, by difference")
    if nutrient == "sugar" and found and carbs and found["value"] > carbs["value"] + 0.5:
        return None  # sugar is a part of the carbohydrates, so this number at USDA is wrong
    if not found and nutrient not in NUTRIENTS:
        return None
    value = Decimal(str(found["value"])) if found else Decimal(0)
    if nutrient == "salt":
        return value * SALT_IN_SODIUM / 1000, "g"
    return value, found["unit"] if found else "g"


def written(value: Decimal, unit: str) -> str:
    return f"{round(value, 1):f}".removesuffix(".0") + f" {unit}"


def written_range(found: Range, unit: str) -> str:
    low, high = written(found[0], unit), written(found[1], unit)
    return low if low == high else f"{low.removesuffix(f' {unit}')}–{high}"


def add(ranges: list[Range]) -> Range:
    return sum((low for low, _ in ranges), Decimal(0)), sum((high for _, high in ranges), Decimal(0))


def grams_bought(part: Part, food: dict) -> Decimal | None:
    """No weight or quantity means no figure for what they bought."""
    if part.quantity is None:
        return None
    unit = (part.unit or "").lower().strip().rstrip("s.")
    if unit == "ml" and food.get("grams_per_litre"):
        return part.quantity * Decimal(str(food["grams_per_litre"])) / 1000
    drink = any("fl oz" in name for name in food["measures"])  # "2 coffees" are cups. A medium one at USDA is half a litre
    one = "1 cup" if unit in ("cup", "glass", "mug") or drink and unit in ("", "piece", "no") else f"1 {unit}"
    exact = next((grams for name, grams in food["measures"].items() if name == one or name.startswith(f"{one} (")), None)
    if (unit or drink) and exact:
        return part.quantity * Decimal(str(exact))
    spend = part.spend.model_copy(update={"quantity": part.quantity, "unit": part.unit})
    word = part.name.lower().strip()
    itself = next((food["measures"][f"1 {name}"] for name in (word, word.removesuffix("s"), word.removesuffix("es")) if f"1 {name}" in food["measures"]), None)
    if unit in PIECES and itself:  # 12 eggs, and USDA has the weight of "1 egg"
        return count_of(spend) * Decimal(str(itself))
    try:
        measures = usual_measures(food, [spend])
        grams, _ = grams_in_one(spend, food, measures[0] if len(measures) == 1 else None)
        return count_of(spend) * grams
    except ToolError:
        return None


def amount_of(parts: list[Part]) -> str:
    """4 pieces. Empty if they bought it more than once in different amounts."""
    amounts = {(part.quantity, part.unit) for part in parts}
    if len(amounts) != 1 or parts[0].quantity is None:
        return ""
    quantity, unit = amounts.pop()
    return f"{quantity.normalize():f} {unit or ''}".strip() + (f", {len(parts)} times" if len(parts) > 1 else "")


@dataclass
class Nutrients:
    facts: dict  # for the answer
    rows: list[dict] = field(default_factory=list)  # for the screen, with the most first
    title: str = ""
    ask: dict[str, list[str]] = field(default_factory=dict)  # what only the person knows: {"how_much": ["Kebab"], "what_in": ["lunch"]}


async def nutrient_facts(nutrient: str, spends: list[SavedSpend], top: int | None = None, wants_amount: bool = False, per_rupees: Decimal | None = None,
                         said: str = "", asked: str = "", may_ask: tuple[str, ...] = ()) -> Nutrients:
    """How much of a nutrient is in what they bought. wants_amount is if they ask for that, and not only which food has the most.
    said is what the person replied to the question asked. may_ask has the questions that the app did not ask yet."""
    spent = defaultdict(Decimal)
    for spend in spends:
        spent[spend.item] += spend.amount
    items = sorted(spent, key=lambda item: -spent[item])[:MOST_FOODS]
    if not items:
        return Nutrients({})
    parts, unknown = await split_meals([spend for spend in spends if spend.item in items], said, asked)
    if wants_amount and len({part.label for part in parts}) <= A_FEW:
        without = list(dict.fromkeys(part.label for part in parts if part.quantity is None))
        ask = {"what_in": unknown if "what_in" in may_ask else [], "how_much": without if "how_much" in may_ask else []}
        if any(ask.values()) and sum(map(len, ask.values())) <= MOST_TO_ASK:
            return Nutrients({}, ask={name: some for name, some in ask.items() if some})

    nutrient = nutrient.lower()
    by_label = defaultdict(list)
    for part in parts:
        by_label[part.label].append(part)
    price = {label: sum((part.spend.amount for part in some), Decimal(0)) for label, some in by_label.items()}
    names = list(dict.fromkeys(part.name.lower() for part in sorted(parts, key=lambda part: -price[part.label])))
    foods = {}
    for some in await asyncio.gather(*[same_foods(names[i:i + IN_ONE_CALL]) for i in range(0, len(names), IN_ONE_CALL)], return_exceptions=True):
        if isinstance(some, ToolError):
            continue  # USDA does not answer. The web still can
        if isinstance(some, BaseException):
            raise some
        foods.update(some)

    usda = await name_at_usda(nutrient, list(foods.values()))
    if not usda and foods:
        return Nutrients({"nutrient": nutrient, "usda_has_no_numbers_for_this_nutrient": True})
    values = {name: found for name, food in foods.items() if (found := in_100_g(food, nutrient, usda)) is not None}
    unit = next((one for _, one in values.values()), "kcal" if nutrient == "calories" else "mg" if nutrient in IN_MG else "g" if nutrient in NUTRIENTS else None)

    # The web, for what USDA does not have, and for a plate or a piece that USDA does not know the weight of
    no_weight = {part.name.lower() for part in parts if wants_amount and part.quantity is not None and part.name.lower() in foods and grams_bought(part, foods[part.name.lower()]) is None}
    search = [name for name in names if name not in foods or name in no_weight][:MOST_FROM_WEB if len(names) <= A_FEW else 0]
    about = {part.name.lower(): part.what_it_is for part in parts}
    salt = nutrient == "salt"
    web: dict[str, FromWeb] = {}
    for name, found in zip(search, await asyncio.gather(*[from_web(name, "sodium" if salt else nutrient, unit, about.get(name, "")) for name in search])):
        if found:
            if salt:
                for one in ("in_100_g", "in_piece", "in_plate"):
                    setattr(found, one, tuple(value * SALT_IN_SODIUM for value in getattr(found, one)) if getattr(found, one) else None)
            web[name], unit = found, unit or found.unit
    unit = unit or "g"

    def bought(part: Part) -> Range | None:
        name = part.name.lower()
        if part.quantity is None:
            return None
        if name in values and (grams := grams_bought(part, foods[name])) is not None:
            return (grams * values[name][0] / 100,) * 2
        return web[name].of(part.quantity, part.unit, name) if name in web else None

    has = {label: [bought(part) for part in some] for label, some in by_label.items()}
    known = {label: add(some) for label, some in has.items() if all(some)}
    in_100 = {}
    for label, some in by_label.items():
        name = some[0].name.lower()
        if name in values:
            in_100[label] = (values[name][0],) * 2
        elif name in web and web[name].in_100_g:
            in_100[label] = web[name].in_100_g
    source = lambda label: "USDA" if (name := by_label[label][0].name.lower()) in values and name not in web else "web pages" if name in web else ""
    middle = lambda found: -(found[0] + found[1])
    all_known = [one for some in has.values() for one in some if one]
    missing = [label for label in by_label if label not in known and label not in in_100 and by_label[label][0].name.lower() not in web]
    facts = {"nutrient": nutrient, "source": " and ".join(["USDA FoodData Central"] * bool(values) + ["web pages"] * bool(web)) or "nothing was found"}
    rows, title = [], f"{nutrient} in 100 g"

    if per_rupees and not all_known:  # they never said how much they got for the money
        facts["cannot_say_for_the_money"], per_rupees = "no weight or quantity is known for any of these purchases", None
    if per_rupees:  # whole purchases only: the price of the kebab alone is not known
        whole = defaultdict(list)
        for label, some in by_label.items():
            for part, one in zip(some, has[label]):
                whole[part.spend.id].append((part.spend, one))
        by_item = defaultdict(list)
        for some in whole.values():
            if all(one for _, one in some) and some[0][0].amount:
                by_item[some[0][0].item].append((some[0][0].amount, add([one for _, one in some])))
        cost = {item: sum((amount for amount, _ in some), Decimal(0)) for item, some in by_item.items()}
        for_money = lambda total, amount: tuple(value / amount * per_rupees for value in total)
        each = sorted(((item, for_money(add([one for _, one in some]), cost[item])) for item, some in by_item.items()), key=lambda one: middle(one[1]))
        money = rupees(per_rupees)
        if each:
            average = for_money(add([one for some in by_item.values() for _, one in some]), sum(cost.values(), Decimal(0)))
            facts |= {"for_rupees": money, "on_average": written_range(average, unit), "most_for_that_money": [{"item": item, "has": written_range(one, unit)} for item, one in each[:top or len(each)]][:MOST_FOR_THE_MODEL]}
        facts["purchases_left_out_because_their_weight_is_not_known"] = len(whole) - sum(map(len, by_item.values()))
        rows, title = [{"label": item, "value": f"{written_range(one, unit)} for {money}"} for item, one in each], f"{nutrient} for {money}"
    elif wants_amount and known:
        order = sorted(known, key=lambda label: middle(known[label]))
        facts["in_what_they_bought"] = [{"food": label, "amount": amount_of(by_label[label]), "has": written_range(known[label], unit), "from": source(label)} for label in order][:MOST_FOR_THE_MODEL]
        rows, title = [{"label": label, "value": " · ".join(filter(None, [written_range(known[label], unit), amount_of(by_label[label])]))} for label in order], f"{nutrient} in what you bought"
    else:
        order = sorted(in_100, key=lambda label: middle(in_100[label]))
        facts["most_in_100_g"] = [{"item": label, "in_100_g": written_range(in_100[label], unit), "spent": rupees(price[label]), "from": source(label)} for label in order[:top or len(order)]][:MOST_FOR_THE_MODEL]
        rows = [{"label": label, "value": f"{written_range(in_100[label], unit)} in 100 g · {rupees(price[label])}"} for label in order]

    if not per_rupees:
        if all_known and wants_amount:
            facts |= {f"total_{nutrient.replace(' ', '_')}_bought": written_range(add(all_known), unit),
                      "purchases_without_a_weight_that_are_not_in_that_total": len({part.spend.id for label, some in by_label.items() for part, one in zip(some, has[label]) if one is None})}
        # They do not know how much it was, so they get the numbers for one
        single = []
        for label in by_label if wants_amount else ():
            if (found := web.get(by_label[label][0].name.lower())) and label not in known:
                sizes = {"one piece": found.in_piece, "one plate": found.in_plate, "100 g": found.in_100_g}
                got = {"they_got": f"{amount_of(by_label[label])}, but no page has a number for that"} if amount_of(by_label[label]) else {}
                single.append({"food": label, **got, **{f"in {size}": written_range(one, unit) for size, one in sizes.items() if one}})
        if single:
            facts["amount_not_known_so_only_for_one"] = single[:MOST_FOR_THE_MODEL]
            rows = [row for row in rows if row["label"] not in {one["food"] for one in single}] + [{"label": one["food"], "value": " · ".join(f"{value} {size}" for size, value in one.items() if size not in ("food", "they_got"))} for one in single]
    if missing:
        facts["not_found"] = missing[:MOST_NAMED]
    if unknown:
        facts["nobody_said_what_was_in_it"] = unknown[:MOST_NAMED]
    if nutrient == "sugar":
        facts["note"] = SUGAR_NOTE
    pages = {page["url"]: {"title": page["title"][:120], "url": page["url"]} for found in web.values() for page in found.pages}
    facts["sources"] = [*([USDA_LINK] if values else []), *pages.values()]
    return Nutrients(facts, rows[:top] if top else rows, title)
