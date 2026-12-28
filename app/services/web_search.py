"""Search the web with Tavily, also only in the pages of WHO if its fact sheets do not have the answer. Only the search words are sent, and never what the person said or bought for how much.

It works without a key, with a small limit. With TAVILY_API_KEY in .env it is 1,000 free searches a month.
If Tavily does not answer, Wikipedia is the second choice.
"""
import os
import time

import httpx
from dotenv import load_dotenv

from app.services.once import once
from app.services.run_log import note

load_dotenv()

TAVILY_URL = "https://api.tavily.com/search"
WIKIPEDIA_URL = "https://en.wikipedia.org/w/api.php"
WHO_SITE = "who.int"
PAGES = 4
LONGEST = 900  # letters of each page
SHORT = 300  # for a card that says what a thing is


async def ask_tavily(client: httpx.AsyncClient, query: str, only_who: bool) -> list[dict]:
    key = os.getenv("TAVILY_API_KEY")
    response = await client.post(
        TAVILY_URL,
        headers={"Authorization": f"Bearer {key}"} if key else {"X-Tavily-Access-Mode": "keyless"},
        json={"query": query, "max_results": PAGES, "search_depth": "basic", **({"include_domains": [WHO_SITE]} if only_who else {})},
    )
    response.raise_for_status()
    return [{"title": page["title"], "url": page["url"], "text": page["content"][:LONGEST]} for page in response.json()["results"] if page.get("content")]


async def ask_wikipedia(client: httpx.AsyncClient, query: str) -> list[dict]:
    response = await client.get(WIKIPEDIA_URL, params={
        "action": "query", "format": "json", "generator": "search", "gsrsearch": query, "gsrlimit": PAGES,
        "prop": "extracts|info", "inprop": "url", "exintro": 1, "explaintext": 1, "exsentences": 3, "exlimit": PAGES,
    })
    response.raise_for_status()
    found = sorted(response.json().get("query", {}).get("pages", {}).values(), key=lambda page: page.get("index", 9))
    return [{"title": page["title"], "url": page.get("fullurl", ""), "text": page["extract"][:LONGEST]} for page in found if page.get("extract")]


@once
async def search(query: str, only_who: bool = False) -> list[dict]:
    """The best pages, each with title, url and text. An empty list if nothing was found."""
    start, query, pages = time.perf_counter(), query[:200], []
    async with httpx.AsyncClient(timeout=10.0, headers={"User-Agent": "item-lookup/1.0"}) as client:
        for ask in [lambda: ask_tavily(client, query, only_who), *([] if only_who else [lambda: ask_wikipedia(client, query)])]:
            try:
                pages = await ask()
            except (httpx.HTTPError, ValueError, KeyError) as error:
                note("search problem", query, str(error)[:200], time.perf_counter() - start)
            if pages:
                break
    note("who search" if only_who else "web search", query, pages, time.perf_counter() - start)
    return pages


async def search_web(name: str) -> list[str]:
    """What the pages say about a thing that the model does not know."""
    return [f"{page['title']}: {page['text'][:SHORT]}" for page in await search(f"{name[:80]} India what is it")]
