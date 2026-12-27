import os
from collections.abc import Callable
from dataclasses import dataclass

import anthropic
import openai

from . import config

MAX_TOKENS = 16000


class ProviderError(Exception):
    """The provider could not answer."""


class Declined(Exception):
    """The model answered, but refused the request."""


@dataclass
class Reply:
    text: str
    provider: str
    model: str
    input_tokens: int = 0
    output_tokens: int = 0
    truncated: bool = False
    cached: bool = False


@dataclass(frozen=True)
class Provider:
    name: str
    default_model: str
    call: Callable
    base_url: str | None = None
    limit_param: str = "max_tokens"

    @property
    def key_name(self):
        return f"{self.name.upper()}_API_KEY"

    @property
    def key(self):
        return config.api_key(self.key_name)

    @property
    def model(self):
        return os.environ.get(f"{self.name.upper()}_MODEL") or self.default_model

    def ask(self, messages, model=None):
        if not self.key:
            raise ProviderError(f"{self.key_name} is not set, add it to .env")
        try:
            reply = self.call(self, messages, model or self.model)
        except (anthropic.APIStatusError, openai.APIStatusError) as e:
            raise ProviderError(f"HTTP {e.status_code}") from e
        except (anthropic.APIError, openai.APIError) as e:
            raise ProviderError(type(e).__name__) from e
        if not reply.text:
            raise ProviderError("empty reply")
        return reply


def call_anthropic(provider, messages, model):
    client = anthropic.Anthropic(api_key=provider.key, **config.client_options())
    options = {}
    if "haiku" not in model:
        # If the model declines, the API itself may retry on another Claude model.
        # Haiku has no such fallback.
        options = {"betas": ["server-side-fallback-2026-07-01"], "fallbacks": "default"}
    response = client.beta.messages.create(
        model=model, max_tokens=MAX_TOKENS, messages=messages, **options
    )
    if response.stop_reason == "refusal":
        raise Declined(f"{provider.name} declined this request")
    return Reply(
        text="".join(b.text for b in response.content if b.type == "text"),
        provider=provider.name,
        model=response.model,
        input_tokens=response.usage.input_tokens,
        output_tokens=response.usage.output_tokens,
        truncated=response.stop_reason == "max_tokens",
    )


def call_openai(provider, messages, model):
    """Works for OpenAI and anything that speaks the same API."""
    client = openai.OpenAI(api_key=provider.key, base_url=provider.base_url, **config.client_options())
    response = client.chat.completions.create(
        model=model, messages=messages, **{provider.limit_param: MAX_TOKENS}
    )
    if not response.choices:
        raise ProviderError("empty reply")
    choice = response.choices[0]
    if choice.finish_reason == "content_filter" or getattr(choice.message, "refusal", None):
        raise Declined(f"{provider.name} declined this request")
    return Reply(
        text=choice.message.content or "",
        provider=provider.name,
        model=response.model,
        input_tokens=response.usage.prompt_tokens if response.usage else 0,
        output_tokens=response.usage.completion_tokens if response.usage else 0,
        truncated=choice.finish_reason == "length",
    )


PROVIDERS = {
    p.name: p
    for p in (
        Provider("anthropic", "claude-opus-5-6", call_anthropic),
        Provider("openai", "gpt-6.2-sol", call_openai, limit_param="max_completion_tokens"),
        Provider("openrouter", "google/gemini-4-neon", call_openai, base_url="https://openrouter.ai/api/v1"),
    )
}
