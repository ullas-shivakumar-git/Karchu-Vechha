"""Measure how well Prism picks things for a wish. It calls Sarvam. Run from the project: python -m evaluation.live_pick"""
import asyncio, json, pathlib, time
from pydantic import TypeAdapter
from app.schemas.entry import SavedSpend
from app.planner.cards import make_cards, things_in
from app.planner.pick import pick

HERE = pathlib.Path(__file__).parent
SAVED = TypeAdapter(list[SavedSpend]).validate_json((HERE / "spends.json").read_text(encoding="utf-8"))
WORDINGS = {"A": "Does wanted include {name}? Think of what {name} really is.", "B": "Is {name} one of the things that wanted describes?", "C": "Should {name} be counted if a person asks what they spent on wanted?"}
WISHES = ["food and drinks", "travel", "gifts", "milk", "health and medicine", "things for Deepavali", "snacks", "clothes and shoes"]

async def main():
    kept = HERE / "cards.json"
    old = json.loads(kept.read_text(encoding="utf-8")) if kept.exists() else {}
    cards = await make_cards(SAVED, old)
    kept.write_text(json.dumps(cards, ensure_ascii=False, indent=1), encoding="utf-8")
    things = things_in(SAVED)
    if not old:
        for key in things: print(key, "->", cards.get(key))
    jobs = [(w, l) for w in WISHES for l in WORDINGS]
    for (w, l), got in zip(jobs, await asyncio.gather(*[pick(w, things, cards, WORDINGS[l]) for w, l in jobs])):
        order = sorted(got.items(), key=lambda x: -x[1])
        print(f"\n{w} [{l}] YES", [f"{k.split(' |')[0]} {v:.2f}" for k, v in order if v >= .5], "\n   NEXT", [f"{k.split(' |')[0]} {v:.2f}" for k, v in order if v < .5][:7])
if __name__ == "__main__":
    t = time.time(); asyncio.run(main()); print(round(time.time() - t), "s")
