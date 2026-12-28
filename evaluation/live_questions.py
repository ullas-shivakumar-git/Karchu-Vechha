"""Ask the questions through the running app. It calls Sarvam. python -m evaluation.live_questions build|hidden|fresh [chain numbers]"""
import asyncio, json, pathlib, re, sys, time
import httpx
from evaluation.questions import BUILD, FRESH, HIDDEN, SPENDS

HERE = pathlib.Path(__file__).parent
CARDS = HERE / "cards.json"
which = sys.argv[1]
only = [int(n) for n in sys.argv[2:]]

def missing(wanted, r):
    seen = (r.get("answer") or r.get("question") or "") + " " + " ".join(f"{b['label']} {b['text']}" for c in r.get("charts") or [] for b in c["bars"])
    return [w for w in wanted if not any(re.search(rf"(?<![\d.\w]){re.escape(one)}(?![\d\w]|\.\d)", seen, re.I) for one in w.split("|"))]

async def chain(steps, gate):
    turns, out, spends = [], [], SPENDS
    async with gate, httpx.AsyncClient(timeout=170) as h:
        for text, wanted, *new in steps:
            spends = spends + (new[0] if new else [])
            t = time.time()
            r = (await h.post("http://127.0.0.1:8000/listen", data={"text": text, "language": "en-IN", "spends": json.dumps(spends), "chat": json.dumps([y for z in turns[-3:] for y in z]),
                 "cards": CARDS.read_text(encoding="utf-8")})).json()
            gone = missing(wanted, r)
            w = r.get("work") or {}
            out.append((not gone, f"{'ok  ' if not gone else 'FAIL'} {time.time()-t:4.1f}s {text}\n      {r.get('answer')} | ASK {r.get('question')} | {r.get('error') or r.get('detail') or ''}"
                        + (f" | screen {[(c['title'], len(c['bars'])) for c in r['charts']]}" if r.get("charts") else "") + (f"\n      missing {gone[:8]}" if gone else "")
                        + f"\n      plan {json.dumps((w.get('plan') or {}).get('plan') or w.get('rule'), ensure_ascii=False)[:450]}"))
            print(out[-1][1], flush=True)
            kind = "asked" if r.get("question") else "question"
            say = f"You asked: {r['question']}" if r.get("question") else f"You answered: {r.get('answer')}"[:500]
            turns.append([{"text": f"The person said: {text}", "kind": kind}, {"text": say, "kind": kind, "work": None if r.get("question") else r.get("work")}])
    return out

async def main():
    chains = {"build": BUILD, "hidden": HIDDEN, "fresh": FRESH}[which]
    chains = [c for i, c in enumerate(chains, 1) if not only or i in only]
    gate = asyncio.Semaphore(4)
    done = [one for some in await asyncio.gather(*[chain(c, gate) for c in chains]) for one in some]
    print(f"\n{which}: {sum(ok for ok, _ in done)} of {len(done)} right, {round(time.time()-start)} s")

start = time.time()
began = time.strftime("%Y-%m-%d %H:%M:%S")
asyncio.run(main())
rs = [json.loads(l) for l in open("logs/requests/all.jsonl", encoding="utf8")]
print("cost", round(sum(r["rupees"] for r in rs if r["time"] >= began), 2), "calls", sum(r["model"] + r["prism"] for r in rs if r["time"] >= began))
