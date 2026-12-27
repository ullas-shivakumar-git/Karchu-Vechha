import os
import re
from functools import lru_cache

import httpx
from dotenv import load_dotenv

load_dotenv()

USDA_URL = "https://api.nal.usda.gov/fdc/v1/foods/search"
USDA_KEY = os.getenv("USDA_API_KEY", "DEMO_KEY")

ML_PER_CUP = 236.588


MOST_MATCHES = 8

# Words that do not make it another food. "Almonds, unroasted" is still plain almonds.
PLAIN_WORDS = {"raw", "fresh", "whole", "plain", "nfs", "nuts", "nut", "unroasted", "unprepared", "mature", "seeds", "seed", "all", "types", "common"}


def ask_usda(query: str, all_words: bool, size: int) -> list[dict]:
    response = httpx.post(
        USDA_URL,
        headers={"X-Api-Key": USDA_KEY},
        json={"query": query, "pageSize": size, "requireAllWords": all_words, "dataType": ["SR Legacy", "Survey (FNDDS)"]},
        timeout=15.0,
    )
    response.raise_for_status()
    return response.json()["foods"]


def words_in(name: str) -> set[str]:
    name = re.sub(r"\(.*?\)", "", name.lower())
    return {word.removesuffix("es") if word.endswith("oes") else word.rstrip("s") for word in re.findall(r"[a-z]+", name)}


# "Chicken, skin, raw" is not chicken, but "Chicken, meat and skin, raw" is
PARTS = {"skin", "giblet", "gizzard", "liver", "heart", "neck", "feet", "leave", "peel", "bone", "tail"}


def is_only_a_part(query: str, name: str) -> bool:
    found = words_in(name)
    whole = {"meat", "flesh", "with", "without"} & found
    return bool((PARTS & found) - words_in(query)) and not whole


def how_far(query: str, name: str) -> int:
    """How many words make this another food than the one we asked for. 0 is the closest."""
    plain = {word.rstrip("s") for word in PLAIN_WORDS}
    asked, found = words_in(query) - plain, words_in(name) - plain
    return len(found - asked) + 3 * len(asked - found)


@lru_cache(maxsize=500)
def search_foods(name: str) -> list[dict]:
    """The closest foods. USDA often puts "Clementine, raw" first for "almonds raw", so we ask for all the words,
    then without "raw", and only then for any of the words."""
    found = ask_usda(name, True, 25)
    simple = name.lower().removesuffix(" raw")
    if len(found) < 3 and simple != name.lower():
        found += ask_usda(simple, True, 50)
    if not found:
        found = ask_usda(name, False, 10)

    found = list({food["fdcId"]: food for food in found}.values())
    found = [food for food in found if not is_only_a_part(name, food["description"])] or found
    found.sort(key=lambda food: how_far(name, food["description"]))
    foods = [read_food(food) for food in found]
    return [food for food in foods if food["nutrients"]][:MOST_MATCHES]


def read_food(found: dict) -> dict:
    other_names = f"{found.get('commonNames', '')};{found.get('additionalDescriptions', '')}"
    aliases = [word.strip() for word in other_names.replace(",", ";").split(";") if word.strip()]

    nutrients = {}
    for nutrient in found["foodNutrients"]:
        if nutrient.get("value") and nutrient["unitName"] != "kJ":
            nutrients[nutrient["nutrientName"]] = {"value": nutrient["value"], "unit": nutrient["unitName"].lower()}

    food = {
        "food_id": f"usda_{found['fdcId']}",
        "name": found["description"],
        "aliases": aliases,
        "nutrients": nutrients,
        "measures": {},  # grams in one piece, like {"1 egg": 50}
    }
    for measure in found.get("foodMeasures", []):
        name = measure.get("disseminationText") or ""
        if name.startswith("1 ") and "inch" not in name:
            food["measures"][name] = measure["gramWeight"]
    if "1 cup" in food["measures"]:
        food["grams_per_litre"] = food["measures"]["1 cup"] / ML_PER_CUP * 1000
    return food
