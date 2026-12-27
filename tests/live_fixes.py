import asyncio

from app.schemas.entry import SavedSpend
from app.services.fixes import make_steps
from app.services.sarvam_gateway import find_entries, find_fixes

SAVED = [
    SavedSpend(id="a", item="auto", amount=80, date_posted="2026-12-24"),
    SavedSpend(id="b", item="samosa", quantity=2, amount=60, date_posted="2026-12-26"),
    SavedSpend(id="c", item="auto", amount=50, date_posted="2026-12-26"),
]
TESTS = [
    "make the auto 100, and tea 20",
    "delete the samosa and both autos were 90",
    "auto 70 rupees",
]


async def main():
    for text in TESTS:
        found = await find_fixes(text, SAVED)
        entries = (await find_entries(found.new_text)).entries if found.new_text else []
        steps, not_found = make_steps(found.fixes, entries, SAVED, text)

        print("\nSAID:", text)
        print("NEW:", [(entry.item, str(entry.amount)) for entry in entries])
        for step in steps:
            print("STEP:", step)
        print("NOT FOUND:", not_found)


asyncio.run(main())
