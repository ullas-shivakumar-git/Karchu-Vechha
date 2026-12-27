"""Everything the person says comes to the chat. The chat can read the data. Only if Prism gives access, the update flow makes cards."""
import asyncio
import json
from datetime import datetime

from fastapi import HTTPException
from pydantic import ValidationError

from app.harness.access import NO_ACCESS, AskToUpdate, give_access
from app.harness.ask import NotAQuestion, Understand, answer_question, form_tool, rules
from app.harness.data_tools import about_list
from app.harness.judge import CALLS_FOOD_BAD, GIVES_ADVICE, calendar, fill_in, nothing
from app.harness.loop import numbers_in
from app.harness.update import update_list
from app.prompts import fixed_sentence
from app.schemas.entry import ChatLine, SavedSpend
from app.services.sarvam_gateway import INDIA_TIME, ask_prism, chat

MOST_STEPS = 4
MOST_QUESTIONS = 3  # how many times in a row the app may ask the person something
STATES_DATA = "Does answer state something about what the person bought or spent, such as an amount, a day or an item?"


def waiting_for(recent: list[ChatLine]) -> list[str]:
    """What the person said before, if the app asked something back and this message can be the reply."""
    said = []
    for line in reversed(recent):
        if line.text.startswith("The person said: "):
            if line.kind != "asked":
                break
            said.insert(0, line.text.removeprefix("The person said: "))
    return said


async def problem_with(answer: str, known: set[float]) -> str | None:
    """An answer without looking anything up is fine for a greeting, but not for facts about their spends."""
    if not answer:
        return "Write an answer, or call a function."
    _, problem = fill_in(answer, [], known)
    if not problem:
        chances = await ask_prism({"answer": answer}, {"data": STATES_DATA, "advice": GIVES_ADVICE, "bad": CALLS_FOOD_BAD})
        if max(chances.values()) < 0.5:
            return None
    return "You did not look that up. If they want to know something about their spends, call Understand. If not, answer without facts about their spends or their health."


async def run_agent(text: str, saved: list[SavedSpend], recent: list[ChatLine], language: str = "") -> dict:
    """Gives back cards to confirm, an answer, charts, or a question to the person."""
    now = datetime.now(INDIA_TIME)
    today = f"{now:%A, %Y-%m-%d}. {calendar(now.date())}"
    number_of = {spend.id: number for number, spend in enumerate(saved, start=1)}
    before = [line.text + (f" (number {number_of[line.id]})" if line.id in number_of else "") for line in recent]
    earlier = waiting_for(recent)
    may_ask = len(earlier) < MOST_QUESTIONS
    said = f"The person said: {text}"
    if earlier:
        said = f"The person now says: {text}\nBefore that they said: {' / '.join(earlier)}\nand you asked them something, as you see above. Only if this is a reply to that, finish what they wanted then. If it is not, forget that and go on with what they say now."
    all_said = ". ".join([*earlier, text])
    known = numbers_in(all_said) | numbers_in(today)
    history = [line.text for line in recent]

    async def answer(question: str, thought: Understand | None = None) -> dict:
        return await answer_question(question, thought, saved, history, today, language, known, may_ask, is_reply=bool(earlier), first_try=thought is not None and not sent_back)

    messages = [
        {"role": "system", "content": rules(today, language)},
        {"role": "user", "content": "\n".join([about_list(saved), "Chat history:", *([f"- {line}" for line in before] or ["- nothing"]), "", said])},
    ]
    may_update, sent_back = True, False
    for _ in range(MOST_STEPS):
        message, _ = await chat(messages, [form_tool(Understand), *([form_tool(AskToUpdate)] if may_update else [])])
        calls = [call["function"] for call in message.get("tool_calls") or []]
        reply = (message.get("content") or "").strip()
        call = next((one for one in calls if one["name"] == "AskToUpdate"), calls[0] if calls else None)
        if not call:
            problem = await problem_with(reply, known)
            if not problem:
                return {**nothing(), "answer": reply}
        elif call["name"] == "AskToUpdate" and not may_update:
            problem = NO_ACCESS
        else:
            try:
                if call["name"] != "AskToUpdate":
                    return await answer(text, Understand.model_validate_json(call["arguments"]))
                asks = AskToUpdate.model_validate_json(call["arguments"])
                access = await give_access(all_said, history[-4:] or ["nothing"], asks)
                if access:
                    update = update_list(all_said, f"{text} {asks.what}", said, asks.what, access, saved, recent, before, today, language, known, bool(earlier), may_ask)
                    return await both(update, answer(asks.question)) if asks.question.strip() else await update
                problem, may_update = NO_ACCESS, False
            except NotAQuestion as error:
                problem, sent_back = str(error), True
            except ValidationError as error:
                problem = f"That did not work: {str(error)[:400]}"
        messages += [{"role": "assistant", "content": reply or json.dumps(calls, ensure_ascii=False)}, {"role": "user", "content": problem}]
    return {**nothing(), "question": fixed_sentence("not_sure", language)}


async def both(update, answer) -> dict:
    """Cards and an answer, for a message with an order and a question in it."""
    updated, answered = await asyncio.gather(update, answer, return_exceptions=True)
    if isinstance(updated, BaseException):
        raise updated
    if isinstance(answered, HTTPException):
        return updated  # the cards are ready, so keep them
    if isinstance(answered, BaseException):
        raise answered
    texts = [one["answer"] for one in (answered, updated) if one["answer"]]
    return {**updated, "answer": " ".join(texts) or None, "charts": answered["charts"], "facts": updated["facts"] + answered["facts"], "question": updated["question"] or answered["question"]}
