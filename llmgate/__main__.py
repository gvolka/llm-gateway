import argparse
import sys

from . import config
from .providers import ProviderError, ask_anthropic


def cmd_ask(args):
    print(ask_anthropic([{"role": "user", "content": args.prompt}]))


def build_parser():
    parser = argparse.ArgumentParser(prog="llmgate", description="A small LLM gateway for the command line.")
    commands = parser.add_subparsers(dest="command", required=True)

    ask = commands.add_parser("ask", help="ask one question")
    ask.add_argument("prompt")
    ask.set_defaults(run=cmd_ask)
    return parser


def main():
    args = build_parser().parse_args()
    config.load()
    try:
        args.run(args)
    except ProviderError as e:
        print(f"error: {e}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
