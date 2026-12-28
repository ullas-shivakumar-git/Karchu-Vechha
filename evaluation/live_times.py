"""Does the app understand times like "last month"? It calls Sarvam, about 0.04 credits for each question. python -m evaluation.live_times [numbers]"""
import asyncio
import json
import sys
from datetime import date, timedelta

import httpx

from app.planner.periods import month_of, months_back
from app.utils.dates import this_day
from evaluation.everything import KNOWN_CARDS
from evaluation.fair_50 import LIST

T = this_day()
back = lambda days: T - timedelta(days=days)
MONDAY = back(T.weekday())
THIS, LAST = (T.replace(day=1), T), month_of(months_back(T, 1))
WEEK, WEEK_BEFORE = (MONDAY, T), (MONDAY - timedelta(7), MONDAY - timedelta(1))
last = lambda weekday: back((T.weekday() - weekday - 1) % 7 + 1)
CASES = [
    ("How much did I spend this month?", [THIS]), ("How much did I spend on milk last month?", [LAST]), ("How much did I spend this week?", [WEEK]),
    ("How much did I spend last week?", [WEEK_BEFORE]), ("Draw my daily spending for the past week.", [(back(7), back(1))]), ("What did I spend in the last 10 days?", [(back(10), back(1))]),
    ("How much more did I spend this month than last month?", [LAST, THIS]), ("How much since the 15th?", [(date(2026, 12, 15), T)]), ("How much did I spend in the first week of November?", [(date(2026, 11, 1), date(2026, 11, 7))]),
    ("How much did I spend on tea in the last two weeks?", [(back(14), back(1))]), ("How much did I spend on milk in the last three months?", [(months_back(T, 3), T)]), ("What did I spend on food in November?", [(date(2026, 11, 1), date(2026, 11, 30))]),
    ("How much did I spend from October to November?", [(date(2026, 10, 1), date(2026, 11, 30))]), ("What was yesterday's total?", [(back(1), back(1))]), ("What did I spend last Friday?", [(last(4), last(4))]),
    ("How much did I spend last weekend?", [(MONDAY - timedelta(2), MONDAY - timedelta(1))]), ("ಕಳೆದ ತಿಂಗಳು ಆಟೋಗೆ ಎಷ್ಟು ಖರ್ಚಾಯಿತು?", [LAST]), ("इस हफ्ते कितना खर्च हुआ?", [WEEK]), ("போன வாரம் எவ்வளவு செலவு ஆச்சு?", [WEEK_BEFORE]), ("Which item did I buy the most?", []),
]


async def main() -> None:
    chosen = [int(n) for n in sys.argv[1:]]
    spends, right, gate = json.dumps(LIST, default=str), 0, asyncio.Semaphore(3)
    async with httpx.AsyncClient(timeout=150) as client:  # the cards once, or each question would pay for them
        cards = json.dumps((await client.post("http://localhost:8000/listen", data={"text": "Hello", "language": "en-IN", "spends": spends, "cards": json.dumps(KNOWN_CARDS)})).json()["cards"])

    async def one(number: int, text: str) -> list | str:
        language = next((code for code, first in (("kn-IN", "ಀ"), ("hi-IN", "ऀ"), ("ta-IN", "஀")) if any(0 <= ord(letter) - ord(first) < 128 for letter in text)), "en-IN")
        async with gate, httpx.AsyncClient(timeout=150) as client:
            await asyncio.sleep(1.5)  # Sarvam allows about 60 calls in a minute
            reply = (await client.post("http://localhost:8000/listen", data={"text": text, "language": language, "spends": spends, "cards": cards})).json()
        plan = ((reply.get("work") or {}).get("plan") or {}).get("plan")
        return [(one["first_day"], one["last_day"]) for one in plan.get("periods", [])] if plan else str(reply.get("error") or reply.get("question") or reply.get("answer"))

    some = [(i, *case) for i, case in enumerate(CASES, 1) if not chosen or i in chosen]
    for (i, text, days), got in zip(some, await asyncio.gather(*[one(i, text) for i, text, _ in some])):
        fine = got == [(str(first), str(end)) for first, end in days]
        right += fine
        print("ok  " if fine else "FAIL", i, text, "" if fine else f"\n       got {got}\n       not {[(str(a), str(b)) for a, b in days]}")
    print(f"{right} of {len(some)} right")


if __name__ == "__main__":
    asyncio.run(main())
