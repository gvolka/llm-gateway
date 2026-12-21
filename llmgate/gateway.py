import os
import sys

from .providers import PROVIDERS, ProviderError


def order():
    names = [n.strip().lower() for n in os.environ.get("LLMGATE_ORDER", "").split(",") if n.strip()]
    unknown = [n for n in names if n not in PROVIDERS]
    if unknown:
        raise ProviderError(f"unknown provider in LLMGATE_ORDER: {', '.join(unknown)}")
    return [PROVIDERS[n] for n in dict.fromkeys(names)] or list(PROVIDERS.values())


def send(messages, provider=None, model=None):
    """Try each provider in order and return the first reply.

    Naming a provider turns fallbacks off. A refusal (Declined) is an answer,
    not an outage, so it is not passed on to the next provider.
    """
    if provider:
        return PROVIDERS[provider].ask(messages, model)

    ready = [p for p in order() if p.key]
    if not ready:
        raise ProviderError("no API keys set, add at least one to .env")
    for p in ready:
        try:
            return p.ask(messages)
        except ProviderError as e:
            print(f"[{p.name} failed: {e}]", file=sys.stderr)
    raise ProviderError("every provider failed")
