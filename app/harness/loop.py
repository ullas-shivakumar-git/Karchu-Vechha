import asyncio
import json
import re

from fastapi import HTTPException

from app.harness.models import Spend
from app.harness.tools import TOOL_SCHEMAS, run_tool
from app.prompts import load_prompt
from app.services.sarvam_gateway import ask_prism, chat
from app.utils.numbers import number_words

MAX_TURNS = 5
EXAMPLE_NUMBERS = {54.0, 100.0}  # the examples "milk 54 rupees" and "auto 100"
DIFFERENT_FOOD = 0.2  # Prism gives almonds for peanuts 0.1, and curd for yogurt 0.43


def numbers_in(text: str) -> set[float]:
    found = re.findall(r"\d[\d,]*(?:\.\d+)?", text)
    return {float(number.replace(",", "")) for number in found}


def numbers_from(name: str, result: dict) -> set[float]:
    """The numbers of one tool result that the answer may use."""
    if name == "find_food":
        return set()
    if "nutrients" not in result:
        return numbers_in(json.dumps(result, ensure_ascii=False))
    parts = [result.get("bought", ""), result.get("note", ""), *result["nutrients"].values(), result.get("rupees_per_10g_protein", ""), result.get("average_weight_of_one", "")]
    return {10.0} | numbers_in(" ".join(map(str, parts)))  # 10 is from "every 10 g of protein"


async def keep_same_food(name: str, result: dict, item: str = "") -> dict:
    """Prism checks each match, so that "egg" never becomes "Egg, Benedict"."""
    foods = {f"food_{i}": match["name"] for i, match in enumerate(result["matches"], start=1)}
    questions = {
        key: f"Is {key} the plain everyday food that household_in_India_bought means, in the form it is sold in a shop?"
        for key in foods
    }
    if item:
        questions["same"] = "Is searched_for the English name of the same food as item, or that food as it is sold raw?"
    try:
        chances = await ask_prism({"household_in_India_bought": name.removesuffix(" raw"), "item": item, "searched_for": name, **foods}, questions)
    except HTTPException:
        return {"error": "The food check is not working right now. Leave nutrition out."}
    if item and chances["same"] < DIFFERENT_FOOD:
        return {"error": f"{name} is not {item}. Search again with an English name for {item}."}
    same = [match for key, match in zip(foods, result["matches"]) if chances[key] >= 0.5]
    if not same:
        names = "; ".join(match["name"] for match in result["matches"][:5])
        return {"error": f"None of the matches is really {name}. They were: {names}. Try one other common English name, or leave nutrition out."}
    return {"matches": same}


def without_examples(answer: str) -> str:
    """Leave out our own examples, like "auto 100". They come from the prompt, so they are not wrong numbers."""
    def keep(quoted: re.Match) -> str:
        numbers = numbers_in(quoted[0])
        return "" if numbers and numbers <= EXAMPLE_NUMBERS else quoted[0]

    return re.sub(r'["“][^"“”\n]{1,60}["”]', keep, answer)


def find_problem(answer: str, asked: str, known: set[float], used_tools: bool) -> str | None:
    """Check an answer. Gives back what the model must fix, or None if it is fine."""
    in_words = number_words(answer) - number_words(asked)
    if in_words:
        return f"You wrote numbers as words: {sorted(in_words)}. Write the answer again with digits, like 54 and not fifty four."

    wrong = numbers_in(answer) - known - {float(round(number)) for number in known}
    if not wrong:
        return None
    if used_tools:
        advice = "Copy every number exactly from the list or from the tools. Leave out any difference or sum you worked out yourself."
    else:
        advice = "No tool gave you a number. If the question is about their spends or food, use the tools now. If not, only leave these numbers out."
    return f"These numbers are wrong: {sorted(wrong)}. Write the answer again. {advice}"


async def run_loop(messages: list[dict], tools: list[str], spends: list[Spend], known: set[float]) -> str | None:
    """The small harness for the nutrition agent. The model asks for tools, code runs them, and code checks the answer."""
    asked = messages[-1]["content"]
    schemas = [TOOL_SCHEMAS[name] for name in tools]
    used_tools = False

    for _ in range(MAX_TURNS):
        message, _ = await chat(messages, schemas)
        tool_calls = message.get("tool_calls")
        if not tool_calls:
            answer = (message.get("content") or "").strip()
            problem = find_problem(answer, asked, known, used_tools) if answer else "Write the answer."
            if not problem:
                return answer
            messages.append({"role": "assistant", "content": answer})
            messages.append({"role": "user", "content": problem})
            continue

        messages.append({"role": "assistant", "content": message.get("content") or "", "tool_calls": tool_calls})
        for call in tool_calls:
            name, arguments = call["function"]["name"], call["function"]["arguments"]
            result = await asyncio.to_thread(run_tool, name, arguments, spends)
            if name == "find_food" and "error" not in result:
                search = json.loads(arguments)
                result = await keep_same_food(search["name"], result, search["item"])
            if "error" not in result:
                numbers = numbers_from(name, result)
                known = known | numbers
                used_tools = used_tools or bool(numbers)
            messages.append({"role": "tool", "tool_call_id": call["id"], "content": json.dumps(result, ensure_ascii=False)})

    return None


async def run_harness(spends: list[Spend], language: str, prompt: str = "nutrition") -> str | None:
    """The nutrition agent. It looks at a few spends and says what the money bought."""
    spend_list = []
    known = {10.0}
    for number, spend in enumerate(spends):
        details = spend.model_dump(mode="json", exclude={"date_posted"})
        spend_list.append({"spend_id": number, **details})
        known |= numbers_in(" ".join(str(value) for value in details.values()))

    messages = [
        {"role": "system", "content": load_prompt(prompt, language=language)},
        {"role": "user", "content": json.dumps(spend_list, ensure_ascii=False)},
    ]
    return await run_loop(messages, ["find_food", "calculate"], spends, known)
