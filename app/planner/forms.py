"""Forms that the model fills in, instead of free text."""
import json
import re

from pydantic import BaseModel, Field

from app.harness.models import ToolError
from app.services.sarvam_gateway import chat


class Understand(BaseModel):
    """They want to know something about their spends, or say something about an answer. Say in three different ways what they may want."""
    understandings: list[str] = Field(min_length=1, max_length=3, description="In English, one full sentence each, clear without the chat. A time stays in words, like this week, without its days.")
    ask: str = Field(description="A short question to the person, in their language, for when none of these is clear.")


def form_tool(form: type[BaseModel]) -> dict:
    return {"type": "function", "function": {"name": form.__name__, "description": form.__doc__, "parameters": form.model_json_schema()}}


async def fill_form(messages: list[dict], form: type[BaseModel]) -> BaseModel:
    """The model fills in one form. If it is wrong, it gets one more chance."""
    messages = list(messages)
    for _ in range(2):
        message, _ = await chat(messages, [form_tool(form)])
        calls = message.get("tool_calls") or []
        try:
            if not calls:
                raise ValueError("nothing was called")
            return form.model_validate_json(calls[0]["function"]["arguments"])
        except ValueError as error:  # a wrong form is a ValueError too
            messages += [{"role": "assistant", "content": message.get("content") or json.dumps([call["function"] for call in calls], ensure_ascii=False)},
                         {"role": "user", "content": f"That did not work: {str(error)[:400]}\nCall {form.__name__} again."}]
    raise ToolError("The model did not fill in the form.")


def called_in_text(text: str) -> list[dict]:
    """After its own call in the chat, the model often writes the next one as text: [{"name": "Understand", "arguments": "{...}"}]"""
    try:
        written = json.loads(text)
    except ValueError:
        return []
    written = written if isinstance(written, list) else [written]
    return [{"name": one["name"], "arguments": one["arguments"] if isinstance(one["arguments"], str) else json.dumps(one["arguments"], ensure_ascii=False)}
            for one in written if isinstance(one, dict) and isinstance(one.get("name"), str) and "arguments" in one]


def forms_in(message: dict, *forms: type[BaseModel]) -> tuple[list[BaseModel], str]:
    """Every form in a reply, and what was wrong if there is none. After its own form in the chat, the model often writes the next one as text."""
    found, problem = [], ""
    written = [(call["function"]["name"], call["function"]["arguments"]) for call in message.get("tool_calls") or []]
    written += [(None, text) for text in re.findall(r"\{.*\}", message.get("content") or "", re.S)] if not written else []
    for name, text in written:
        for form in forms:
            if name in (None, form.__name__):
                try:
                    found.append(form.model_validate_json(text))
                    break
                except ValueError as error:
                    problem = f"{text[:500]}\nThat did not work: {str(error)[:400]}"
    return found, problem
