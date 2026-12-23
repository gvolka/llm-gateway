"""Cost estimates from prices.json: model -> dollars per million tokens [in, out]."""
import json
import re

from .config import ROOT
from .providers import ProviderError

PATH = ROOT / "prices.json"


def load():
    try:
        table = json.loads(PATH.read_text(encoding="utf-8"))
        return {model: (float(into), float(out)) for model, (into, out) in table.items()}
    except (OSError, ValueError, TypeError, AttributeError) as e:
        raise ProviderError("prices.json is missing or not valid") from e


def cost(table, model, tokens_in, tokens_out):
    """Dollars for one request, or None if the model has no price."""
    # Providers may report a dated name, like gpt-6.2-sol-2026-11-02
    price = table.get(model) or table.get(re.sub(r"-\d{4}-?\d{2}-?\d{2}$", "", model))
    if not price:
        return None
    return (tokens_in * price[0] + tokens_out * price[1]) / 1_000_000
