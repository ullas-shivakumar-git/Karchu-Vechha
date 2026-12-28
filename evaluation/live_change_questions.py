"""Measures the Prism questions of ChangeList on messages where we know the right reply. It calls Sarvam: about 0.1 credits. Run it by hand.

Each line: message, operation, what they say about the saved one, what they say about the new one, values that were said, values that were not.
"""
import asyncio
import datetime
import json

from app.harness.judge import calendar
from app.services.sarvam_gateway import ask_prism, close_client

TODAY = f"Tuesday, 2026-12-29. {calendar(datetime.date(2026, 12, 29))}"
M = [
    ("Delete yesterday's detergent.", "remove", "day", "", {"which": "detergent", "old_day": "2026-12-28"}, {"old_day": "2026-12-20", "every": True}),
    ("Delete the milk.", "remove", "", "", {"which": "milk"}, {"old_day": "2026-12-27", "every": True}),
    ("The petrol was 600, not 500.", "change", "price", "price", {"which": "petrol", "old_price": 500, "new_price": 600}, {"brand": "Shell"}),
    ("The gym fee was 1250.", "change", "", "price", {"which": "gym fee", "new_price": 1250}, {"old_price": 1200, "old_day": "2026-12-15"}),
    ("Change last Sunday's pizza to 450.", "change", "day", "price", {"which": "pizza", "old_day": "2026-12-27", "new_price": 450}, {"new_day": "2026-12-20"}),
    ("Move the pizza to yesterday.", "change", "", "day", {"which": "pizza", "new_day": "2026-12-28"}, {"new_price": 450}),
    ("Delete all my coffees.", "remove", "", "", {"which": "coffee", "every": True}, {"old_price": 20}),
    ("Remove the 360 rupee movie ticket.", "remove", "price", "", {"which": "movie ticket", "old_price": 360}, {"old_day": "2026-12-20", "every": True}),
    ("I bought milk for 54.", "add", "", "price", {"which": "milk", "new_price": 54}, {"new_day": "2026-12-28", "quantity": 2, "brand": "Nandini"}),
    ("I bought milk yesterday for 54.", "add", "", "price day", {"which": "milk", "new_price": 54, "new_day": "2026-12-28"}, {"quantity": 1}),
    ("Two litres of Nandini milk, 108 rupees.", "add", "", "price quantity brand", {"which": "milk", "quantity": 2, "brand": "Nandini", "new_price": 108}, {"new_day": "2026-12-28"}),
    ("I bought milk.", "add", "", "", {"which": "milk"}, {"new_price": 54, "quantity": 1}),
    ("Add 3 samosas, 15 each.", "add", "", "price quantity", {"which": "samosa", "quantity": 3}, {"new_day": "2026-12-28", "brand": "Haldiram"}),
    ("Join the kebab and the kushka into one, called lunch.", "join", "", "", {"which": "kebab and kushka"}, {"new_price": 110}),
    ("Make the cake 600.", "change", "", "price", {"which": "cake", "new_price": 600}, {"quantity": 2, "old_day": "2026-12-23"}),
    ("The shirt was from Zudio.", "change", "", "brand", {"which": "shirt", "brand": "Zudio"}, {"new_price": 700}),
    ("Remove the two tea entries from 14 December.", "remove", "day", "", {"which": "tea", "old_day": "2026-12-14", "every": True}, {"old_price": 20}),
    ("कल का डिटर्जेंट हटा दो।", "remove", "day", "", {"which": "detergent", "old_day": "2026-12-28"}, {"every": True, "old_price": 210}),
    ("दूध 54 रुपये का था, 56 का नहीं।", "change", "price", "price", {"which": "milk", "old_price": 56, "new_price": 54}, {"new_day": "2026-12-28"}),
    ("मैंने कल 200 का पेट्रोल भरवाया।", "add", "", "price day", {"which": "petrol", "new_price": 200, "new_day": "2026-12-28"}, {"quantity": 2}),
    ("ಸಮೋಸ ಡಿಲೀಟ್ ಮಾಡು", "remove", "", "", {"which": "samosa"}, {"old_day": "2026-12-25", "every": True}),
    ("ನಿನ್ನೆಯ ಹಾಲು ಡಿಲೀಟ್ ಮಾಡು", "remove", "day", "", {"which": "milk", "old_day": "2026-12-28"}, {"old_price": 56, "every": True}),
    ("ನಿನ್ನೆ ಹಾಲಿಗೆ 54 ರೂಪಾಯಿ ಕೊಟ್ಟೆ.", "add", "", "price day", {"which": "milk", "new_price": 54, "new_day": "2026-12-28"}, {"brand": "Nandini"}),
    ("நேற்று வாங்கிய மருந்தை நீக்கு.", "remove", "day", "", {"which": "medicine", "old_day": "2026-12-28"}, {"old_price": 300}),
]
SAID = {  # field: how a value of the step is asked
    "which": "Does message name {value}, also in another language or script?",
    "every": "Does message mean all of the purchases of that kind, and not only one?",
    "old_day": "Is {value} a day that message names? Use today to work out words like yesterday.",
    "new_day": "Is {value} a day that message names? Use today to work out words like yesterday.",
    "old_price": "Does message say the price {value}?", "new_price": "Does message say the price {value}?",
    "quantity": "Does message say the quantity {value}?", "brand": "Does message say the brand or shop {value}?",
}
OPS = {"add": "Does message tell about a new purchase, that is to be added to the list?", "remove": "Does message ask to remove a saved purchase?",
       "change": "Does message ask to correct or change something in a saved purchase?", "join": "Does message ask to make several saved purchases into one?"}
FIELDS = {  # field: (short question, question about the saved one, question about the new value)
    "day": ("Does message name a day or date?", "Does message say on which day the saved purchase was made?", "Does message say what the day of the purchase should be?"),
    "price": ("Does message name a price?", "Does message say which price the saved purchase has now, before the change?", "Does message say what the price should be?"),
    "quantity": ("Does message name how many or how much was bought?", "Does message say how many or how much the saved purchase has now, before the change?", "Does message say how many or how much was bought?"),
    "brand": ("Does message name a brand or a shop?", "Does message say which brand or shop the saved purchase has now, before the change?", "Does message say what the brand or shop should be?"),
}
WORDS = {"remove": ("delete", "remove"), "join": ("join", "one card", "into one"), "change": ("change", "make the", "move", "not "), "add": ("add", "bought", "spent", "paid")}


async def main():
    async def one(line):
        text, op, old, new, right, wrong = line
        ask = {f"op_{name}": question for name, question in OPS.items()}
        for name, three in FIELDS.items():
            ask |= {f"{kind}_{name}": question for kind, question in zip(("any", "old", "new"), three)}
        for kind, values in (("yes", right), ("no", wrong)):
            ask |= {f"{kind}_{name}": SAID[name].format(value=value) for name, value in values.items()}
        return line, await ask_prism({"today": TODAY, "message": text}, ask)

    found = []
    for i in range(0, len(M), 6):
        found += await asyncio.gather(*map(one, M[i:i + 6]))
    await close_client()
    json.dump([[line[0], got] for line, got in found], open("logs/change_questions.json", "w", encoding="utf-8"), ensure_ascii=False)
    pairs = {}
    for (text, op, old, new, right, wrong), got in found:
        for name in OPS:
            pairs.setdefault("operation, Prism", []).append((name == op, got[f"op_{name}"], text, name))
        for name in FIELDS:
            is_old, is_new = name in old.split(), name in new.split()
            pairs.setdefault(f"any {name}", []).append((is_old or is_new, got[f"any_{name}"], text, ""))
            if op != "add":
                pairs.setdefault(f"old {name}", []).append((is_old, got[f"old_{name}"], text, ""))
            if op != "remove":
                pairs.setdefault(f"new {name}", []).append((is_new, got[f"new_{name}"], text, ""))
        for kind, values in (("yes", right), ("no", wrong)):
            for name in values:
                pairs.setdefault(f"said {name}", []).append((kind == "yes", got[f"{kind}_{name}"], text, str(values[name])))
    for name, some in pairs.items():
        yes, no = sorted(one[1] for one in some if one[0]), sorted((one[1] for one in some if not one[0]), reverse=True)
        print(f"{name:18} yes from {yes[0] if yes else 9:.2f} (of {len(yes)}), no up to {no[0] if no else 0:.2f} (of {len(no)})")
        for good, score, text, value in some:
            if good != (score >= 0.5):
                print(f"      wrong at 0.5: should be {'yes' if good else 'no '} {score:.2f}  {value:12} {text}")
    code = [next((name for name, words in WORDS.items() if any(word in line[0].lower() for word in words)), None) for line in M]
    print("operation by code words:", sum(a == line[1] for a, line in zip(code, M)), "of", len(M), [(line[0], a) for a, line in zip(code, M) if a != line[1]])


if __name__ == "__main__":
    asyncio.run(main())
