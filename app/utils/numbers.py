import re

NUMBER_WORDS = set(
    "zero two three four five six seven eight nine ten eleven twelve thirteen fourteen "
    "fifteen sixteen seventeen eighteen nineteen twenty thirty forty fifty sixty seventy "
    "eighty ninety hundred thousand lakh".split()
)


def number_words(text: str) -> set[str]:
    """Numbers written as words, like {"fifty", "four"}."""
    return set(re.findall(r"[a-z]+", text.lower())) & NUMBER_WORDS
