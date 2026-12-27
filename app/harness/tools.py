"""Two functions for the nutrition and summary buttons. Everything else reads the data with data_tools."""
from decimal import Decimal

import httpx
from pydantic import BaseModel, Field, ValidationError

from app.harness.models import Spend, ToolError
from app.services.usda import search_foods

FOUND_FOODS = {}

UNITS = {
    "kg": 1000, "kilo": 1000, "kilogram": 1000,
    "g": 1, "gm": 1, "gram": 1,
    "litre": "litre", "liter": "litre", "l": "litre",
}

PIECES = {"", "piece", "pc", "no", "item", "unit", "dozen"}

class FindFoodInput(BaseModel):
    name: str
    item: str = Field(min_length=1, description="The item from the list that you search this food for, copied exactly. If it is not in the list, the food the person named.")

class CalculateInput(BaseModel):
    spend_id: int
    food_id: str
    measure: str | None = None


def find_food(args: FindFoodInput, spends: list[Spend]) -> dict:
    """Search a US food database. Returns the closest matches.

    Use a plain English name, never an Indian one, and add "raw" for food bought to cook.
    Good searches: toor dal = "pigeon peas mature seeds raw", moong dal = "mung beans mature seeds raw",
    chana = "chickpeas mature seeds raw", urad dal = "mungo beans mature seeds raw",
    masoor dal = "lentils raw", rajma = "kidney beans mature seeds raw", rice = "rice white raw",
    atta = "wheat flour whole-grain", besan or gram flour = "chickpea flour", milk = "milk whole", curd = "yogurt plain whole milk",
    matar = "green peas raw", eggs = "egg whole raw", banana = "banana raw", ghee = "butter clarified ghee", paneer = "paneer".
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
        matches.append({
            "food_id": food["food_id"],
            "name": food["name"],
            "aliases": food["aliases"],
            "measures": usual_measures(food, spends),
        })
    return {"matches": matches}

def usual_measures(food: dict, spends: list[Spend]) -> list[str]:
    """The pieces to choose from. Without a size in the spend, only the normal size is left."""
    names = [name for name in food["measures"] if "fl oz" not in name]
    said = " ".join(f"{spend.item} {spend.description}" for spend in spends).lower()
    if any(size in said for size in ("small", "large", "big", "mini")):
        return names
    normal = [name for name in names if "medium" in name or "regular" in name]
    if normal:
        names = [name for name in names if name in normal or not any(size in name for size in ("small", "large"))]
    return names


def grams_in_one(spend: Spend, food: dict, measure: str | None) -> tuple[Decimal, bool]:
    """Grams in one kg, litre or piece, and whether it is only an average."""
    if spend.quantity is None:
        raise ToolError("The quantity is missing. Leave nutrition out.")

    # A real weight is better than an average piece, so look at the unit first
    unit = (spend.unit or "").lower().strip().rstrip("s.")
    size = UNITS.get(unit)
    if size == "litre":
        size = food.get("grams_per_litre")
    if size is not None:
        return Decimal(str(size)), False

    # "1 packet" is not "1 biscuit", so the measure must be about the same unit
    choices = usual_measures(food, [spend])
    if unit not in PIECES:
        choices = [name for name in choices if unit in name]
        if not choices:
            raise ToolError(f"Nobody knows the weight of one {unit}. Leave nutrition out.")
    if measure in choices:
        return Decimal(str(food["measures"][measure])), True
    if choices:
        raise ToolError(f"The weight is missing. Call calculate again with the measure that fits, from {choices}. If none fits, leave nutrition out.")
    raise ToolError("The weight is missing, and this food has no measures. Try another match that has one, or leave nutrition out.")

def calculate(args: CalculateInput, spends: list[Spend]) -> dict:
    """Work out all the nutrients and the cost of 10 g of protein for one spend.

    For things that are counted, like 6 eggs, set measure to the one that fits from find_food, such as "1 egg".
    For kg, gram or litre, leave measure out. The nutrients are already the total for everything bought.
    """
    if not 0 <= args.spend_id < len(spends):
        raise ToolError("There is no spend with that spend_id.")
    food = FOUND_FOODS.get(args.food_id)
    if food is None:
        raise ToolError("There is no food with that food_id. Call find_food first.")

    spend = spends[args.spend_id]
    grams, is_average = grams_in_one(spend, food, args.measure)
    portions = count_of(spend) * grams / 100
    result = nutrition_of(food, portions, spend.amount, is_average)
    if is_average:
        result["average_weight_of_one"] = f"{grams:.0f} g"
    return {"spend_id": args.spend_id, "item": spend.item, **result}


def count_of(spend: Spend) -> Decimal:
    count = Decimal(spend.quantity)
    return count * 12 if (spend.unit or "").lower().strip() == "dozen" else count


def nutrition_of(food: dict, portions: Decimal, amount: Decimal | None, is_average: bool) -> dict:
    """All the nutrients in this many portions of 100 g."""
    nutrients = {}
    for name, nutrient in food["nutrients"].items():
        total = portions * Decimal(str(nutrient["value"]))
        digits = 0 if nutrient["unit"] == "kcal" else 1
        nutrients[name] = f"{total:.{digits}f} {nutrient['unit']}"

    result = {
        "food": food["name"],
        "nutrients": nutrients,
        "source": "USDA FoodData Central",
    }
    # A ready sentence, so that the model does not multiply the total again
    main = [f"{nutrients[key]} {word}" for key, word in (("Protein", "of protein"), ("Energy", "")) if key in nutrients]
    result["total_bought"] = ("about " if is_average else "") + " and ".join(main).strip()
    protein = food["nutrients"].get("Protein")
    if amount and protein:
        protein_bought = portions * Decimal(str(protein["value"]))
        result["rupees_per_10g_protein"] = float(round(amount / protein_bought * 10, 2))
    return result


TOOLS = {
    "find_food": (find_food,FindFoodInput),
    "calculate": (calculate,CalculateInput),
}

TOOL_SCHEMAS = {}
for name, (function,input_model) in TOOLS.items():
    TOOL_SCHEMAS[name] = {
        "type": "function",
        "function":{
            "name": name,
            "description": function.__doc__,
            "parameters": input_model.model_json_schema(),
        },
    }

def run_tool(name: str, arguments: str, spends: list[Spend])-> dict:
    if name not in TOOLS:
        return {"error": f"There is no tool named {name}"}

    function, input_model = TOOLS[name]
    try:
        args = input_model.model_validate_json(arguments)
        return function(args,spends)
    except ToolError as e:
        return {"error": str(e)}
    except ValidationError as e:
        problem = e.errors()[0]
        return {"error": f"The tool input was invalid. {'.'.join(map(str, problem['loc']))}: {problem['msg']}"}
    except ValueError:
        return {"error": "The tool input was invalid"}
