import json
from pathlib import Path
from string import Template

FOLDER = Path(__file__).parent

def load_prompt(name: str , **values) -> str:
    text = (FOLDER/f"{name}.md").read_text(encoding="utf-8")
    return Template(text).substitute(values)


# Sentences that must never be made up. Translated once with Sarvam 105B, and saved.
SENTENCES = json.loads((FOLDER / "sentences.json").read_text(encoding="utf-8"))


def fixed_sentence(name: str, language: str, **values) -> str:
    return SENTENCES.get(language, SENTENCES["en-IN"])[name].format(**values)
