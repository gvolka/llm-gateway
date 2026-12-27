import argparse
import sys

from . import config, gateway, log
from .providers import PROVIDERS, Declined, ProviderError


def show(reply):
    print(reply.text, flush=True)
    note = " · cut off at the length limit" if reply.truncated else " · cached" if reply.cached else ""
    print(f"[{reply.provider} · {reply.model}{note}]", file=sys.stderr)


def cmd_ask(args):
    parts = [args.prompt or ""]
    if not sys.stdin.isatty():
        parts.append(sys.stdin.read())
    prompt = "\n\n".join(p.strip() for p in parts if p.strip())
    if not prompt:
        raise ProviderError("nothing to ask, pass a prompt or pipe some text in")
    messages = [{"role": "user", "content": prompt}]
    show(gateway.send(messages, args.provider, args.model, args.route, use_cache=not args.no_cache))


def cmd_chat(args):
    print("Type a message. /reset starts over, /exit quits.")
    history = []
    start = gateway.next_start()  # one provider per chat, so it doesn't change mid-conversation
    while True:
        try:
            text = input("> ").strip()
        except (EOFError, KeyboardInterrupt):
            print()
            return
        if text == "/exit":
            return
        if text == "/reset":
            history = []
            print("Started over.")
            continue
        if not text:
            continue
        turn = history + [{"role": "user", "content": text}]
        try:
            reply = gateway.send(turn, args.provider, args.model, args.route, start=start)
        except (ProviderError, Declined) as e:
            # Keep the session alive, and leave the failed message out of the history
            print(f"error: {e}", file=sys.stderr)
            continue
        history = turn + [{"role": "assistant", "content": reply.text}]
        show(reply)


def cmd_providers(args):
    for number, p in enumerate(gateway.order(), 1):
        status = "ready" if p.key else f"no key ({p.key_name})"
        print(f"{number}. {p.name:<11} {p.model:<24} {status}")
    print("\nRoutes:")
    for name, models in gateway.routes().items():
        print(f"  {name:<8} {models}")


def dollars(amount):
    return f"${amount:.4f}"


def cmd_stats(args):
    rows = log.summary()
    if not rows:
        print("No requests logged yet.")
        return
    print(f"{'provider':<11} {'ok':>5} {'failed':>7} {'cached':>7} {'avg ms':>7} {'tokens in':>10} {'tokens out':>11} {'est. cost':>10}")
    for name, r in rows.items():
        average = round(r["ms"] / r["ok"]) if r["ok"] else "-"
        print(f"{name:<11} {r['ok']:>5} {r['failed']:>7} {r['cached']:>7} {average:>7} {r['tokens_in']:>10} {r['tokens_out']:>11} {dollars(r['cost']):>10}")
    print(f"\nEstimated total: {dollars(sum(r['cost'] for r in rows.values()))}")
    unpriced = sorted(set().union(*(r["unpriced"] for r in rows.values())))
    if unpriced:
        print(f"Not counted, add a price to prices.json: {', '.join(unpriced)}")


def build_parser():
    parser = argparse.ArgumentParser(prog="llmgate", description="A small LLM gateway for the command line.")
    commands = parser.add_subparsers(dest="command", required=True)

    ask = commands.add_parser("ask", help="ask one question")
    ask.add_argument("prompt", nargs="?", help="the question, piped text is added after it")
    ask.add_argument("--no-cache", action="store_true", help="always ask again, and don't save the reply")
    ask.set_defaults(run=cmd_ask)

    chat = commands.add_parser("chat", help="talk back and forth")
    chat.set_defaults(run=cmd_chat)

    for command in (ask, chat):
        command.add_argument("-p", "--provider", choices=PROVIDERS, help="use only this provider, no fallbacks")
        command.add_argument("-m", "--model", help="model name (needs --provider)")
        command.add_argument("-r", "--route", help="named list of models, such as cheap or smart")

    providers = commands.add_parser("providers", help="show the fallback order, keys and routes")
    providers.set_defaults(run=cmd_providers)

    stats = commands.add_parser("stats", help="summarise the local request log")
    stats.set_defaults(run=cmd_stats)
    return parser


def main():
    # Windows consoles often default to a codepage that can't print every reply
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(encoding="utf-8", errors="replace")
    if not sys.stdin.isatty():
        sys.stdin.reconfigure(encoding="utf-8-sig", errors="replace")
    parser = build_parser()
    args = parser.parse_args()
    if getattr(args, "model", None) and not args.provider:
        parser.error("--model needs --provider, since model names differ per provider")
    if getattr(args, "route", None) and args.provider:
        parser.error("use either --route or --provider, not both")
    config.load()
    try:
        args.run(args)
    except (ProviderError, Declined) as e:
        print(f"error: {e}", file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        return 130
    return 0


if __name__ == "__main__":
    sys.exit(main())
