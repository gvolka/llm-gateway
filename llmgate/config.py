import os
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent
PLACEHOLDER = "your-key-here"


def load():
    # Real environment variables win over .env
    load_dotenv(ROOT / ".env")


def api_key(name):
    """Return the key, or None if it is missing or still the placeholder."""
    value = os.environ.get(name, "").strip()
    return None if value in ("", PLACEHOLDER) else value
