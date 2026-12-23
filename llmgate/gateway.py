import os
import sys
import time

from . import log
from .providers import PROVIDERS, Declined, ProviderError


def order():
    names = [n.strip().lower() for n in os.environ.get("LLMGATE_ORDER", "").split(",") if n.strip()]
    unknown = [n for n in names if n not in PROVIDERS]
    if unknown:
        raise ProviderError(f"unknown provider in LLMGATE_ORDER: {', '.join(unknown)}")
    return [PROVIDERS[n] for n in dict.fromkeys(names)] or list(PROVIDERS.values())


def attempt(provider, messages, model=None):
    """Ask one provider and log how it went."""
    start = time.monotonic()
    result = {"ok": False}
    try:
        reply = provider.ask(messages, model)
        result = {"ok": True, "tokens_in": reply.input_tokens, "tokens_out": reply.output_tokens}
        return reply
    except (ProviderError, Declined) as e:
        result["error"] = str(e)
        raise
    finally:
        ms = round((time.monotonic() - start) * 1000)
        log.write(provider=provider.name, model=model or provider.model, ms=ms, **result)


def send(messages, provider=None, model=None):
    """Try each provider in order and return the first reply.

    Naming a provider turns fallbacks off. A refusal (Declined) is an answer,
    not an outage, so it is not passed on to the next provider.
    """
    if provider:
        return attempt(PROVIDERS[provider], messages, model)

    ready = [p for p in order() if p.key]
    if not ready:
        raise ProviderError("no API keys set, add at least one to .env")
    for p in ready:
        try:
            return attempt(p, messages)
        except ProviderError as e:
            print(f"[{p.name} failed: {e}]", file=sys.stderr)
    raise ProviderError("every provider failed")
