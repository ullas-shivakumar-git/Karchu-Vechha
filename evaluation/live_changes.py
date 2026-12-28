"""Messages that change the list, that ask, or both, through the running app. It calls Sarvam. python -m evaluation.live_changes [numbers]"""
import asyncio, json, sys, time
import httpx
from evaluation.live_changes_cases import CARDS, CASES, LIST

async def one(gate, number, language, chat, text, right):
    async with gate, httpx.AsyncClient(timeout=170) as h:
        start = time.time()
        r = (await h.post("http://127.0.0.1:8000/listen", data={"text": text, "language": language, "spends": json.dumps(LIST), "chat": json.dumps(chat), "cards": CARDS})).json()
        ok = "entries" in r and not r["error"] and bool(right(r))
    e = [(x["item"], x["amount"], x["category"], x["date_posted"], x["description"]) for x in r.get("entries") or []]
    f = [(x["ids"] if len(x["ids"]) < 4 else len(x["ids"]), "DELETE" if x["delete"] else x["changes"]) for x in r.get("fixes") or []]
    bars = [f"{c['title']} {len(c['bars'])}: " + ", ".join(f"{b['label']} {b['text']}" for b in c["bars"][:4]) for c in r.get("charts") or []]
    print(f"{'ok  ' if ok else 'FAIL'} {number} {time.time()-start:4.1f}s {text}\n      new {e} fix {f}\n      A {r.get('answer')} | ASK {r.get('question')} | {r.get('error') or r.get('detail') or ''} {bars}", flush=True)
    return ok

async def main():
    chosen = [int(n) for n in sys.argv[1:]]
    gate = asyncio.Semaphore(4)
    done = await asyncio.gather(*[one(gate, i, *case) for i, case in enumerate(CASES, 1) if not chosen or i in chosen])
    print(f"\n{sum(done)} of {len(done)} right")

began = time.strftime("%Y-%m-%d %H:%M:%S")
asyncio.run(main())
rs = [json.loads(l) for l in open("logs/requests/all.jsonl", encoding="utf8")]
print("cost", round(sum(r["rupees"] for r in rs if r["time"] >= began), 2), "calls", sum(r["model"] + r["prism"] for r in rs if r["time"] >= began))
