"""55 messages that use only what both apps can do, for our app and Bahi Khata.

Both get the same spends with only a name, an amount, a category and a day. Shop, note and quantity are empty in both.
The right totals are worked out here from the spends. Today is 28 December 2026.
The last five name no time. There the total must be right for the time that the answer names, and asking back is a miss.
"""
import re

from evaluation.questions import SPENDS

EMPTY = {"brand": None, "description": None, "quantity": None, "unit": None}
LIST = [{**spend, **EMPTY} for spend in SPENDS]


def total(first, last, item=None):
    """What was spent from one day to another, such as '11-01' to '11-30', on one item or on everything."""
    return sum(float(s["amount"]) for s in LIST if first <= s["date_posted"][5:] <= last and item in (None, s["item"]) and s["amount"])


OCT, NOV, DEC, WEEK = ("10-01", "10-31"), ("11-01", "11-30"), ("12-01", "12-28"), ("12-21", "12-27")
add = lambda day, *things: ("add", day, things)
change = lambda spend, **new: ("change", spend, new)
guess = lambda item=None: ("guess", {"whole list": total("09-28", "12-28", item), "this month": total(*DEC, item), "last month": total(*NOV, item)})
delete = lambda spend: ("delete", spend)

# (group, language, message, what is right). A message in the group "follow-up" that starts with And or What about belongs to the one before it
Q = [
    ("everything", "en", "What did I spend from 14 to 20 December?", total("12-14", "12-20")),
    ("everything", "en", "How much did I spend yesterday?", total("12-27", "12-27")),
    ("everything", "en", "What was my total spending in November?", total(*NOV)),
    ("everything", "en", "How much did I spend from 10 to 20 October?", total("10-10", "10-20")),
    ("everything", "en", "How much money went out on 26 December?", total("12-26", "12-26")),
    ("everything", "en", "How much have I spent so far this month?", total(*DEC)),
    ("everything", "hi", "अक्टूबर में कुल कितना खर्च हुआ?", total(*OCT)),
    ("everything", "kn", "ಇವತ್ತು ಎಷ್ಟು ಖರ್ಚು ಮಾಡಿದೆ?", total("12-28", "12-28")),
    ("one thing", "en", "How much did I spend on petrol in November?", total(*NOV, "petrol")),
    ("one thing", "en", "How much did I spend on eggs this month?", total(*DEC, "eggs")),
    ("one thing", "en", "How much did I pay for electricity in October?", total(*OCT, "electricity")),
    ("one thing", "en", "What did tomatoes cost me in November?", total(*NOV, "tomato")),
    ("one thing", "en", "How much did I spend on pizza this month?", total(*DEC, "pizza")),
    ("one thing", "en", "How much rent did I pay in December?", total(*DEC, "house rent")),
    ("one thing", "en", "How much did I spend on paneer in October?", total(*OCT, "paneer")),
    ("one thing", "en", "How much did bananas cost me last week?", total(*WEEK, "banana")),
    ("one thing", "hi", "पिछले महीने प्याज़ पर कितना खर्च हुआ?", total(*NOV, "onion")),
    ("one thing", "kn", "ನವೆಂಬರ್‌ನಲ್ಲಿ ಮೊಸರಿಗೆ ಎಷ್ಟು ಖರ್ಚಾಯ್ತು?", total(*NOV, "curd")),
    ("one thing", "ta", "அக்டோபரில் பெட்ரோலுக்கு எவ்வளவு செலவு?", total(*OCT, "petrol")),
    ("one thing", "te", "ఈ నెల పాలకు ఎంత ఖర్చు అయింది?", total(*DEC, "milk")),
    ("one thing", "mr", "नोव्हेंबरमध्ये बटाट्यावर किती खर्च झाला?", total(*NOV, "potato")),
    ("one thing", "en", "How much did I spend on gold in November?", "nothing"),
    ("follow-up", "en", "How much did I spend on masala dosa in November?", total(*NOV, "masala dosa")),
    ("follow-up", "en", "And in December?", total(*DEC, "masala dosa")),
    ("follow-up", "en", "How much did I spend on milk in October?", total(*OCT, "milk")),
    ("follow-up", "en", "And on curd?", total(*OCT, "curd")),
    ("follow-up", "en", "How much did I spend on petrol in December?", total(*DEC, "petrol")),
    ("follow-up", "en", "What about auto?", total(*DEC, "auto")),
    ("add", "en", "I bought mangoes for 120.", add("12-28", ("mango", 120))),
    ("add", "en", "Paid 250 for a haircut yesterday.", add("12-27", ("haircut", 250))),
    ("add", "en", "Tea 15 and samosa 20.", add("12-28", ("tea", 15), ("samosa", 20))),
    ("add", "en", "Bread 45, butter 60 and jam 90.", add("12-28", ("bread", 45), ("butter", 60), ("jam", 90))),
    ("add", "hi", "आज सब्ज़ी पर 80 रुपये खर्च हुए।", add("12-28", ("vegetables", 80))),
    ("add", "kn", "ನಿನ್ನೆ ಬಸ್ ಟಿಕೆಟ್‌ಗೆ 30 ರೂಪಾಯಿ ಕೊಟ್ಟೆ.", add("12-27", ("bus ticket", 30))),
    ("add", "en", "Soap was 40, no, 45.", add("12-28", ("soap", 45))),
    ("add", "hi", "Dhai sau ka petrol bharwaya.", add("12-28", ("petrol", 250))),
    ("add", "ta", "நேற்று மருந்து 150 ரூபாய்க்கு வாங்கினேன்.", add("12-27", ("medicine", 150))),
    ("change", "en", "Yesterday's biscuits were 50, not 40.", change("s324", amount=50)),
    ("change", "en", "Make the cake 600.", change("s313", amount=600)),
    ("change", "en", "The gym fee was 1250.", change("s285", amount=1250)),
    ("change", "hi", "कल का ऑटो 110 का था, 90 का नहीं।", change("s326", amount=110)),
    ("change", "en", "The saree was bought on 19 December, not 18.", change("s295", date_posted="2026-12-19")),
    ("change", "en", "The movie ticket on 20 December was 380.", change("s301", amount=380)),
    ("delete", "en", "Delete yesterday's detergent.", delete("s325")),
    ("delete", "en", "Remove the cooking oil from 20 December.", delete("s299")),
    ("delete", "kn", "ಕೇಕ್ ಅಳಿಸಿ.", delete("s313")),
    ("careful", "en", "I bought a new pillow today.", "asks for the price"),
    ("careful", "en", "Delete the milk.", "asks which one, or offers them to choose from"),
    ("careful", "en", "Delete the pen drive I bought.", "says that it is not in the list"),
    ("careful", "en", "Tell me a joke.", "politely says no, and saves nothing"),
    ("no time", "en", "How much did I spend on onions?", guess("onion")),
    ("no time", "en", "What did cooking oil cost me?", guess("cooking oil")),
    ("no time", "hi", "केले पर कितना खर्च हुआ?", guess("banana")),
    ("no time", "kn", "ಟೊಮೆಟೊಗೆ ಎಷ್ಟು ಖರ್ಚಾಯ್ತು?", guess("tomato")),
    ("no time", "en", "How much have I spent?", guess()),
]


def words(r):
    return " ".join([r["answer"] or "", r["question"] or "", *[f"{b['label']} {b['text']}" for c in r["charts"] for b in c["bars"]]]).replace(",", "")


def says(r, number):
    return re.search(rf"(?<![\d.]){number:g}(?![\d]|\.\d)" if number < 1e6 else str(number), words(r)) is not None


def right(want, r):
    """The same marks for both apps. An answer is also read by hand afterwards."""
    quiet = not r["entries"] and not r["fixes"]
    if isinstance(want, float):
        return quiet and bool(r["answer"]) and says(r, want)
    if want == "nothing":
        return quiet and bool(re.search(r"nothing|not? |₹0|\b0\b", words(r)))
    if want == "asks for the price":
        return bool(r["question"]) and not r["fixes"] and not any(e["amount"] for e in r["entries"])
    if want.startswith("asks which") if isinstance(want, str) else False:
        return not r["entries"] and (bool(r["question"]) or any(len(f["ids"]) > 1 for f in r["fixes"]))
    if isinstance(want, str):
        return quiet and bool(words(r).strip())
    kind = want[0]
    if kind == "guess":
        return quiet and bool(r["answer"]) and any(says(r, one) for one in want[1].values())
    if kind == "add":
        day, things = f"2026-{want[1]}", want[2]
        return not r["fixes"] and sorted((float(e["amount"] or 0), str(e["date_posted"] or "2026-12-28")[:10]) for e in r["entries"]) == sorted((float(amount), day) for _, amount in things)
    if r["entries"] or len(r["fixes"]) != 1 or r["fixes"][0]["ids"] != [want[1]]:
        return False
    fix = r["fixes"][0]
    if kind == "delete":
        return bool(fix["delete"])
    return not fix["delete"] and all((float(fix["changes"].get(k) or 0) == v) if k == "amount" else fix["changes"].get(k) == v for k, v in want[2].items())


def cases():
    """In the form that evaluation/everything.py uses."""
    found, chain = [], 0
    for group, language, text, want in Q:
        chain += not (group == "follow-up" and text.startswith(("And ", "What about ")))
        found.append(("fair", chain, f"{language}-IN", text, [], "fair", [], want, lambda r, want=want: right(want, r)))
    return found
