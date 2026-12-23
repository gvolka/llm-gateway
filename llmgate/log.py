"""Local request log. Prompts and replies are never written to it."""
import json
from collections import defaultdict
from datetime import datetime

from .config import ROOT

PATH = ROOT / "logs" / "requests.jsonl"


def write(**entry):
    entry = {"time": datetime.now().isoformat(timespec="seconds"), **entry}
    try:
        PATH.parent.mkdir(exist_ok=True)
        with PATH.open("a", encoding="utf-8") as f:
            f.write(json.dumps(entry) + "\n")
    except OSError:
        pass  # a log problem should not lose the reply


def summary():
    totals = defaultdict(lambda: {"ok": 0, "failed": 0, "cached": 0, "ms": 0, "tokens_in": 0, "tokens_out": 0})
    if not PATH.exists():
        return {}
    for line in PATH.read_text(encoding="utf-8").splitlines():
        try:
            entry = json.loads(line)
            row = totals[entry["provider"]]
            kind = "cached" if entry.get("cached") else "ok" if entry["ok"] else "failed"
            row[kind] += 1
        except (ValueError, KeyError, TypeError):
            continue  # skip half-written lines
        if kind == "ok":
            for field in ("ms", "tokens_in", "tokens_out"):
                row[field] += entry.get(field, 0)
    return dict(totals)
