import os
import sys
import time

from . import log, state
from .providers import PROVIDERS, Declined, ProviderError


def order():
    names = [n.strip().lower() for n in os.environ.get("LLMGATE_ORDER", "").split(",") if n.strip()]
    unknown = [n for n in names if n not in PROVIDERS]
    if unknown:
        raise ProviderError(f"unknown provider in LLMGATE_ORDER: {', '.join(unknown)}")
    return [PROVIDERS[n] for n in dict.fromkeys(names)] or list(PROVIDERS.values())


def targets(provider=None, model=None):
    """List the (provider, model) pairs to try, in order."""
    if provider:
        p = PROVIDERS[provider]
        return [(p, model or p.model)]
    return [(p, p.model) for p in order()]


def attempt(provider, messages, model):
    """Ask one provider and log how it went."""
    start = time.monotonic()
    result = {"ok": False}
    try:
        reply = provider.ask(messages, model)
        # The model that really answered, which decides the price
        result = {"ok": True, "model": reply.model, "tokens_in": reply.input_tokens, "tokens_out": reply.output_tokens}
        return reply
    except (ProviderError, Declined) as e:
        result["error"] = str(e)
        raise
    finally:
        ms = round((time.monotonic() - start) * 1000)
        log.write(**{"provider": provider.name, "model": model, "ms": ms, **result})


def send(messages, provider=None, model=None, use_cache=False):
    """Try each provider in order and return the first reply.

    Naming a provider turns fallbacks off. A refusal (Declined) is an answer,
    not an outage, so it is not passed on to the next provider.
    """
    chosen = targets(provider, model)
    key = state.cache_key(messages, chosen) if use_cache else None
    if key and (saved := state.cache_get(key)):
        log.write(provider=saved.provider, model=saved.model, ok=True, cached=True)
        return saved

    if provider:
        state.check_rate()
        reply = attempt(chosen[0][0], messages, chosen[0][1])
    else:
        reply = first_reply(chosen, messages)
    if key:
        state.cache_put(key, reply)
    return reply


def first_reply(chosen, messages):
    ready = [(p, model) for p, model in chosen if p.key]
    if not ready:
        raise ProviderError("no API keys set, add at least one to .env")
    state.check_rate()
    for p, model in ready:
        try:
            return attempt(p, messages, model)
        except ProviderError as e:
            print(f"[{p.name} failed: {e}]", file=sys.stderr)
    raise ProviderError("every provider failed")
