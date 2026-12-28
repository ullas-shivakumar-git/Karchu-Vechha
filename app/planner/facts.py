"""General facts, from the pages of WHO or from the web. The model writes what to search for, and Prism checks that the answer is in the pages."""
from typing import Literal

from fastapi import HTTPException
from pydantic import BaseModel, Field

from app.harness.judge import GIVES_ADVICE, fill_in, nothing
from app.prompts import fixed_sentence, load_prompt
from app.schemas.entry import Work
from app.services.sarvam_gateway import ask_prism, chat
from app.services.web_search import search
from app.services.who import search_who

HELPS = 0.4  # a page with less than this is about something else
IN_PAGES = 0.5
MOST_DRAFTS = 2
IS_HEALTH = "Is question about health, the body, a disease, nutrition, or how much of something is safe?"


class LookUp(BaseModel):
    """They ask for a general fact that is not in their list, about health, nutrition or what something is."""
    source: Literal["who", "web"] = Field(description="who for health, nutrition and safe limits: only pages of the World Health Organization. web for all else.")
    search: str = Field(min_length=2, max_length=150, description='Search words in English, like "daily sugar intake limit adults". Nothing about this person.')


async def find_pages(source: str, words: str, question: str) -> tuple[list[dict], str]:
    """The pages that really help. Facts about health come only from WHO, whatever the model chose."""
    if source == "web" and (await ask_prism({"question": f"{question} ({words})"}, {"health": IS_HEALTH}))["health"] >= 0.5:
        source = "who"
    if source == "who" and (pages := await search_who(question)):
        return pages, source  # Prism already picked the paragraphs
    pages = await search(words, only_who=source == "who")
    if not pages:
        return [], source
    names = {f"page_{i}": page for i, page in enumerate(pages, start=1)}
    chances = await ask_prism({"question": question, **{name: f"{page['title']}: {page['text']}" for name, page in names.items()}},
                              {name: f"Does {name} have facts that help to answer question?" for name in names})
    return [page for name, page in names.items() if chances[name] >= HELPS], source


def sources_of(pages: list[dict]) -> list[dict]:
    """Each page once, for the links on the screen."""
    return [{"title": title, "url": url} for url, title in {page["url"]: page["title"][:120] for page in pages}.items()]


async def answer_fact(text: str, asks: LookUp, history: list[str], speaks: str, language: str, known: set[float]) -> dict:
    pages, _ = await find_pages(asks.source, asks.search, text)
    if not pages:
        return {**nothing(), "answer": fixed_sentence("not_found", language)}
    result = {"searched_for": asks.search, "pages": pages}
    shown = "\n".join(f"- {page['title']} ({page['url']}): {page['text']}" for page in pages)
    messages = [
        {"role": "system", "content": load_prompt("plan_fact", language=speaks)},
        {"role": "user", "content": "Chat history:\n" + "\n".join(f"- {line}" for line in history or ["nothing"]) + f"\n\nPages:\n{shown}\n\nNow they say: {text}\nWrite the answer."},
    ]
    for number in range(MOST_DRAFTS):
        message, _ = await chat(messages, [], 0.5 if number else 0)
        draft = (message.get("content") or "").strip()
        filled, wrong = fill_in(draft, [result], known) if draft else ("", "Write the answer.")
        if not wrong:
            try:
                chances = await ask_prism({"question": text, "pages": shown, "answer": filled}, {"in_pages": "Is everything that answer says also said in pages?", "advice": GIVES_ADVICE})
            except HTTPException as error:
                if error.status_code == 402:
                    raise
                break  # a fact about health that nobody checked is not shown
            if chances["advice"] >= 0.5:
                return {**nothing(), "answer": fixed_sentence("no_advice", language)}
            if chances["in_pages"] >= IN_PAGES:
                return {**nothing(), "answer": filled, "work": Work(meaning=text[:1000], result={**result, "sources": sources_of(pages)})}
            wrong = "Not everything in that is in the pages. Say only what they say."
        messages += [{"role": "assistant", "content": draft}, {"role": "user", "content": f"{wrong}\nWrite the answer again."}]
    return {**nothing(), "question": fixed_sentence("not_sure", language)}
