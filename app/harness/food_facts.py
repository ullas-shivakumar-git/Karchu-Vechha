"""The food at USDA that is the same as a bought item, and what WHO says about sugar, salt, fat and fibre."""
import asyncio

import httpx

from app.harness.models import ToolError
from app.services.sarvam_gateway import ask_prism
from app.services.usda import search_foods

CHOICES = 3  # matches from USDA that Prism chooses from

# Read on 27 December 2026 from who.int/news-room/fact-sheets/detail/healthy-diet and .../sodium-reduction
WHO = {
    "sugar": "less than 50 g of free sugars a day for an adult who needs about 2000 kcal",
    "salt": "less than 5 g of salt a day for an adult",
    "saturated fat": "at most 10% of the energy in a day from saturated fat",
    "fibre": "at least 25 g of fibre a day for everyone older than 10",
}
SUGAR_NOTE = "WHO counts only free sugars, like added sugar, honey and juice. The USDA numbers also count the natural sugar in milk and fruit."

# What USDA calls the food that people here buy
ENGLISH = {
    "toor dal": "pigeon peas mature seeds raw", "tur dal": "pigeon peas mature seeds raw", "dal": "lentils raw",
    "moong dal": "mung beans mature seeds raw", "masoor dal": "lentils raw", "urad dal": "mungo beans mature seeds raw",
    "chana": "chickpeas mature seeds raw", "chana dal": "chickpeas mature seeds raw", "rajma": "kidney beans mature seeds raw",
    "atta": "wheat flour whole-grain", "wheat flour": "wheat flour whole-grain", "besan": "chickpea flour", "maida": "wheat flour white all-purpose",
    "rice": "rice white raw", "milk": "milk whole", "curd": "yogurt plain whole milk", "ghee": "butter clarified ghee", "paneer": "cheese paneer",
    "egg": "egg whole raw", "eggs": "egg whole raw", "sugar": "sugar granulated", "salt": "salt table", "coffee": "coffee brewed", "tea": "tea hot chai with milk", "pizza": "pizza cheese topping regular crust",
    "biscuit": "marie biscuit", "biscuits": "marie biscuit", "chips": "potato chips plain", "veg biryani": "biryani with vegetables",
    "chicken biryani": "biryani with chicken", "cold drink": "soft drink cola", "ice cream": "ice cream vanilla", "potato": "potato flesh and skin raw",
}


async def same_foods(names: list[str]) -> dict[str, dict]:
    """The USDA food for each name. Prism checks every match, and a food with no good match is left out."""
    def search(name: str) -> list[dict]:
        try:
            return search_foods(ENGLISH.get(name, name))[:CHOICES]
        except httpx.HTTPError:
            return []

    limit = asyncio.Semaphore(12)

    async def one(name: str) -> list[dict]:
        async with limit:
            return await asyncio.to_thread(search, name)

    matches = await asyncio.gather(*map(one, names))
    pairs = {f"pair_{i}_{j}": (name, food) for i, (name, foods) in enumerate(zip(names, matches)) for j, food in enumerate(foods)}
    if not pairs:
        raise ToolError("The food search is not working right now.")
    chances = await ask_prism(
        {key: {"bought_in_India": name, "food": food["name"]} for key, (name, food) in pairs.items()},
        {key: f"In {key}, is food the same everyday food as bought_in_India, in the form that people buy it?" for key in pairs},
    )
    best = {}
    for key, (name, food) in pairs.items():
        if chances[key] >= 0.5 and chances[key] > best.get(name, (0, None))[0]:
            best[name] = (chances[key], food)
    return {name: food for name, (_, food) in best.items()}

