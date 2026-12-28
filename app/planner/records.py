"""What a record in the list looks like. The operations read only this, so an income or a subscription needs a new Record here, and no new operations."""
from dataclasses import dataclass


@dataclass(frozen=True)
class Field:
    name: str  # in a saved record, and in "new" of a step
    about: str
    old: str = ""  # its name in "old" of a step, if it can say which record they mean
    said: str = ""  # the question for Prism: is this value of the step really in the message?
    left_out: str = ""  # the question for Prism: does the message say something about this field?


@dataclass(frozen=True)
class Record:
    word: str
    name: str  # the field that says what it is
    amount: str
    day: str
    fields: tuple[Field, ...]

    def identify(self) -> dict[str, str]:
        """The parts of "old" that code can compare with a saved record."""
        return {one.old: one.name for one in self.fields if one.old}


# The questions were measured on 34 messages in 4 languages: right 0.48 or more, wrong 0.09 or less.
# Prism takes "two entries" or "20" for a quantity, so what is left out of prices and quantities is found by code, from the numbers.
PRICE = "Does message say the price {value}?"
DAY = "Is {value} a day that message names? Use today to work out words like yesterday."
SPEND = Record(word="purchase", name="item", amount="amount", day="date_posted", fields=(
    Field("item", "what was bought", said="Does message talk about {value}?"),
    Field("date_posted", "the day", old="day", said=DAY, left_out="Does message say when, with a word like yesterday or a date?"),
    Field("amount", "the total price", old="price", said=PRICE),
    Field("per_unit_cost", "the price for one", said=PRICE),
    Field("brand", "the brand or shop", old="brand", said="Does message say the brand or shop {value}?", left_out="Does message name a brand or a shop?"),
    Field("quantity", "how many or how much", said="Does message say the quantity {value}?"),
    Field("description", "another detail", said='Does message say the detail "{value}", also if it is in another language?',
          left_out="Apart from the item, its price, quantity, day and shop, does message give another detail about the purchase, such as for whom or what it was?"),
))
