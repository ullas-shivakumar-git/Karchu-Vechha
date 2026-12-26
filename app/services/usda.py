import os

import httpx
from dotenv import load_dotenv

load_dotenv()

USDA_URL = "https://api.nal.usda.gov/fdc/v1/foods/search"
USDA_KEY = os.getenv("USDA_API_KEY", "DEMO_KEY")

ML_PER_CUP = 236.588


def search_foods(name: str) -> list[dict]:
    response = httpx.post(
        USDA_URL,
        headers={"X-Api-Key": USDA_KEY},
        json={"query": name, "pageSize": 5, "dataType": ["SR Legacy", "Survey (FNDDS)"]},
        timeout=15.0,
    )
    response.raise_for_status()
    foods = [read_food(found) for found in response.json()["foods"]]
    return [food for food in foods if food["nutrients"]]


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
    }
    for measure in found.get("foodMeasures", []):
        if measure.get("disseminationText") == "1 cup":
            food["grams_per_litre"] = measure["gramWeight"] / ML_PER_CUP * 1000
    return food
