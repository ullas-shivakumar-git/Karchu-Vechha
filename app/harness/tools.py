from decimal import Decimal

import httpx
from pydantic import BaseModel, field_validator

from app.services.usda import search_foods

FOUND_FOODS = {}

UNITS = {
    "kg": 1000, "kilo": 1000, "kilogram": 1000,
    "g": 1, "gm": 1, "gram": 1,
    "litre": "litre", "liter": "litre", "l": "litre",
}

class ToolError(Exception):
    """A problem the model should hear about"""

class Spend(BaseModel):
    item: str | None = None 
    quantity: str | None = None 
    unit: str | None = None
    amount: Decimal | None = None
    brand: str | None = None
    category: str | None = None
    description: str | None = None

    @field_validator("quantity","unit","amount", mode="before")
    @classmethod
    def empty_to_none(cls,value):
        return None if value == "" else value

class FindFoodInput(BaseModel):
    name:str 

class CalculateInput(BaseModel):
    spend_id: int
    food_id: str


def find_food(args: FindFoodInput, spends: list[Spend]) -> dict:
    """Search a US food database. Returns up to 5 matches.

    Use a plain English name, never an Indian one, and add "raw" for food bought to cook.
    Good searches: toor dal = "pigeon peas mature seeds raw", moong dal = "mung beans mature seeds raw",
    chana = "chickpeas mature seeds raw", urad dal = "mungo beans mature seeds raw",
    masoor dal = "lentils raw", rajma = "kidney beans mature seeds raw", rice = "rice white raw",
    atta = "wheat flour whole-grain", milk = "milk whole", curd = "yogurt plain whole milk",
    matar = "green peas raw", ghee = "butter clarified ghee", paneer = "paneer".
    """
    try:
        foods = search_foods(args.name)
    except httpx.HTTPError:
        raise ToolError("The food search is not working right now.")
    if not foods:
        raise ToolError(f"No food found for {args.name}")

    matches = []
    for food in foods:
        FOUND_FOODS[food["food_id"]] = food
        matches.append({"food_id": food["food_id"], "name": food["name"], "aliases": food["aliases"]})
    return {"matches": matches}

def grams_bought(spend: Spend, food:dict) -> Decimal:
    if spend.quantity is None or not spend.unit:
        raise ToolError("The weight is missing , ask the person")
    size = UNITS.get(spend.unit.lower().strip().rstrip("s."))
    if size == "litre":
        size = food.get("grams_per_litre")
    if size is None:
        raise ToolError(f"Cannot turn '{spend.unit}' of {food['name']} into grams")

    return Decimal(spend.quantity) * Decimal(str(size))

def calculate(args: CalculateInput, spends: list[Spend]) -> dict:
    """Work out all the nutrients and the cost of 10 g of protein for one spend."""
    if not 0 <= args.spend_id < len(spends):
        raise ToolError("There is no spend with that spend_id.")
    food = FOUND_FOODS.get(args.food_id)
    if food is None:
        raise ToolError("There is no food with that food_id. Call find_food first.")

    spend = spends[args.spend_id]
    portions = grams_bought(spend, food) / 100

    nutrients = {}
    for name, nutrient in food["nutrients"].items():
        total = portions * Decimal(str(nutrient["value"]))
        digits = 0 if nutrient["unit"] == "kcal" else 1
        nutrients[name] = f"{total:.{digits}f} {nutrient['unit']}"

    result = {
        "spend_id": args.spend_id,
        "item": spend.item,
        "food": food["name"],
        "nutrients": nutrients,
        "source": "USDA FoodData Central",
    }
    protein = food["nutrients"].get("Protein")
    if spend.amount and protein:
        protein_bought = portions * Decimal(str(protein["value"]))
        result["rupees_per_10g_protein"] = float(round(spend.amount / protein_bought * 10, 2))
    return result

TOOLS = {
    "find_food": (find_food,FindFoodInput),
    "calculate": (calculate,CalculateInput)
}

TOOL_SCHEMAS = []
for name, (function,input_model) in TOOLS.items():
    TOOL_SCHEMAS.append ({
        "type": "function",
        "function":{
            "name": name,
            "description": function.__doc__,
            "parameters": input_model.model_json_schema(),
        },
    })

def run_tool(name: str, arguments: str, spends: list[Spend])-> dict:
    if name not in TOOLS:
        return {"error": f"There is no tool named {name}"}

    function, input_model = TOOLS[name]
    try:
        args = input_model.model_validate_json(arguments)
        return function(args,spends)
    except ToolError as e:
        return {"error": str(e)}
    except ValueError:
        return {"error": "The tool input was invalid"}
