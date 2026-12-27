"""The chat can only read. To change the list, it writes down why and what, and Prism decides if the person really asked for that."""
from typing import Literal

from fastapi import HTTPException
from pydantic import BaseModel, Field

from app.services.sarvam_gateway import ask_prism


class AskToUpdate(BaseModel):
    """Ask for access to their saved list of spends, to add, change or delete something in it."""
    kinds: list[Literal["add", "change", "delete"]] = Field(min_length=1, description="add for something new they paid for. change and delete for a spend that is in the list.")
    why: str = Field(max_length=300, description="In English: why their list needs an update. Say what the person said that asks for it.")
    what: str = Field(max_length=600, description="In English: what will be updated, each thing with the details they gave. Keep their own words for days, like yesterday.")
    question: str = Field(description="If the message also asks something about their spends: that question in full, in English. If not, leave it empty.")


# Measured on 38 messages. A real order got at least 0.67 on one of the first questions.
ASKS_FOR = {
    "add": ["Does message tell about something that the person bought or paid for, so that it can be added to their list?"],
    "change": ["Does message ask to change a spend that is saved in their list?",
               "Does message itself give a new value for a saved spend, or say which detail of it to change? A remark about an answer, or saying that an answer is wrong, does not."],
    "delete": ["Does message ask to remove a spend from their list?"],
}
ASKED = 0.5
ABOUT_TOTAL = "Does message talk about the total of a day or a period, and not about one purchase?"
A_TOTAL = 0.8  # remarks like "Thursday is only 120" got at least 0.83, and orders at most 0.73
ONLY_ASKS = "Is message only a question, or only a request to see something?"
A_QUESTION = 0.6  # questions got at least 0.70, and "Make it 60" got 0.54
LAST_ONE = "Does message go on about the same expense as the last line of just_before, and not about another one?"

NO_ACCESS = (
    "No access: the person did not ask to update their list. A total or an answer is not saved in the list, so it cannot be changed there. "
    "If they ask or remark something about their spends, call Understand."
)


async def give_access(text: str, just_before: list[str], asks: AskToUpdate) -> dict[str, bool] | None:
    """What the update flow may do, or None for no access."""
    questions = {f"{kind}{i}": question for kind in dict.fromkeys(asks.kinds) for i, question in enumerate(ASKS_FOR[kind])}
    try:
        chances = await ask_prism(
            {"just_before": just_before, "message": text, "why": asks.why, "what": asks.what},
            {**questions, "total": ABOUT_TOTAL, "only_asks": ONLY_ASKS, "last_one": LAST_ONE},
        )
    except HTTPException as error:
        if error.status_code == 402:
            raise
        return {"adds": "add" in asks.kinds, "changes": set(asks.kinds) != {"add"}, "last_one": True}  # without Prism, the person still confirms every card
    if chances["total"] >= A_TOTAL or chances["only_asks"] >= A_QUESTION:
        return None
    allowed = {kind for kind in asks.kinds if max(chances[f"{kind}{i}"] for i in range(len(ASKS_FOR[kind]))) >= ASKED}
    if not allowed:
        return None
    return {"adds": "add" in allowed, "changes": bool(allowed - {"add"}), "last_one": chances["last_one"] >= 0.5}
