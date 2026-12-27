"""Small local database for what has to last between runs."""
import hashlib
import json
import sqlite3
import time
from contextlib import contextmanager
from dataclasses import asdict

from .config import ROOT, number
from .providers import ProviderError, Reply

PATH = ROOT / "data" / "state.db"
TABLES = (
    "CREATE TABLE IF NOT EXISTS cache (key TEXT PRIMARY KEY, saved REAL, reply TEXT)",
    "CREATE TABLE IF NOT EXISTS requests (time REAL)",
    "CREATE TABLE IF NOT EXISTS turns (id INTEGER PRIMARY KEY, count INTEGER)",
)


@contextmanager
def database():
    PATH.parent.mkdir(exist_ok=True)
    db = sqlite3.connect(PATH, timeout=5, isolation_level=None)
    try:
        db.execute("BEGIN IMMEDIATE")  # one llmgate at a time
        for table in TABLES:
            db.execute(table)
        yield db
        db.execute("COMMIT")
    finally:
        db.close()


def cache_key(messages, targets):
    """Same messages to the same models, in any order, share a key."""
    names = sorted(f"{provider.name}:{model}" for provider, model in targets)
    return hashlib.sha256(json.dumps([messages, names]).encode()).hexdigest()


def cache_get(key):
    hours = number("LLMGATE_CACHE_HOURS", 24)
    try:
        with database() as db:
            db.execute("DELETE FROM cache WHERE saved <= ?", (time.time() - hours * 3600,))
            row = db.execute("SELECT reply FROM cache WHERE key = ?", (key,)).fetchone()
        return Reply(**{**json.loads(row[0]), "cached": True}) if row else None
    except (OSError, sqlite3.Error, ValueError, TypeError):
        return None  # a broken cache only means asking again


def cache_put(key, reply):
    if reply.truncated or not number("LLMGATE_CACHE_HOURS", 24):
        return
    try:
        with database() as db:
            db.execute("REPLACE INTO cache VALUES (?, ?, ?)", (key, time.time(), json.dumps(asdict(reply))))
    except (OSError, sqlite3.Error):
        pass


def check_rate():
    """Count this request, or refuse it if the last minute is already full."""
    limit = number("LLMGATE_MAX_PER_MINUTE", 30)
    if not limit:
        return
    try:
        with database() as db:
            now = time.time()  # read inside the lock, so no other run can be ahead of it
            db.execute("DELETE FROM requests WHERE time <= ? OR time > ?", (now - 60, now))
            recent = [t for (t,) in db.execute("SELECT time FROM requests ORDER BY time")]
            if len(recent) >= limit:
                wait = int(recent[-limit] + 60 - now) + 1
                raise ProviderError(f"limit of {limit} requests a minute reached, try again in {wait}s")
            db.execute("INSERT INTO requests VALUES (?)", (now,))
    except (OSError, sqlite3.Error) as e:
        raise ProviderError(f"can't check the rate limit in {PATH}: {e}") from e


def next_turn():
    """Count up by one each call, starting at 0."""
    try:
        with database() as db:
            db.execute("INSERT OR IGNORE INTO turns VALUES (1, 0)")
            count = db.execute("SELECT count FROM turns").fetchone()[0]
            db.execute("UPDATE turns SET count = count + 1")
        return count
    except (OSError, sqlite3.Error):
        return 0  # fall back to the normal order
