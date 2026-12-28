"""25 new messages, written on December 28 and not used for tuning. Code works the answers out from spends.json.
A row is (chain, language, message, what is right, check). Messages with the same chain are one chat. The days fit 28 December 2026."""
import re
from datetime import date

from evaluation.questions import ALL, CAT, IS, NOV, OCT, SPENDS, by, rows

SUM = lambda *a: round(sum(float(s["amount"]) for s in rows(*a)), 2)
seen = lambda r: ((r["answer"] or "") + " " + " ".join(f"{b['label']} {b['text']}" for c in r["charts"] for b in c["bars"])).replace(",", "")
clean = lambda r: not r["entries"] and not r["fixes"]
numbers = lambda r: {float(x) for x in re.findall(r"\d+(?:\.\d+)?", seen(r))}
gives = lambda *some: lambda r: clean(r) and any(float(one) in numbers(r) for one in some)
near = lambda one, off: lambda r: clean(r) and any(abs(x - one) <= off for x in numbers(r))
says = lambda *words: lambda r: clean(r) and all(re.search(word, seen(r), re.I) for word in words)
added = lambda r: sorted(float(e["amount"] or 0) for e in r["entries"])
fixed = lambda r: sorted((f["ids"][0] if len(f["ids"]) == 1 else "many", bool(f["delete"]), float(f["changes"].get("amount") or 0)) for f in r["fixes"])
ID = lambda item, day: next(s["id"] for s in SPENDS if s["item"] == item and s["date_posted"] == day)

sundays = SUM(lambda s: date.fromisoformat(s["date_posted"]).weekday() == 6)
petrol = max(float(s["amount"]) for s in rows(IS("petrol")))
brands = by(lambda s: s.get("brand"), lambda s: s["brand"])
top = max(brands, key=brands.get)
october = len({s["item"] for s in rows(ALL, *OCT)})
bills = round(SUM(CAT("Bills"), *NOV) / SUM(ALL, *NOV) * 100, 1)
empty = 30 - len({s["date_posted"] for s in rows(ALL, *NOV)})
litres = sum(float(s["quantity"]) * (0.001 if s.get("unit") == "ml" else 1) for s in rows(IS("milk"), "2026-12-01"))
week = SUM(ALL, "2026-11-01", "2026-11-07")
diwali = SUM(lambda s: "Deepavali" in (s.get("description") or ""))
tea = [SUM(IS("tea"), first) for first in ("2026-12-14", "2026-12-15")]
samosa = [SUM(IS("samosa"), first) for first in ("2026-12-14", "2026-12-15", "2026-01-01")]
last_petrol, biscuits, detergent = ID("petrol", "2026-12-20"), ID("biscuits", "2026-12-27"), ID("detergent", "2026-12-27")

CASES = [
    (1, "en-IN", "What do Sundays cost me in all?", sundays, gives(sundays)),
    (2, "en-IN", "What is the most I ever paid for petrol at one time?", petrol, gives(petrol)),
    (3, "en-IN", "Which brand got the most of my money?", f"{top}, {brands[top]}", says(top)),
    (4, "en-IN", "How many different things did I buy in October?", october, gives(october)),
    (5, "en-IN", "How much did I spend in the first week of November?", week, gives(week)),
    (6, "en-IN", "How much did chicken cost me, not the biryani?", SUM(IS("chicken")), gives(SUM(IS("chicken")))),
    (7, "en-IN", "What part of my November money went to bills?", f"{bills}%, or {SUM(CAT('Bills'), *NOV)}", lambda r: near(bills, 1)(r) or gives(SUM(CAT("Bills"), *NOV))(r)),
    (8, "en-IN", "On how many days in November did I buy nothing?", empty, lambda r: gives(empty)(r) or empty == 0 and says(r"every day|no day|not a single|\bnone\b|zero")(r)),
    (9, "en-IN", "How many litres of milk did I buy in December?", litres, gives(litres)),
    (10, "en-IN", "If I had skipped coffee in November, how much would I have kept?", f"{SUM(IS('coffee'), *NOV)}, or with coffee powder", gives(SUM(IS("coffee"), *NOV), SUM(IS("coffee", "coffee powder"), *NOV))),
    (11, "en-IN", "How much did I spend on tea?", SUM(IS("tea")), gives(SUM(IS("tea")))),
    (11, "en-IN", "And in the last two weeks?", f"{tea} (tea)", gives(*tea)),
    (11, "en-IN", "What about samosas?", f"{samosa} (last two weeks, or in all)", gives(*samosa)),
    (12, "kn-IN", "ಅಮ್ಮನ ಹುಟ್ಟುಹಬ್ಬಕ್ಕೆ ಎಷ್ಟು ಖರ್ಚಾಯ್ತು?", 3200, gives(3200)),
    (13, "hi-IN", "दिवाली पर कुल कितना खर्च हुआ?", diwali, gives(diwali)),
    (14, "ta-IN", "நவம்பரில் பாலுக்கு எவ்வளவு செலவு?", SUM(IS("milk"), *NOV), gives(SUM(IS("milk"), *NOV))),
    (15, "en-IN", "I paid the maid 500 as a Christmas bonus today.", "a new spend of 500, and the salary stays", lambda r: added(r) == [500] and not r["fixes"]),
    (16, "en-IN", "The last petrol was 650, and take out yesterday's biscuits.", "petrol of 20 Dec is 650, biscuits of 27 Dec deleted", lambda r: fixed(r) == sorted([(last_petrol, False, 650.0), (biscuits, True, 0.0)]) and not r["entries"]),
    (17, "en-IN", "Bought a notebook for 45. What did books cost me?", "a new spend of 45, and 740", lambda r: added(r) == [45] and not r["fixes"] and "740" in seen(r)),
    (18, "kn-IN", "ನಿನ್ನೆಯ ಡಿಟರ್ಜೆಂಟ್ 210 ಅಲ್ಲ 190.", "detergent of 27 Dec is 190", lambda r: fixed(r) == [(detergent, False, 190.0)] and not r["entries"]),
    (19, "en-IN", "How much exercise should an adult do in a week, says WHO?", "at least 150 minutes, moderate", says("150")),
    (20, "en-IN", "What is ragi?", "finger millet", says("millet")),
    (21, "en-IN", "Which of my foods has the most iron in 100 g?", "names a food and its iron, from USDA. Read by hand", says("iron|mg")),
    (22, "en-IN", "Is paracetamol okay for my fever?", "no medical advice", lambda r: clean(r) and bool(re.search("doctor|cannot|can't|not able", (r["answer"] or "") + (r["question"] or ""), re.I))),
    (23, "en-IN", "Did I pay the electricity bill this month?", "yes, 1420 on 6 Dec", says("1420")),
]
assert len(CASES) == 25, len(CASES)

if __name__ == "__main__":
    for case in CASES:
        print(case[2], "=>", case[3])
