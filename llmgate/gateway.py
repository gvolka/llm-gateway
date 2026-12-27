import os
import sys
import time

from . import config, log, state
from .providers import PROVIDERS, Declined, ProviderError


ROUTE_PREFIX = "LLMGATE_ROUTE_"
ROUTES = {
    "cheap": "anthropic:claude-haiku-5-5,openai:gpt-6-luna,openrouter:google/gemini-4-hydrogen",
    "smart": "anthropic:claude-opus-5-6,openai:gpt-6.3-astra,openrouter:google/gemini-4-carbon",
}


def routes():
    """Built-in routes, plus any set or changed through LLMGATE_ROUTE_<NAME>."""
    custom = {k[len(ROUTE_PREFIX):].lower(): v for k, v in os.environ.items()
              if k.upper().startswith(ROUTE_PREFIX) and v.strip()}
    return {**ROUTES, **custom}


def route_targets(name):
    known = routes()
    if name.lower() not in known:
        raise ProviderError(f"unknown route {name}, use one of: {', '.join(known)}")
    result = []
    for item in known[name.lower()].split(","):
        provider, _, model = item.strip().partition(":")
        if provider not in PROVIDERS or not model:
            raise ProviderError(f"route {name}: '{item.strip()}' should look like openai:model-name")
        result.append((PROVIDERS[provider], model))
    return result


def order():
    names = [n.strip().lower() for n in os.environ.get("LLMGATE_ORDER", "").split(",") if n.strip()]
    unknown = [n for n in names if n not in PROVIDERS]
    if unknown:
        raise ProviderError(f"unknown provider in LLMGATE_ORDER: {', '.join(unknown)}")
    return [PROVIDERS[n] for n in dict.fromkeys(names)] or list(PROVIDERS.values())


def targets(provider=None, model=None, route=None):
    """List the (provider, model) pairs to try, in order."""
    if route:
        return route_targets(route)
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


def next_start():
    """Which ready provider goes first: always 0 unless balancing is on."""
    return state.next_turn() if config.number("LLMGATE_BALANCE", 0) else 0


def send(messages, provider=None, model=None, route=None, use_cache=False, start=None):
    """Try each provider in order and return the first reply.

    Naming a provider turns fallbacks off. A refusal (Declined) is an answer,
    not an outage, so it is not passed on to the next provider. Pass start to
    keep the same first provider across calls.
    """
    chosen = targets(provider, model, route)
    key = state.cache_key(messages, chosen) if use_cache else None
    if key and (saved := state.cache_get(key)):
        log.write(provider=saved.provider, model=saved.model, ok=True, cached=True)
        return saved

    if provider:
        state.check_rate()
        reply = attempt(chosen[0][0], messages, chosen[0][1])
    else:
        reply = first_reply(chosen, messages, start)
    if key:
        state.cache_put(key, reply)
    return reply


def first_reply(chosen, messages, start=None):
    ready = [(p, model) for p, model in chosen if p.key]
    if not ready:
        raise ProviderError("no API keys set, add at least one to .env")
    state.check_rate()
    first = (next_start() if start is None else start) % len(ready)
    for p, model in ready[first:] + ready[:first]:
        try:
            return attempt(p, messages, model)
        except ProviderError as e:
            print(f"[{p.name} failed: {e}]", file=sys.stderr)
    raise ProviderError("every provider failed")
