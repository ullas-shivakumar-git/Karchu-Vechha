"""Translate our fixed sentences once with Sarvam 105B, and save them. python -m evaluation.live_translate"""
import asyncio, json, pathlib, re
import app.main
from app.harness.judge import LANGUAGES
from app.services.sarvam_gateway import chat

FILE = pathlib.Path("app/prompts/sentences.json")
NEW = {
    "protein_total": "Your money bought about {protein} of protein and {energy} of energy in these foods.",
    "protein_cost": "{money} for every 10 g of protein",
    "left_out": "Not counted, because the weight or the food is not known: {foods}",
    "no_weights": "I do not know the weight of any of these foods, so I cannot say what is in them.",
}

KEEP = "Keep every {word} in curly brackets exactly as it is. "

async def one(code, name, text):
    if code == "en-IN": return code, name, text
    for attempt in range(3):
        said, _ = await chat([{"role": "user", "content": f"Translate this app sentence to simple spoken {LANGUAGES[code]}, in its own script. Say \"you\" politely. {KEEP if "{" in text else ""}Give only the translation.\n\n{text}"}], [], 0.4 * attempt)
        got = (said.get("content") or "").strip().split("\n")[0].strip(' "')
        if sorted(re.findall(r"\{\w+\}", got)) == sorted(re.findall(r"\{\w+\}", text)) and got: return code, name, got
    raise SystemExit(f"no good translation for {code} {name}")

async def main():
    raw = FILE.read_text(encoding="utf-8"); saved = json.loads(raw)
    for code, name, got in await asyncio.gather(*[one(c, n, t) for c in saved for n, t in NEW.items() if n not in saved[c]]):
        saved[code][name] = got; print(code, got)
    FILE.write_text(json.dumps(saved, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
asyncio.run(main())
