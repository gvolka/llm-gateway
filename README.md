# llmgate

A small LLM gateway for the command line. Send a prompt, and if one provider fails, the next one is tried.

```
> llmgate ask "why is the sky blue?"
[anthropic failed: HTTP 529]
Sunlight scatters off air molecules, and blue light scatters the most...
[openai · gpt-6.2-sol]
```

## Setup

Needs Python 3.11 or newer. In Command Prompt:

```bat
python -m venv .venv
.venv\Scripts\pip install -r requirements.txt
copy .env.example .env
```

Open `.env` and replace `your-key-here` for at least one provider:

| Provider | Setting | Get a key |
|---|---|---|
| Anthropic | `ANTHROPIC_API_KEY` | https://platform.claude.com |
| OpenAI | `OPENAI_API_KEY` | https://platform.openai.com |
| OpenRouter | `OPENROUTER_API_KEY` | https://openrouter.ai/keys |

Any provider still on the placeholder is skipped. `.env` is in `.gitignore`, so your keys stay out of git.

## Commands

| Command | What it does |
|---|---|
| `llmgate ask "question"` | Ask one question |
| `type notes.txt \| llmgate ask "summarise this"` | Ask about piped text |
| `llmgate chat` | Talk back and forth (`/reset` starts over, `/exit` quits) |
| `llmgate providers` | Show the fallback order and which keys are set |
| `llmgate stats` | Show requests, failures, speed and tokens per provider |

`ask` and `chat` also take `-p` to pick one provider and `-m` to pick its model:

```bat
llmgate ask "hello" -p openai -m gpt-6.2-sol
```

In PowerShell, run it as `.\llmgate`. On macOS or Linux, use `python -m llmgate` with the virtual environment's Python.

## How fallbacks work

1. Providers are tried in order: Anthropic, OpenAI, OpenRouter.
2. Temporary errors (rate limits, server errors, timeouts) are retried once on the same provider.
3. If it still fails, or the error isn't temporary (such as a bad key), the next provider is tried.

There are two exceptions:

- With `-p`, only that provider is used.
- If a model refuses a request, the refusal is shown and no other provider is tried. For Claude, Anthropic's API may first retry on another Claude model.

In `chat`, a fallback sends the whole conversation so far to the next provider.

## Settings

All optional, in `.env`:

| Setting | Default | Meaning |
|---|---|---|
| `LLMGATE_ORDER` | `anthropic,openai,openrouter` | Which providers to use, in order |
| `LLMGATE_RETRIES` | `1` | Retries per provider on temporary errors |
| `LLMGATE_TIMEOUT` | `120` | Seconds to wait for a reply |
| `ANTHROPIC_MODEL` | `claude-opus-5-6` | Default Anthropic model |
| `OPENAI_MODEL` | `gpt-6.2-sol` | Default OpenAI model |
| `OPENROUTER_MODEL` | `google/gemini-4-neon` | Default OpenRouter model |

## Request log

Each request adds a line to `logs/requests.jsonl` with the time, provider, model, duration, token counts and any error. Prompts and replies are never logged. The file stays on your machine and is ignored by git.

## Tests

```bat
.venv\Scripts\python -m unittest
```

The tests use a fake local server, so they need no keys and cost nothing.
