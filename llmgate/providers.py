import anthropic

from . import config

MODEL = "claude-opus-5-6"
MAX_TOKENS = 16000


class ProviderError(Exception):
    """The provider could not answer."""


def ask_anthropic(messages, model=MODEL):
    key = config.api_key("ANTHROPIC_API_KEY")
    if not key:
        raise ProviderError("ANTHROPIC_API_KEY is not set, add it to .env")
    try:
        response = anthropic.Anthropic(api_key=key).messages.create(
            model=model, max_tokens=MAX_TOKENS, messages=messages
        )
    except anthropic.APIStatusError as e:
        raise ProviderError(f"HTTP {e.status_code}") from e
    except anthropic.APIError as e:
        raise ProviderError(type(e).__name__) from e
    return "".join(b.text for b in response.content if b.type == "text")
