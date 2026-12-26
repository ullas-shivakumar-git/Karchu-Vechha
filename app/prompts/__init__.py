from pathlib import Path
from string import Template

FOLDER = Path(__file__).parent

def load_prompt(name: str , **values) -> str:
    text = (FOLDER/f"{name}.md").read_text(encoding="utf-8")
    return Template(text).substitute(values)