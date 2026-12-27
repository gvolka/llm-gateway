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
| `llmgate providers` | Show the fallback order, which keys are set, and the routes |
| `llmgate stats` | Show requests, failures, speed, tokens and estimated cost per provider |

`ask` and `chat` also take `-p` to pick one provider and `-m` to pick its model:

```bat
llmgate ask "hello" -p openai -m gpt-6.2-sol
```

Or use `-r` to pick a route, a named list of models:

```bat
llmgate ask "fix the spelling in this" -r cheap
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

## Routes

| Route | Anthropic | OpenAI | OpenRouter |
|---|---|---|---|
| `cheap` | `claude-haiku-5-5` | `gpt-6-luna` | `google/gemini-4-hydrogen` |
| `smart` | `claude-opus-5-6` | `gpt-6.3-astra` | `google/gemini-4-carbon` |

A route has fallbacks too, tried left to right. You choose the route; llmgate doesn't guess one from your prompt.

Change a route or add your own in `.env`. This one is used with `-r code`:

```
LLMGATE_ROUTE_CODE=openai:gpt-6.2-sol,anthropic:claude-opus-5-6
```

## Cache

If you `ask` exactly the same thing within 24 hours, you get the saved reply, marked `cached`, at no cost. Add `--no-cache` to ask again without reading or saving a reply. `chat` never uses the cache.

Saved replies are stored unencrypted in `data/state.db` on your machine. Delete the `data` folder to clear them.

## Cost

`llmgate stats` estimates cost from the token counts and the prices in `prices.json`, in dollars per million tokens (input, output). Prices change, so check them against your provider and edit the file when needed. Models without a price are listed separately, not counted as free.

The estimate leaves out failed requests and special rates, such as higher prices for very long prompts. Your provider's bill is the real number.

## Rate limit

At most 30 requests are sent in any 60 seconds, across all windows. After that you get an error saying how long to wait. Cached replies don't count, and a request that falls back or retries counts once.

## Load balancing

Set `LLMGATE_BALANCE=1` to take turns on which provider goes first. The others are still used as fallbacks. A `chat` keeps the same first provider throughout.

## Settings

All optional, in `.env`:

| Setting | Default | Meaning |
|---|---|---|
| `LLMGATE_ORDER` | `anthropic,openai,openrouter` | Which providers to use, in order |
| `LLMGATE_RETRIES` | `1` | Retries per provider on temporary errors |
| `LLMGATE_TIMEOUT` | `120` | Seconds to wait for a reply |
| `LLMGATE_CACHE_HOURS` | `24` | How long to keep replies, `0` turns the cache off |
| `LLMGATE_MAX_PER_MINUTE` | `30` | Most requests in 60 seconds, `0` means no limit |
| `LLMGATE_BALANCE` | `0` | `1` takes turns on which provider goes first |
| `LLMGATE_ROUTE_<NAME>` | | Change or add a route |
| `ANTHROPIC_MODEL` | `claude-opus-5-6` | Default Anthropic model |
| `OPENAI_MODEL` | `gpt-6.2-sol` | Default OpenAI model |
| `OPENROUTER_MODEL` | `google/gemini-4-neon` | Default OpenRouter model |

## Request log

Each request adds a line to `logs/requests.jsonl` with the time, provider, model, duration, token counts and any error. Prompts and replies are never written to this log. The file stays on your machine and is ignored by git.

## Tests

```bat
.venv\Scripts\python -m unittest
```

The tests use a fake local server, so they need no keys and cost nothing.
