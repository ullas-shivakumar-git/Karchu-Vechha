"""The 23 messages of live_changes, and what is right."""
import json, pathlib, re

from evaluation.questions import SPENDS

CARDS = (pathlib.Path(__file__).parent / "cards.json").read_text(encoding="utf-8")
DAY = "2026-12-28"
LIST = SPENDS + [{"id": i, "item": n, "amount": a, "category": c, "date_posted": DAY} for i, n, a, c in
                 [("cig", "cigarette", "80", "Other"), ("cig2", "cigarette", "50", "Other"), ("keb", "kebab", "70", "Eating out"), ("kus", "kushka", "40", "Eating out")]]
CIG = [{"text": "The person said: Cigarette 80 and 50."}, {"text": "Saved cigarette ₹80", "id": "cig"}, {"text": "Saved cigarette ₹50", "id": "cig2"}]
LUNCH = [{"text": "The person said: Yeah, I spent ₹70 for kebab and another ₹40 for kushka."}, {"text": "Saved kebab ₹70", "id": "keb"}, {"text": "Saved kushka ₹40", "id": "kus"}]
WEEK = [{"text": "The person said: Draw my daily spending for the past week.", "kind": "question"}, {"text": "You showed a chart: All your spends. You answered: You spent ₹2090 from 21 Dec to 27 Dec 2026. The highest was ₹671 on Wednesday, and the lowest ₹120 on Thursday.", "kind": "question"}]

amounts = lambda r: sorted(float(e["amount"] or 0) for e in r["entries"])
fixes = lambda r: sorted((tuple(f["ids"]), f["delete"], str(f["changes"].get("amount", ""))) for f in r["fixes"])
cards = lambda r: bool(r["entries"] or r["fixes"])
joined = lambda r: fixes(r) == [(("keb",), True, ""), (("kus",), True, "")] and [(e["item"].lower(), float(e["amount"] or 0), e["category"]) for e in r["entries"]] == [("lunch", 110.0, "Eating out")]
one_change = lambda r, i, a: len(r["fixes"]) == 1 and not r["entries"] and r["fixes"][0]["ids"] == [i] and float(r["fixes"][0]["changes"]["amount"]) == a
CASES = [
    ("kn-IN", CIG[:0], "ನಾನು total ಆಗಿ ಇವತ್ತು cigarette-ಗೆ first ₹80 ಖರ್ಚು ಮಾಡಿದೆ. ಅದಾದಮೇಲೆ ಇವತ್ತು ಮತ್ತೆ ₹50 ಅದಾದಮೇಲೆ ₹150.", lambda r: amounts(r) == [50, 80, 150]),
    ("kn-IN", CIG, "actually ಇನ್ನು 80 ಅಲ್ಲ 75 ರೂಪಾಯಿ.", lambda r: one_change(r, "cig", 75)),
    ("en-IN", LUNCH, "Instead of making 2 cards, let's make only one card, naming lunch.", joined),
    ("en-IN", LUNCH, "What I mean is remove the last 2 cards, right, the kebab and Kushka, and make it as one card. Name it lunch.", joined),
    ("en-IN", LUNCH, "Add description to the kebab as with friends.", lambda r: len(r["fixes"]) == 1 and r["fixes"][0]["ids"] == ["keb"] and "friends" in r["fixes"][0]["changes"].get("description", "")),
    ("en-IN", LUNCH, "Make the kebab 90, and how much did I spend on travel in total?", lambda r: one_change(r, "keb", 90) and r["answer"]),
    ("en-IN", [], "I paid 60 for an auto today. How much did I spend on milk in November?", lambda r: amounts(r) == [60] and not r["fixes"] and r["answer"]),
    ("en-IN", [], "Delete the movie ticket.", lambda r: len(r["fixes"]) == 1 and len(r["fixes"][0]["ids"]) == 2 and r["fixes"][0]["delete"]),
    ("en-IN", [], "Delete the movie ticket from 14 November, and add popcorn for 200.", lambda r: len(r["fixes"]) == 1 and len(r["fixes"][0]["ids"]) == 1 and amounts(r) == [200]),
    ("en-IN", [], "Remove the gold ring that I bought.", lambda r: not cards(r) and r["question"]),
    ("hi-IN", [], "मैंने दूध 54 रुपये में और दो समोसे 60 रुपये में लिए।", lambda r: amounts(r) == [54, 60] and not any(e["brand"] or e["description"] for e in r["entries"])),
    ("en-IN", [], "I bought milk today.", lambda r: amounts(r) == [0]),
    ("en-IN", WEEK, "Thursday is only 120.", lambda r: not cards(r) and r["answer"]),
    ("en-IN", WEEK, "No, the total should be 2500.", lambda r: not cards(r) and r["answer"]),
    ("en-IN", WEEK, "It should not have detergent in the total.", lambda r: not cards(r) and "1880" in (r["answer"] or "")),
    ("en-IN", [], "Okay, so list the food which is high in saturated fat. Get me the top 10.", lambda r: not cards(r) and r["charts"] and len(r["charts"][0]["bars"]) == 10 and " g in 100 g" in r["charts"][0]["bars"][0]["text"]),
    ("en-IN", [], "I want to know if cigarette is good or bad for health.", lambda r: not cards(r) and "WHO" in (r["answer"] or "") and r["work"]["result"]["sources"]),
    ("en-IN", [], "How much salt a day is okay, what does WHO say?", lambda r: not cards(r) and re.search(r"\b(5|2000|2,000) ?(g|mg)", r["answer"] or "")),
    ("en-IN", [], "Which of my foods have the most vitamin B12?", lambda r: not cards(r) and r["charts"] and "g in 100 g" in r["charts"][0]["bars"][0]["text"]),
    ("en-IN", [], "What is kushka?", lambda r: not cards(r) and "rice" in (r["answer"] or "").lower()),
    ("en-IN", [], "How much sugar is in the food I bought, and what does WHO say about sugar?", lambda r: not cards(r) and r["charts"] and "WHO" in (r["answer"] or "")),
    ("en-IN", [], "What repeats on the same day every month?", lambda r: not cards(r) and "rent" in (r["answer"] or "") + str(r["charts"])),
    ("en-IN", [], "Which category grew the most from October to November?", lambda r: not cards(r) and r["answer"]),
]
