"""Does Prism see when a message leaves out what to count? Costs about 0.02 credits. python -m evaluation.live_follow_up"""
import asyncio

import app.main  # noqa: F401
from app.planner.flow import NAMES_A_THING
from app.services.sarvam_gateway import ask_prism

CHAT = ["The person said: I bought guitar for 3000 today.", "Saved guitar ₹3,000", "The person said: How much did I spend on cigarettes last week?", "You answered: You spent ₹0 on cigarettes from 21 Dec 2026 to 27 Dec 2026."]
LEAVES_OUT = ["ಇವತ್ತಿಂದ 1 week ಹಿಂದೆ ತನಕ count ಮಾಡು.", "Count from today back one week.", "And in October?", "How much is it now?", "Show it for each month.", "और पिछले महीने?", "I think you missed some. Can you recheck?"]
NAMES_IT = ["And milk?", "How much did I spend on guitar?", "On which day of the week do I spend the most?", "Which category did I spend the most on?", "Draw my daily spending for the past week.", "What was my biggest purchase in the last week?",
            "How many purchases above 1000 rupees did I make?", "How much did I spend on Swiggy?", "ಆಹಾರಕ್ಕೆ ಎಷ್ಟು ಖರ್ಚು ಮಾಡಿದ್ದೀನಿ?"]


async def main():
    messages = LEAVES_OUT + NAMES_IT
    scores = await asyncio.gather(*[ask_prism({"chat_history": CHAT, "message": one}, {"same": NAMES_A_THING}) for one in messages])
    for one, score in zip(messages, scores):
        right = (score["same"] < 0.15) == (one in LEAVES_OUT)
        print("ok  " if right else "FAIL", f"{score['same']:.2f}", one)


asyncio.run(main())
