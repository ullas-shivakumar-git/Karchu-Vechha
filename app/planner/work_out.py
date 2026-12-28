"""Code carries out the plan. All the sums are here, and the model does none of them."""
from collections import Counter, defaultdict
from datetime import date, timedelta
from decimal import Decimal

from app.planner.context import MOST_DAYS_MISSING
from app.planner.cards import key_of
from app.schemas.entry import SavedSpend
from app.utils.dates import write_day

WEEKDAYS = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]
MOST_PARTS = 10  # that the model gets to see
MOST_ON_SCREEN = 100
MOST_NAMED = 8
MOST_GROWN = 5
SAME_DAY = 3  # rent on the 1st, and once on the 3rd, is still on about the same day


def rupees(amount: Decimal) -> str:
    return f"₹{round(amount, 2):f}".removesuffix(".00")


def same_name(name: str | None) -> str:
    return " ".join((name or "").lower().split())


def day_of(spend: SavedSpend) -> date:
    return date.fromisoformat(str(spend.date_posted))


def part_of(spend: SavedSpend, split_by: str) -> str:
    day = day_of(spend)
    if split_by == "day":
        return str(day)
    if split_by == "weekday":
        return WEEKDAYS[day.weekday()]
    if split_by == "week":
        return week_of(day)
    if split_by == "month":
        return f"{day:%B %Y}"
    return str(getattr(spend, split_by) or f"no {split_by}")


def week_of(day: date) -> str:
    monday = day - timedelta(days=day.weekday())
    return f"{write_day(monday)} to {write_day(monday + timedelta(days=6))}"


def empty_parts(split_by: str, first: date, last: date) -> dict[str, list]:
    """A day without a purchase is a day with ₹0, and it must be in the chart and in the averages."""
    if split_by not in ("day", "week", "month"):
        return {}
    fake = [SavedSpend(id="", date_posted=str(first + timedelta(days=i))) for i in range((last - first).days + 1)]
    return {part_of(one, split_by): [] for one in fake}


def average(split_by: str, sums: dict[str, Decimal], first: date) -> dict:
    """A first month with only a few days in it would make the average of a month too low."""
    if split_by == "weekday":
        return {}
    names = list(sums)
    if split_by == "month" and len(names) > 1 and first.day > MOST_DAYS_MISSING + 1:
        names = names[1:]
    found = {f"average_for_one_{split_by}": rupees(sum((sums[name] for name in names), Decimal(0)) / len(names))}
    return {**found, "months_in_the_average": names} if split_by == "month" else found


def purchase(spend: SavedSpend) -> dict:
    return {"item": spend.item, "amount": rupees(spend.amount), "date": str(day_of(spend)), **({"note": spend.description} if spend.description else {})}


def totals_by_item(spends: list[SavedSpend]) -> dict[str, str]:
    totals = defaultdict(Decimal)
    for spend in spends:
        totals[spend.item] += spend.amount
    return {item: rupees(total) for item, total in sorted(totals.items(), key=lambda one: -one[1])}


def full_months(first: date, last: date) -> list[str]:
    months, day = [], first.replace(day=1)
    while day <= last:
        after = (day + timedelta(days=32)).replace(day=1)
        if day >= first and after - timedelta(days=1) <= last:
            months.append(f"{day:%B %Y}")
        day = after
    return months


def one_period(plan, spends: list[SavedSpend], first: date, last: date) -> tuple[dict, dict[str, list]]:
    """All the facts about one time, and its parts for the screen."""
    facts = {"from": str(first), "to": str(last)}
    if not spends:
        return {**facts, "total": "₹0", "purchases": 0, "nothing_found": "nothing in the list fits this"}, {}
    total, days = sum(spend.amount for spend in spends), (last - first).days + 1
    facts |= {
        "total": rupees(total), "purchases": len(spends), "different_items": len({spend.item for spend in spends}),
        "average_for_one_purchase": rupees(total / len(spends)), "average_for_one_day": rupees(total / days), "number_of_days": days,
        "biggest_purchase": purchase(max(spends, key=lambda spend: spend.amount)), "smallest_purchase": purchase(min(spends, key=lambda spend: spend.amount)),
        "first_purchase": purchase(min(spends, key=day_of)), "last_purchase": purchase(max(spends, key=day_of)),
    }
    quantities = defaultdict(Decimal)
    for spend in spends:
        if spend.quantity:
            quantities[spend.unit or "pieces"] += spend.quantity
    if quantities and len({spend.item for spend in spends}) == 1:  # litres of milk and of oil do not add up
        facts["quantity"] = {unit: f"{amount.normalize():f}" for unit, amount in quantities.items()}
        without = sum(1 for spend in spends if not spend.quantity)
        if without:
            facts["purchases_without_a_quantity"] = without
    if plan.split_by in ("nothing", "purchase"):
        return facts, {}

    parts = empty_parts(plan.split_by, first, last)
    for spend in spends:
        parts.setdefault(part_of(spend, plan.split_by), []).append(spend)
    sums = {name: sum((spend.amount for spend in some), Decimal(0)) for name, some in parts.items()}
    by_size = sorted(parts, key=lambda name: -sums[name])
    often = max(parts, key=lambda name: len(parts[name]))
    order = by_size if plan.split_by in ("item", "category", "brand") else sorted(parts, key=WEEKDAYS.index) if plan.split_by == "weekday" else list(parts)
    show = lambda name: {plan.split_by: name, "total": rupees(sums[name]), "purchases": len(parts[name])}
    many = "categories" if plan.split_by == "category" else f"{plan.split_by}s"
    facts |= {f"number_of_{many}": len(parts),
              "highest": show(by_size[0]), "lowest": show(by_size[-1]), "most_often": show(often),
              **average(plan.split_by, sums, first),
              "biggest_parts" if len(parts) > MOST_PARTS else "parts": [show(name) for name in (by_size if len(parts) > MOST_PARTS else order)[:MOST_PARTS]]}
    months = full_months(first, last)
    if plan.split_by == "item" and len(months) > 1:
        bought = {name: {f"{day_of(spend):%B %Y}" for spend in some} for name, some in parts.items()}
        facts["bought_in_every_full_month"] = {"months": months, "items": [name for name in by_size if set(months) <= bought[name]]}
        facts["once_a_month_on_about_the_same_day"] = once_a_month({name: [spend for spend in some if f"{day_of(spend):%B %Y}" in months] for name, some in parts.items()}, months) or "nothing"
    return facts, {name: parts[name] for name in order}


def once_a_month(parts: dict[str, list[SavedSpend]], months: list[str]) -> list[dict]:
    """Things like rent: one purchase in every full month, on about the same day. Milk every day is not one of them."""
    found = []
    for name, some in parts.items():
        days = sorted(day_of(spend).day for spend in some)
        if len(some) == len(months) and len({f"{day_of(spend):%B %Y}" for spend in some}) == len(months) and days[-1] - days[0] <= 2 * SAME_DAY:
            found.append({"item": name, "about_day": days[len(days) // 2], "last_amount": rupees(max(some, key=day_of).amount)})
    return found


def grown(before: dict[str, list], after: dict[str, list]) -> dict:
    """What cost more, or less, in the second time than in the first."""
    total = lambda some: sum((spend.amount for spend in some), Decimal(0))
    more = {name: total(after.get(name, [])) - total(before.get(name, [])) for name in {**before, **after}}
    show = lambda name: {"name": name, "first": rupees(total(before.get(name, []))), "second": rupees(total(after.get(name, []))), "difference": rupees(abs(more[name]))}
    names = sorted(more, key=lambda name: -more[name])
    return {"grew_the_most": [show(name) for name in names if more[name] > 0][:MOST_GROWN] or "nothing", "fell_the_most": [show(name) for name in reversed(names) if more[name] < 0][:MOST_GROWN] or "nothing"}


def fits(plan, spend: SavedSpend) -> bool:
    """Everything in the plan but the period and what Prism decided."""
    return (
        (not plan.weekdays or WEEKDAYS[day_of(spend).weekday()] in plan.weekdays)
        and (plan.more_than is None or spend.amount > plan.more_than)
        and (plan.less_than is None or spend.amount < plan.less_than)
    )


def work_out(plan, saved: list[SavedSpend], counts: dict[str, bool], unsure: list[str], today: date, earlier: dict | None = None) -> tuple[dict, list[dict]]:
    """The facts for the answer, and the rows for the screen. counts says for each thing if it counts."""
    known = [spend for spend in saved if spend.item and spend.amount is not None and spend.date_posted]
    if not known:
        return {"nothing_found": "the list is empty"}, []
    start, end = min(map(day_of, known)), max([*map(day_of, known)])
    periods = [(one.first_day, one.last_day) for one in plan.periods] or [(start, end)]
    inside = lambda spend: any(first <= day_of(spend) <= last for first, last in periods)
    possible = [spend for spend in known if fits(plan, spend) and inside(spend)]
    chosen = [spend for spend in possible if counts.get(key_of(spend))]

    found = [one_period(plan, [spend for spend in chosen if first <= day_of(spend) <= last], first, last) for first, last in periods]
    if len(found) == 1:
        result = dict(found[0][0])
    else:
        result = {"periods": [facts for facts, _ in found]}
        if len(found) == 2:
            sums = [sum((spend.amount for spend in chosen if first <= day_of(spend) <= last), Decimal(0)) for first, last in periods]
            more = max(range(2), key=lambda i: sums[i])
            result["compared"] = {"difference": rupees(abs(sums[1] - sums[0])), "more_in_the_one_from": str(periods[more][0]), "to": str(periods[more][1])} if sums[0] != sums[1] else "both are the same"
            if plan.split_by in ("item", "category", "brand"):
                result |= grown(found[0][1], found[1][1])
    result["counted"] = totals_by_item(chosen)
    result["how_many_times"] = dict(Counter(spend.item for spend in chosen).most_common())
    if plan.leave_out:
        gone = totals_by_item([spend for spend in possible if same_name(spend.item) in map(same_name, plan.leave_out)])
        result["left_out_because_they_said_so"] = gone or "nothing with that name is in the list"
    for name, yes in (("not_sure_but_counted", True), ("not_sure_and_not_counted", False)):
        some = totals_by_item([spend for spend in possible if key_of(spend) in unsure and bool(counts.get(key_of(spend))) is yes])
        if some:
            result[name] = dict(list(some.items())[:MOST_NAMED])
    if earlier is not None and (earlier.get("from"), earlier.get("to")) == (result.get("from"), result.get("to")):
        before, now = earlier.get("counted") or {}, result["counted"]
        result["compared_with_earlier_answer"] = {
            "earlier_total": earlier.get("total", "not known"),
            "counted_now_but_not_then": {item: now[item] for item in now if item not in before} if before else "not known",
            "counted_then_but_not_now": {item: before[item] for item in before if item not in now},
        }
    return result, rows_for_screen(plan, chosen, found, periods)


def rows_for_screen(plan, chosen: list[SavedSpend], found: list, periods: list) -> list[dict]:
    if plan.show == "words" or not chosen:
        return []
    if plan.split_by == "purchase":
        newest = sorted(chosen, key=(lambda spend: spend.amount) if plan.top else day_of, reverse=True)[:plan.top]
        return [{"label": f"{spend.item}, {write_day(day_of(spend))}", "value": rupees(spend.amount)} for spend in newest]
    if plan.split_by == "nothing":
        if len(periods) > 1:
            return [{"label": f"{write_day(first)} to {write_day(last)}", "value": facts["total"]} for (first, last), (facts, _) in zip(periods, found)]
        return [{"label": item, "value": total} for item, total in list(totals_by_item(chosen).items())[:plan.top]]
    return [{"label": (f"{first:%b}: " if len(periods) > 1 else "") + name, "value": rupees(sum((spend.amount for spend in some), Decimal(0)))}
            for (first, _), (_, parts) in zip(periods, found) for name, some in list(parts.items())[:plan.top if plan.split_by in ("item", "category", "brand") else None]]
