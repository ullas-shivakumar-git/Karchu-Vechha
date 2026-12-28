"""The fact sheets of the World Health Organization, read from who.int. There are more than 200, about all of health. No key and no limit.

Prism picks the sheets by their name, and then the paragraphs that help with the question. Only names of sheets are asked from WHO.
"""
import asyncio
import html
import re
import time

import httpx

from app.services.run_log import note
from app.services.sarvam_gateway import ask_prism

LIST_URL = "https://www.who.int/news-room/fact-sheets"
SHEET_URL = LIST_URL + "/detail/"
KEEP = 24 * 3600  # seconds that we keep a page
IN_ONE_CALL = 70
FITS = 0.5  # a sheet
HELPS = 0.5  # a paragraph
MOST_SHEETS = 3
MOST_PARTS = 6
LONGEST = 900

saved: dict[str, tuple[float, str]] = {}


async def read(url: str) -> str:
    """One page. Everybody gets the same page, so we keep it for a day and do not ask WHO again."""
    if url in saved and time.time() - saved[url][0] < KEEP:
        return saved[url][1]
    start, text = time.perf_counter(), ""
    try:
        async with httpx.AsyncClient(timeout=12.0, follow_redirects=True, headers={"User-Agent": "item-lookup/1.0"}) as client:
            response = await client.get(url)
            response.raise_for_status()
            text = response.text
            saved[url] = (time.time(), text)
    except httpx.HTTPError as error:
        note("who problem", url, str(error)[:200], time.perf_counter() - start)
    return text


def paragraphs(page: str) -> list[str]:
    """The text of a sheet, in parts. The heading stays with the text below it."""
    page = re.sub(r"<(script|style|nav|header|footer)\b.*?</\1>", " ", page, flags=re.S | re.I)
    parts, heading = [], ""
    for tag, inside in re.findall(r"<(h[1-4]|p|ul|ol)\b[^>]*>(.*?)</\1>", page, flags=re.S | re.I):
        text = " ".join(html.unescape(re.sub(r"<[^>]+>", " ", inside)).split())
        if tag.lower().startswith("h"):
            heading = text
        elif len(text) > 40:
            parts.append(f"{heading}: {text}"[:LONGEST] if heading else text[:LONGEST])
    return list(dict.fromkeys(parts))


async def best(question: str, names: dict[str, str], ask: str, least: float) -> list[str]:
    """The names that Prism says yes to, the best first."""
    keys = list(names)
    some = [keys[i:i + IN_ONE_CALL] for i in range(0, len(keys), IN_ONE_CALL)]
    found = {}
    for one in await asyncio.gather(*[ask_prism({"question": question, **{key: names[key] for key in part}}, {key: ask.format(name=key) for key in part}) for part in some]):
        found |= one
    return sorted((key for key in keys if found[key] >= least), key=lambda key: -found[key])


async def search_who(question: str) -> list[dict]:
    """The paragraphs of WHO that help with the question, each with title, url and text."""
    start = time.perf_counter()
    slugs = sorted(set(re.findall(r'fact-sheets/detail/([a-z0-9()\-]+)', await read(LIST_URL), re.I)))
    if not slugs:
        return []
    names = {f"sheet_{i}": slug.replace("-", " ") for i, slug in enumerate(slugs)}
    chosen = [slugs[int(key.split("_")[1])] for key in (await best(question, names, "Would a WHO fact sheet with the name {name} have the answer to question?", FITS))[:MOST_SHEETS]]
    pages = dict(zip(chosen, await asyncio.gather(*[read(SHEET_URL + slug) for slug in chosen])))
    parts = {f"part_{i}": (slug, text) for i, (slug, text) in enumerate((slug, text) for slug, page in pages.items() for text in paragraphs(page))}
    if not parts:
        return []
    good = (await best(question, {key: text for key, (_, text) in parts.items()}, "Does {name} have facts that answer question?", HELPS))[:MOST_PARTS]
    found = [{"title": f"WHO: {parts[key][0].replace('-', ' ')}", "url": SHEET_URL + parts[key][0], "text": parts[key][1]} for key in good]
    note("who", question, found, time.perf_counter() - start)
    return found
