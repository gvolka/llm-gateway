"""Small local database for what has to last between runs."""
import hashlib
import json
import sqlite3
import time
from contextlib import contextmanager
from dataclasses import asdict

from .config import ROOT, number
from .providers import Reply

PATH = ROOT / "data" / "state.db"
TABLES = ("CREATE TABLE IF NOT EXISTS cache (key TEXT PRIMARY KEY, saved REAL, reply TEXT)",)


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
