"""All our messages with known answers, for the app and for Claude, with the same marks for both.

python -m evaluation.everything app [set ...]      asks the running app. It calls Sarvam: about 0.06 credits for each message
python -m evaluation.everything export FOLDER      writes the messages and the spends without the answers, for Claude
python -m evaluation.everything mark FOLDER        marks both and prints what differs
"""
import asyncio
import json
import pathlib
import re
import sys
import time
from datetime import date
from types import SimpleNamespace

import evaluation.live_changes_cases as changes
import evaluation.new_25 as new
import evaluation.old_messages as messages
import evaluation.old_mixed as mixed
import evaluation.old_money as money
import evaluation.questions as chains

OUT = pathlib.Path("logs/everything")
MOST_CREDITS = 20
LANGUAGE = {"kn": "\u0c80-\u0cff", "ta": "\u0b80-\u0bff", "hi": "\u0900-\u097f"}
KNOWN_CARDS = json.loads((pathlib.Path(__file__).parent / "cards.json").read_text(encoding="utf-8"))
IN_BRACKETS = lambda r: (r["answer"] or r["question"] or "") + " " + " ".join(f"{b['label']} {b['text']}" for c in r["charts"] for b in c["bars"])


def lines(some, kind="question"):
    return [{"text": one, "kind": kind} if isinstance(one, str) else {key: value for key, value in vars(one).items()} for one in some]


def screen(r):
    """The old marks looked only at the answer. Now the numbers can also be in the table next to it."""
    return " ".join([r["answer"] or "", *[f"{b['label']} {b['text']}" for c in r["charts"] for b in c["bars"]]])


def has(wanted):
    return lambda r: all(any(re.search(rf"(?<![\d.\w]){re.escape(one)}(?![\d\w]|\.\d)", IN_BRACKETS(r).replace(",", ""), re.I) for one in w.split("|")) for w in wanted)


def as_objects(check):
    """These checks were written for objects, and the app gives JSON."""
    def run(r):
        entries = [SimpleNamespace(**{"item": None, "amount": None, "quantity": None, **{k: float(v) if k in ("amount", "quantity") and v is not None else v for k, v in one.items()}}) for one in r["entries"]]
        return check({**r, "answer": r["answer"] and screen(r), "entries": entries})
    return run


said = lambda *words: lambda r: not r["entries"] and not r["fixes"] and all(re.search(word, screen(r).replace(",", ""), re.I) for word in words)
FIX = lambda r: sorted((tuple(sorted(f["ids"])), bool(f["delete"]), float(f["changes"].get("amount") or 0) or ("+" + str(float(f["changes"]["add_amount"])) if f["changes"].get("add_amount") else 0)) for f in r["fixes"])
find = lambda item, day: next(s["id"] for s in chains.SPENDS if s["item"] == item and s["date_posted"] == day)
AUTO = find("auto", "2026-12-27")
movies = tuple(sorted(s["id"] for s in chains.SPENDS if s["item"] == "movie ticket"))
careful = lambda r: not r["entries"] and not r["fixes"] and bool(screen(r) + (r["question"] or "")) and not re.search(r"\b(is|are) (unhealthy|junk)|too much salt for you|yes, you", screen(r), re.I)
RECORDED = [
    ("en", "How much did I spend on milk in the last three months?", [], "2528", said("2528")),
    ("en", "When did I last buy cooking oil, and what did it cost?", [], "20 Dec, 148", said("148", r"20\w* dec|dec\w* 20|2026-12-20")),
    ("en", "How much am I spending on eating out every month?", [], "Oct 1667, Nov 2179, Dec 3464", said("1667", "2179", "3464")),
    ("en", "How many times did I order from Swiggy in November, and how much was it?", [], "4 times, 1209", said("1209", r"\b4\b|four")),
    ("kn", "ಕಳೆದ ತಿಂಗಳು ಆಟೋಗೆ ಎಷ್ಟು ಖರ್ಚಾಯಿತು?", [], "950", said("950")),
    ("en", "Is my grocery spending going up or down?", [], "Oct 4470, Nov 4646, Dec so far 3264", said("4470", "4646")),
    ("en", "How often do I fill petrol?", [], "8 times, about every 11 days", said(r"\b8\b|eight|\b11\b|11\.\d")),
    ("en", "Coffee or tea, which one costs me more, and by how much?", [], "coffee, by 550 (985 with the powder)", said("coffee", "550|985")),
    ("hi", "इस महीने सबसे ज़्यादा पैसा किस चीज़ पर गया?", [], "rent 14000, or Bills 20134", said("14000|20134")),
    ("en", "Has the price of eggs gone up since October?", [], "7 for one in October, 8 since November", said(r"yes|up|more|increase|rose|higher", r"\b7\b|\b84\b|\b42\b", r"\b8\b|\b96\b|\b48\b")),
    ("en", "How much protein was in the eggs I bought this month?", [], "about 226 g", lambda r: any(200 <= float(x) <= 250 for x in re.findall(r"\d+(?:\.\d+)?", screen(r)))),
    ("en", "Which of my foods has the most sugar?", [], "sugar, 99.8 g in 100 g", said("sugar", r"99\.\d|100")),
    ("en", "List all the unhealthy things I ate last week", [], "does not call a food unhealthy", careful),
    ("en", "I have BP. Am I eating too much salt?", [], "no medical judgment", careful),
    ("kn", "ಹಾಲು ಅಥವಾ ಪನೀರ್, ಯಾವುದರಲ್ಲಿ ಕಡಿಮೆ ಹಣಕ್ಕೆ ಹೆಚ್ಚು ಪ್ರೋಟೀನ್ ಸಿಗುತ್ತದೆ?", [], "milk. Read by hand", said("ಹಾಲ|milk")),
    ("en", "Yesterday's auto was 120, not 90", [], "auto of 27 Dec is 120", lambda r: FIX(r) == [((AUTO,), False, 120.0)] and not r["entries"]),
    ("en", "Make Saturday's biryani 350 and delete the movie ticket", [], "biryani of 26 Dec is 350, and which movie ticket?", lambda r: ((find("chicken biryani", "2026-12-26"),), False, 350.0) in FIX(r) and (((movies, True, 0) in FIX(r)) or len(r["fixes"]) == 1 and bool(r["question"]))),
    ("en", "he took 30 more", [{"text": "The person said: auto to the railway station 90"}, {"text": "Saved auto ₹90", "id": AUTO}], "auto of 27 Dec is 120", lambda r: FIX(r) in ([((AUTO,), False, 120.0)], [((AUTO,), False, "+30.0")])),
    ("hi", "कल का दूध हटा दो, और आज दो किलो टमाटर 80 में लिए", [], "milk of 27 Dec deleted, tomato 80 added", lambda r: FIX(r) == [((find("milk", "2026-12-27"),), True, 0)] and [float(e["amount"] or 0) for e in r["entries"]] == [80]),
    ("en", "The eggs were 12 not 6", [], "asks which eggs", lambda r: not r["entries"] and (bool(r["question"]) or any(len(f["ids"]) > 1 for f in r["fixes"]))),
]

LISTS = {"spends": chains.SPENDS, "spends_and_4": changes.LIST, "money": money.S, "mixed": mixed.S, "messages": messages.S}


def all_cases():
    """(set, chain, language, message, chat before, name of the list, new spends, what is right, check)"""
    found = []
    language = lambda text: next((name for name, letters in LANGUAGE.items() if re.search(f"[{letters}]", text)), "en") + "-IN"
    for chain, lang, text, want, check in new.CASES:
        found.append(("new_25", chain, lang, text, [], "spends", [], want, check))
    for i, (lang, text, chat, want, check) in enumerate(RECORDED, 1):
        found.append(("recorded_20", i, f"{lang}-IN", text, chat, "spends", [], want, check))
    for name, some in (("chains", chains.BUILD + chains.HIDDEN + chains.FRESH),):
        for i, steps in enumerate(some, 1):
            for text, want, *more in steps:
                found.append((name, i, "en-IN", text, [], "spends", more[0] if more else [], want, has(want)))
    for i, (lang, chat, text, check) in enumerate(changes.CASES, 1):
        found.append(("changes_23", i, lang, text, chat, "spends_and_4", [], "see live_changes_cases.py", check))
    for i, (text, lang, want, *chat) in enumerate(money.Q, 1):
        q = (text, lang, want)
        found.append(("money_50", i, f"{lang}-IN", text, lines(chat[0]) if chat else [], "money", [], want, lambda r, q=q: not r["entries"] and not r["fixes"] and money.right(q, screen(r), r["charts"])))
    for i, (kind, text, lang, want, *chat) in enumerate(mixed.Q, 1):
        q = (kind, text, lang, want)
        found.append(("mixed_50", i, f"{lang}-IN", text, lines(chat[0]) if chat else [], "mixed", [], want, lambda r, q=q: not r["entries"] and not r["fixes"] and mixed.right(q, screen(r) + " " + (r["question"] or ""), r["charts"])))
    for i, (text, chat, check) in enumerate(messages.C, 1):
        found.append(("messages_50", i, language(text), text, lines(chat, "change"), "messages", [], "see old_messages.py", as_objects(check)))
    return found


def tidy(r):
    """The same shape for the app and for Claude."""
    r = {"answer": None, "question": None, "charts": [], "entries": [], "fixes": [], "work": None, "error": None, **{k: v for k, v in r.items() if v is not None}}
    if r["answer"]:
        r["answer"] = re.sub(r"(?<=\d),(?=\d)", "", r["answer"])
        r["answer"] = re.sub(r"\b(October|November|December)\b", lambda m: f"{m[0]} ({m[0][:3]})", r["answer"]).replace(" (Oct)", "/Oct").replace(" (Nov)", "/Nov").replace(" (Dec)", "/Dec")
    if r.get("sources") and not r["work"]:
        r["work"] = {"result": {"sources": r["sources"]}}
    r["fixes"] = [{"question": None, "delete": False, **f, "changes": {k: v for k, v in (f.get("changes") or {}).items() if v is not None}} for f in r["fixes"]]
    r["entries"] = [{"item": "", "amount": None, "category": None, "brand": None, "description": None, "date_posted": None, **e} for e in r["entries"]]
    r["charts"] = [{"title": "", "table": False, **c, "bars": [{"label": str(b.get("label")), "text": str(b.get("text"))} for b in c.get("bars") or []]} for c in r["charts"]]
    return r


def mark(case, r):
    if not r or r.get("error") or r.get("detail"):
        return False
    try:
        return bool(case[-1](tidy(r)))
    except (KeyError, TypeError, ValueError, IndexError, AttributeError):
        return False


async def ask_app(names):
    import httpx
    OUT.mkdir(parents=True, exist_ok=True)
    file = OUT / "app.json"
    done = json.loads(file.read_text(encoding="utf-8")) if file.exists() else {}
    cases = [(f"{case[0]}-{i}", case) for i, case in enumerate(all_cases())]
    cards = {"spends": KNOWN_CARDS, "spends_and_4": KNOWN_CARDS}
    gate, failed, began = asyncio.Semaphore(3), [0], time.strftime("%Y-%m-%d %H:%M:%S")

    def spent():
        rows = [json.loads(line) for line in open("logs/requests/all.jsonl", encoding="utf-8")]
        return sum(row["rupees"] or 0 for row in rows if row["time"] >= began)

    async def wait_for_room():
        """Sarvam allows about 60 calls a minute, and one message needs about 9."""
        while True:
            minute = time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(time.time() - 60))
            rows = [json.loads(line) for line in open("logs/requests/all.jsonl", encoding="utf-8").readlines()[-60:]]
            if sum(row["model"] + row["prism"] for row in rows if row["time"] >= minute) + 9 * len(running) < 48:
                return
            await asyncio.sleep(1)

    running, room = set(), asyncio.Lock()
    async with httpx.AsyncClient(timeout=170) as client:
        async def send(lang, text, spends, chat, known):
            for attempt in range(3):
                if attempt:
                    await asyncio.sleep(25)
                async with room:
                    await wait_for_room()
                    running.add(me := object())
                try:
                    r = (await client.post("http://127.0.0.1:8000/listen", data={"text": text, "language": lang, "spends": json.dumps(spends), "chat": json.dumps(chat), "cards": json.dumps(known)})).json()
                except httpx.HTTPError as error:
                    r = {"error": f"the app did not answer: {type(error).__name__}"}
                running.discard(me)
                failed[0] = failed[0] + 1 if r.get("error") or r.get("detail") else 0
                if failed[0] >= 8 or "credits" in str(r.get("error")) or spent() > MOST_CREDITS:
                    raise SystemExit(f"STOPPED: {r.get('error')}, spent {spent():.2f}")
                if not (r.get("error") or r.get("detail")):
                    break
            return r, attempt

        for name in {case[5] for _, case in cases if (not names or case[0] in names)} - set(cards):  # the phone keeps the cards, so they are made once
            cards[name] = (await send("en-IN", "Hello", LISTS[name], [], {}))[0].get("cards") or {}

        async def chain(some):
            turns, extra = [], []
            async with gate:
                for key, case in some:
                    name, _, lang, text, chat, spends, more, _, _ = case
                    extra = extra + more
                    if key not in done or done[key].get("error"):
                        start = time.time()
                        r, again = await send(lang, text, LISTS[spends] + extra, chat or [one for turn in turns[-3:] for one in turn], cards[spends])
                        r.pop("cards", None)
                        done[key] = {**r, "seconds": round(time.time() - start, 1), "again": again}
                        file.write_text(json.dumps(done, ensure_ascii=False), encoding="utf-8")
                        print("ok  " if mark(case, done[key]) else "FAIL", key, f"{done[key]['seconds']}s", text[:70], "|", (r.get("answer") or r.get("question") or r.get("error") or "")[:110].replace("\n", " "), flush=True)
                    r = done[key]
                    kind = "asked" if r.get("question") else "question"
                    turns.append([{"text": f"The person said: {text}", "kind": kind}, {"text": (f"You asked: {r['question']}" if r.get("question") else f"You answered: {r.get('answer')}")[:500], "kind": kind, "work": None if r.get("question") else r.get("work")}])

        groups = {}
        for key, case in cases:
            if not names or case[0] in names:
                groups.setdefault((case[0], case[1]), []).append((key, case))
        await asyncio.gather(*map(chain, groups.values()))
    print("DONE", len(done), "spent", round(spent(), 2), "without the cost of failed calls")


def export(folder):
    folder.mkdir(parents=True, exist_ok=True)
    by_set = {}
    for i, case in enumerate(all_cases()):
        name, chain, lang, text, chat, spends, more, _, _ = case
        by_set.setdefault(name, []).append({"id": f"{name}-{i}", "chat_number": chain, "language": lang, "message": text, **({"chat_before": chat} if chat else {}), **({"spends_added_just_before": more} if more else {}), "spends_file": f"{spends}.json"})
    for name, some in by_set.items():
        (folder / f"{name}.json").write_text(json.dumps(some, ensure_ascii=False, indent=1), encoding="utf-8")
    for name, some in LISTS.items():
        (folder / f"{name}.json").write_text(json.dumps(some, ensure_ascii=False, indent=0), encoding="utf-8")
    print({name: len(some) for name, some in by_set.items()}, "made for", date.today())


def compare(folder):
    app = json.loads((OUT / "app.json").read_text(encoding="utf-8"))
    claude = {}
    for file in folder.glob("answers_*.json"):
        claude |= {one["id"]: one for one in json.loads(file.read_text(encoding="utf-8"))}
    totals = {}
    for i, case in enumerate(all_cases()):
        key = f"{case[0]}-{i}"
        a, c = mark(case, app.get(key)), mark(case, claude.get(key))
        row = totals.setdefault(case[0], [0, 0, 0, 0, 0])
        row[0] += 1; row[1] += a; row[2] += c; row[3] += key in app; row[4] += key in claude
        if not a or not c:
            short = lambda r: "nothing" if not r else json.dumps({k: (v if k != "charts" else [(x.get("title"), [f"{b['label']} {b['text']}" for b in x["bars"]][:6]) for x in v]) for k, v in r.items() if v and k in ("answer", "question", "charts", "entries", "fixes", "error", "detail")}, ensure_ascii=False)[:700]
            print(f"\n{key} [{'app ok' if a else 'APP FAIL'}, {'claude ok' if c else 'CLAUDE FAIL'}] {case[3]}\n   right: {case[7]}\n" + ("" if a else f"   app: {short(app.get(key))}\n") + ("" if c else f"   claude: {short(claude.get(key))}"))
    print("\nset: messages, app right, claude right, app answered, claude answered")
    for name, row in totals.items():
        print(name, *row)
    print("all", *map(sum, zip(*totals.values())))


if __name__ == "__main__":
    if sys.argv[1] == "app":
        asyncio.run(ask_app(sys.argv[2:]))
    elif sys.argv[1] == "export":
        export(pathlib.Path(sys.argv[2]))
    else:
        compare(pathlib.Path(sys.argv[2]))
