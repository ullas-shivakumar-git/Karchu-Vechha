"""Which letters each language is written in, so that code can check the language of an answer."""

DEVANAGARI = ("\u0900", "\u097f")
SCRIPTS = {
    "Hindi": DEVANAGARI, "Marathi": DEVANAGARI, "Bengali": ("\u0980", "\u09ff"), "Punjabi": ("\u0a00", "\u0a7f"),
    "Gujarati": ("\u0a80", "\u0aff"), "Odia": ("\u0b00", "\u0b7f"), "Tamil": ("\u0b80", "\u0bff"),
    "Telugu": ("\u0c00", "\u0c7f"), "Kannada": ("\u0c80", "\u0cff"), "Malayalam": ("\u0d00", "\u0d7f"),
}
ENOUGH = 0.5  # brands and units like kcal stay in English letters


def in_its_script(text: str, language: str) -> bool:
    """Is most of the text in the letters of this language? English and unknown languages always pass."""
    letters = [one for one in text if one.isalpha()]
    if language not in SCRIPTS or not letters:
        return True
    first, last = SCRIPTS[language]
    return sum(first <= one <= last for one in letters) >= ENOUGH * len(letters)
