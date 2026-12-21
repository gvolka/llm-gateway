import argparse
import sys

from . import config, gateway
from .providers import PROVIDERS, Declined, ProviderError


def cmd_ask(args):
    reply = gateway.send([{"role": "user", "content": args.prompt}], args.provider, args.model)
    print(reply.text)
    print(f"[{reply.provider} · {reply.model}]", file=sys.stderr)


def cmd_providers(args):
    for number, p in enumerate(gateway.order(), 1):
        status = "ready" if p.key else f"no key ({p.key_name})"
        print(f"{number}. {p.name:<11} {p.model:<24} {status}")


def build_parser():
    parser = argparse.ArgumentParser(prog="llmgate", description="A small LLM gateway for the command line.")
    commands = parser.add_subparsers(dest="command", required=True)

    ask = commands.add_parser("ask", help="ask one question")
    ask.add_argument("prompt")
    ask.add_argument("-p", "--provider", choices=PROVIDERS, help="use only this provider, no fallbacks")
    ask.add_argument("-m", "--model", help="model name (needs --provider)")
    ask.set_defaults(run=cmd_ask)

    providers = commands.add_parser("providers", help="show the fallback order and which keys are set")
    providers.set_defaults(run=cmd_providers)
    return parser


def main():
    # Windows consoles often default to a codepage that can't print every reply
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(encoding="utf-8", errors="replace")
    parser = build_parser()
    args = parser.parse_args()
    if getattr(args, "model", None) and not args.provider:
        parser.error("--model needs --provider, since model names differ per provider")
    config.load()
    try:
        args.run(args)
    except (ProviderError, Declined) as e:
        print(f"error: {e}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
