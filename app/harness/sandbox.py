"""Runs Python that the model wrote. It can only read a copy of the data, and it cannot reach files, the internet or our keys."""
import ast
import asyncio
import json
import os
import subprocess
import sys
import tempfile
from datetime import date, datetime
from decimal import Decimal

from app.harness.models import ToolError
from app.services.sarvam_gateway import INDIA_TIME

SECONDS = 3
MOST_CODE = 4000
MOST_RESULT = 3000

# Everything that is not in these lists is refused
NODES = (
    ast.Module, ast.FunctionDef, ast.arguments, ast.arg, ast.Return, ast.Assign, ast.AugAssign, ast.Expr, ast.If, ast.IfExp, ast.For,
    ast.Break, ast.Continue, ast.Pass, ast.Lambda, ast.Call, ast.keyword, ast.Name, ast.Constant, ast.Attribute, ast.Subscript, ast.Slice,
    ast.Starred, ast.List, ast.Tuple, ast.Dict, ast.Set, ast.ListComp, ast.SetComp, ast.DictComp, ast.GeneratorExp, ast.comprehension,
    ast.JoinedStr, ast.FormattedValue, ast.BinOp, ast.UnaryOp, ast.BoolOp, ast.Compare, ast.expr_context, ast.boolop, ast.unaryop, ast.cmpop,
    ast.Add, ast.Sub, ast.Mult, ast.Div, ast.FloorDiv, ast.Mod, ast.BitOr, ast.BitAnd,
)
METHODS = {
    "append", "extend", "add", "items", "keys", "values", "get", "setdefault", "update", "count", "index", "sort", "copy",
    "lower", "upper", "title", "strip", "split", "join", "replace", "startswith", "endswith",
    "year", "month", "day", "days", "weekday", "isoformat", "strftime", "quantize",
}

READY = {"datetime": {"date", "timedelta"}, "decimal": {"Decimal"}}  # the code has these already

# This runs in a new process, with no keys in its environment
CHILD = r'''
import json, re, sys, time
from datetime import date, timedelta
from decimal import Decimal
def back(x):
    if "$d" in x: return Decimal(x["$d"])
    if "$t" in x: return date.fromisoformat(x["$t"])
    return x
def tidy(x):
    return f"{x:.2f}".rstrip("0").rstrip(".")
def out(x):
    if isinstance(x, dict): return {str(key): out(value) for key, value in x.items()}
    if isinstance(x, (list, tuple, set)): return [out(value) for value in x]
    if isinstance(x, (Decimal, float)): return tidy(x)
    if isinstance(x, str) and re.fullmatch(r"-?\d+\.\d{3,}", x): return tidy(Decimal(x))
    if isinstance(x, date): return f"{x.day} {x:%b %Y}"
    return x if x is None or isinstance(x, (str, int, bool)) else str(x)
def only_time(name, *others):  # strftime needs this inside Python. The code cannot call it, because check_code refuses "__" and imports.
    if name == "time": return time
    raise ImportError("nothing can be imported")
sent = json.loads(sys.stdin.read(), object_hook=back)
allowed = [abs, all, any, bool, dict, enumerate, filter, float, int, isinstance, len, list, map, max, min, range, reversed, round, set, sorted, str, sum, tuple, zip]
names = {"__builtins__": {**{one.__name__: one for one in allowed}, "__import__": only_time}, "Decimal": Decimal, "date": date, "timedelta": timedelta, "today": sent["today"],
         "rupees": lambda x: ("-" if x < 0 else "") + "₹" + tidy(abs(x)), "grams": lambda x: tidy(x) + " g"}
try:
    exec(sent["code"], names)
    print(json.dumps({"result": out(names["answer"](sent["data"]))}, ensure_ascii=False))
except Exception as error:
    line = error.__traceback__.tb_next.tb_lineno if error.__traceback__.tb_next else 0
    print(json.dumps({"error": f"{type(error).__name__}: {error} (line {line})"}, ensure_ascii=False))
'''


def is_ready(node: ast.AST) -> bool:
    """An import of something that the code has already."""
    return isinstance(node, ast.ImportFrom) and all(one.name in READY.get(node.module, ()) and not one.asname for one in node.names)


def check_code(code: str) -> str:
    """Gives back the code without the imports that it does not need, or raises a ToolError."""
    if len(code) > MOST_CODE:
        raise ToolError("The code is too long. Make it shorter.")
    try:
        tree = ast.parse(code)
    except (SyntaxError, ValueError, RecursionError, MemoryError) as error:
        raise ToolError(f"This is not valid Python: {error}")
    for block in ast.walk(tree):
        if isinstance(block, (ast.Module, ast.FunctionDef)):
            block.body = [node for node in block.body if not is_ready(node)] or [ast.Pass()]
    for node in ast.walk(tree):
        if isinstance(node, (ast.Import, ast.ImportFrom)) or isinstance(node, ast.Name) and node.id == "__import__":
            raise ToolError("Nothing can be imported. date, timedelta and Decimal are ready, so write only date(2026, 11, 5) or Decimal(0).")
    for node in ast.walk(tree):
        if not isinstance(node, NODES):
            raise ToolError(f"{type(node).__name__} is not allowed. Use only plain functions, loops, if and comprehensions.")
        if isinstance(node, ast.Attribute) and node.attr not in METHODS:
            raise ToolError(f".{node.attr} is not allowed.")
        name = node.id if isinstance(node, ast.Name) else node.name if isinstance(node, ast.FunctionDef) else node.arg if isinstance(node, ast.arg) else ""
        if "__" in name:
            raise ToolError(f"{name} is not allowed.")
        if isinstance(node, ast.FunctionDef) and node.decorator_list:
            raise ToolError("Decorators are not allowed.")
    if not any(isinstance(node, ast.FunctionDef) and node.name == "answer" for node in tree.body):
        raise ToolError("Write a function: def answer(data).")
    return ast.unparse(ast.fix_missing_locations(tree))


def pack(value):
    if isinstance(value, dict):
        return {key: pack(one) for key, one in value.items()}
    if isinstance(value, list):
        return [pack(one) for one in value]
    if isinstance(value, (Decimal, float)):
        return {"$d": str(value)}
    return {"$t": value.isoformat()} if isinstance(value, date) else value


def start(code: str, data: dict) -> str:
    keep = {name: os.environ[name] for name in ("SYSTEMROOT",) if name in os.environ}  # Windows needs this one
    try:
        done = subprocess.run(
            [sys.executable, "-I", "-X", "utf8", "-c", CHILD], input=json.dumps({"code": code, "data": pack(data), "today": pack(datetime.now(INDIA_TIME).date())}, ensure_ascii=False),
            capture_output=True, encoding="utf-8", timeout=SECONDS, env=keep, cwd=tempfile.gettempdir(),
        )
    except subprocess.TimeoutExpired:
        raise ToolError(f"The code took more than {SECONDS} seconds. Make it simpler.")
    return done.stdout


async def run_code(code: str, data: dict, longest: int = MOST_RESULT) -> dict:
    """Gives back the dict that answer(data) returned, or raises a ToolError that the model can read."""
    text = await asyncio.to_thread(start, check_code(code), data)
    if not text:
        raise ToolError("The code stopped without a result.")
    if len(text) > longest:
        raise ToolError("The result is too long. Return only what answers the question, such as a total, an average or the top 10.")
    done = json.loads(text)
    if "error" in done:
        raise ToolError(done["error"])
    if not isinstance(done["result"], dict) or not done["result"]:
        raise ToolError("answer(data) must return a dict with at least one value.")
    return done["result"]
