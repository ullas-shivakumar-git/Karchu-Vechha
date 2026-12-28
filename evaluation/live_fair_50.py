"""Sends the messages in fair_50.py to the running app. It calls Sarvam: about 3 credits. Run it by hand on 28 December 2026."""
import asyncio
import pathlib

import evaluation.everything as runner
from evaluation.fair_50 import LIST, cases

runner.all_cases, runner.OUT, runner.MOST_CREDITS = cases, pathlib.Path("logs/fair"), 4.5
runner.LISTS["fair"] = LIST

if __name__ == "__main__":
    asyncio.run(runner.ask_app([]))
