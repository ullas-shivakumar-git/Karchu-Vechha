import asyncio
import json
import re

from app.harness.tools import TOOL_SCHEMAS,Spend,run_tool
from app.prompts import load_prompt
from app.services.sarvam_gateway import chat

MAX_TURNS = 5


def numbers_in(text: str) -> set[float]:
    found = re.findall(r"\d[\d,]*(?:\.\d+)?", text)
    return {float(number.replace(",", "")) for number in found}


def made_up_numbers(answer: str, spends: list[Spend], results: list[dict]) -> set[float]:
    """Numbers in the answer that came from neither the spends nor calculate."""
    known = {10.0}  # from "every 10 g of protein"
    for spend in spends:
        for value in spend.model_dump().values():
            known |= numbers_in(str(value))
    for result in results:
        for value in result["nutrients"].values():
            known |= numbers_in(value)
        known |= numbers_in(str(result.get("rupees_per_10g_protein", "")))
    known |= {float(round(number)) for number in known}
    return numbers_in(answer) - known

async def run_harness(spends: list[Spend], language: str, prompt: str = "nutrition") -> str|None :
    spend_list = []
    for number, spend in enumerate(spends):
        spend_list.append({"spend_id":number,**spend.model_dump(mode="json")})

    print("Spends : ", spend_list)
    messages = [
        {"role": "system", "content": load_prompt(prompt, language=language)},
        {"role": "user", "content": json.dumps(spend_list, ensure_ascii=False)},
    ]

    results = []
    for turn in range(MAX_TURNS):
        message , usage = await chat(messages, TOOL_SCHEMAS)
        print("TURN:", turn+1," cost:", usage)
        tool_calls = message.get("tool_calls")
        if not tool_calls:
            answer = message.get("content") or ""
            wrong = made_up_numbers(answer, spends, results)
            if not wrong:
                return answer
            print("Made-up numbers:", len(wrong))
            messages.append({"role": "assistant", "content": answer})
            messages.append({
                "role": "user",
                "content": f"These numbers are wrong: {sorted(wrong)}. Write the answer again. Copy every number exactly from the list or from calculate.",
            })
            continue

        messages.append({"role": "assistant", "content": message.get("content") or "", "tool_calls": tool_calls})

        for call in tool_calls:
            name = call["function"]["name"]
            result = await asyncio.to_thread(run_tool, name, call["function"]["arguments"], spends)
            print( "Tool:",name,"->",result)
            if name == "calculate" and "error" not in result:
                results.append(result)
            messages.append({
                "role":"tool",
                "tool_call_id":call["id"],
                "content": json.dumps(result, ensure_ascii=False)
            })

    return None

            
