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


def number(name, default):
    """Read a whole number of 0 or more, falling back to the default."""
    value = os.environ.get(name, "").strip()
    return int(value) if value.isdecimal() else default


def client_options():
    # The SDKs only retry temporary errors (429, 5xx, timeouts), with backoff
    return {
        "max_retries": number("LLMGATE_RETRIES", 1),
        "timeout": number("LLMGATE_TIMEOUT", 120) or 120,
    }
