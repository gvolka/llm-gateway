"""Runs the gateway against a fake local server, so no keys or network needed."""
import contextlib
import io
import json
import os
import tempfile
import threading
import time
import unittest
from concurrent.futures import ThreadPoolExecutor
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from unittest import mock

from llmgate import __main__ as cli
from llmgate import gateway, log, prices, state
from llmgate.providers import Declined, ProviderError


class FakeAPI(BaseHTTPRequestHandler):
    statuses = {}  # provider -> list of HTTP statuses to return, last one repeats
    stop_reason = "end_turn"
    calls = []

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        name = "anthropic" if "/messages" in self.path else "openai"
        FakeAPI.calls.append((name, body))
        queue = self.statuses.get(name, [200])
        status = queue.pop(0) if len(queue) > 1 else queue[0]
        if status != 200:
            reply = {"error": {"type": "error", "message": "fake failure"}}
        elif name == "anthropic":
            reply = {
                "id": "msg_1", "type": "message", "role": "assistant", "model": body["model"],
                "content": [{"type": "text", "text": "from anthropic"}],
                "stop_reason": self.stop_reason, "stop_sequence": None,
                "usage": {"input_tokens": 3, "output_tokens": 5},
            }
        else:
            reply = {
                "id": "c_1", "object": "chat.completion", "created": 0, "model": body["model"],
                "choices": [{"index": 0, "finish_reason": "stop",
                             "message": {"role": "assistant", "content": "from openai"}}],
                "usage": {"prompt_tokens": 3, "completion_tokens": 5, "total_tokens": 8},
            }
        data = json.dumps(reply).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def log_message(self, *args):
        pass


class GatewayCase(unittest.TestCase):
    def setUp(self):
        FakeAPI.statuses, FakeAPI.calls, FakeAPI.stop_reason = {}, [], "end_turn"
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        for module, name in ((log, "requests.jsonl"), (state, "state.db")):
            patch = mock.patch.object(module, "PATH", Path(folder.name) / name)
            patch.start()
            self.addCleanup(patch.stop)
        server = ThreadingHTTPServer(("127.0.0.1", 0), FakeAPI)
        threading.Thread(target=server.serve_forever, args=(0.01,), daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        url = f"http://127.0.0.1:{server.server_port}"
        self.setenv(
            ANTHROPIC_API_KEY="test", OPENAI_API_KEY="test", OPENROUTER_API_KEY="your-key-here",
            ANTHROPIC_BASE_URL=url, OPENAI_BASE_URL=f"{url}/v1", LLMGATE_ORDER="",
            LLMGATE_RETRIES="1", LLMGATE_TIMEOUT="5", LLMGATE_CACHE_HOURS="24",
            LLMGATE_MAX_PER_MINUTE="0", LLMGATE_BALANCE="0",
        )

    def setenv(self, **values):
        patch = mock.patch.dict(os.environ, values)
        patch.start()
        self.addCleanup(patch.stop)

    def send(self, **kwargs):
        with contextlib.redirect_stderr(io.StringIO()):
            return gateway.send([{"role": "user", "content": "hi"}], **kwargs)

    def called(self):
        return [name for name, _ in FakeAPI.calls]


class FallbackTests(GatewayCase):
    def test_first_provider_answers(self):
        self.assertEqual(self.send().text, "from anthropic")
        self.assertEqual(self.called(), ["anthropic"])

    def test_falls_back_when_first_fails(self):
        FakeAPI.statuses = {"anthropic": [401]}
        self.assertEqual(self.send().text, "from openai")

    def test_placeholder_key_is_skipped(self):
        self.setenv(ANTHROPIC_API_KEY="your-key-here")
        self.assertEqual(self.send().text, "from openai")
        self.assertEqual(self.called(), ["openai"])

    def test_order_can_be_changed(self):
        self.setenv(LLMGATE_ORDER="openai,anthropic")
        self.assertEqual(self.send().provider, "openai")

    def test_unknown_name_in_order(self):
        self.setenv(LLMGATE_ORDER="nope")
        with self.assertRaisesRegex(ProviderError, "nope"):
            self.send()

    def test_named_provider_does_not_fall_back(self):
        FakeAPI.statuses = {"anthropic": [401]}
        with self.assertRaises(ProviderError):
            self.send(provider="anthropic")
        self.assertEqual(self.called(), ["anthropic"])

    def test_refusal_does_not_fall_back(self):
        FakeAPI.stop_reason = "refusal"
        with self.assertRaises(Declined):
            self.send()
        self.assertEqual(self.called(), ["anthropic"])

    def test_all_fail(self):
        FakeAPI.statuses = {"anthropic": [401], "openai": [401]}
        with self.assertRaisesRegex(ProviderError, "every provider failed"):
            self.send()

    def test_temporary_error_is_retried(self):
        FakeAPI.statuses = {"anthropic": [503, 200]}
        self.assertEqual(self.send().text, "from anthropic")
        self.assertEqual(self.called(), ["anthropic", "anthropic"])

    def test_falls_back_after_retries_run_out(self):
        FakeAPI.statuses = {"anthropic": [429]}
        self.assertEqual(self.send().text, "from openai")
        self.assertEqual(self.called(), ["anthropic", "anthropic", "openai"])

    def test_bad_key_is_not_retried(self):
        FakeAPI.statuses = {"anthropic": [401]}
        self.send()
        self.assertEqual(self.called(), ["anthropic", "openai"])

    def test_no_keys(self):
        self.setenv(ANTHROPIC_API_KEY="", OPENAI_API_KEY="")
        with self.assertRaisesRegex(ProviderError, "no API keys"):
            self.send()


class ChatTests(GatewayCase):
    def chat(self, *lines):
        args = mock.Mock(provider=None, model=None, route=None)
        with mock.patch("builtins.input", side_effect=[*lines, EOFError]), \
                contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            cli.cmd_chat(args)
        return [[m["content"] for m in body["messages"]] for _, body in FakeAPI.calls]

    def test_remembers_the_conversation(self):
        self.assertEqual(self.chat("one", "two"), [["one"], ["one", "from anthropic", "two"]])

    def test_reset_forgets(self):
        self.assertEqual(self.chat("one", "/reset", "two"), [["one"], ["two"]])

    def test_failed_message_is_left_out(self):
        self.setenv(LLMGATE_ORDER="anthropic")
        FakeAPI.statuses = {"anthropic": [401, 200]}
        self.assertEqual(self.chat("one", "two"), [["one"], ["two"]])


class LogTests(GatewayCase):
    def test_counts_successes_and_failures(self):
        FakeAPI.statuses = {"anthropic": [401]}
        self.send()
        rows = log.summary()
        self.assertEqual((rows["anthropic"]["ok"], rows["anthropic"]["failed"]), (0, 1))
        self.assertEqual((rows["openai"]["ok"], rows["openai"]["tokens_out"]), (1, 5))

    def test_prompt_and_reply_are_not_logged(self):
        with contextlib.redirect_stderr(io.StringIO()):
            gateway.send([{"role": "user", "content": "my secret prompt"}])
        text = log.PATH.read_text(encoding="utf-8")
        self.assertNotIn("secret", text)
        self.assertNotIn("from anthropic", text)


class CacheTests(GatewayCase):
    def test_repeat_is_not_sent_again(self):
        self.assertFalse(self.send(use_cache=True).cached)
        again = self.send(use_cache=True)
        self.assertEqual((again.text, again.cached), ("from anthropic", True))
        self.assertEqual(self.called(), ["anthropic"])
        row = log.summary()["anthropic"]
        self.assertEqual((row["ok"], row["cached"], row["tokens_out"]), (1, 1, 5))

    def test_other_model_is_not_shared(self):
        self.send(use_cache=True, provider="anthropic")
        self.send(use_cache=True, provider="anthropic", model="other")
        self.assertEqual(len(self.called()), 2)

    def test_expired_reply_is_asked_again(self):
        self.send(use_cache=True)
        with mock.patch("llmgate.state.time.time", return_value=time.time() + 25 * 3600):
            self.assertFalse(self.send(use_cache=True).cached)

    def test_can_be_turned_off(self):
        self.setenv(LLMGATE_CACHE_HOURS="0")
        self.send(use_cache=True)
        self.assertFalse(self.send(use_cache=True).cached)

    def test_broken_cache_does_not_lose_the_reply(self):
        state.PATH.write_text("not a database, just some text that is long enough to be read")
        self.assertEqual(self.send(use_cache=True).text, "from anthropic")


class CostTests(GatewayCase):
    def test_cost_uses_the_price_table(self):
        table = {"m": (2.0, 10.0)}
        self.assertEqual(prices.cost(table, "m", 1_000_000, 100_000), 3.0)
        self.assertEqual(prices.cost(table, "m-2026-11-02", 1_000_000, 0), 2.0)
        self.assertEqual(prices.cost(table, "m-20261102", 1_000_000, 0), 2.0)
        self.assertIsNone(prices.cost(table, "m-pro", 1, 1))

    def test_stats_add_up_and_flag_unknown_models(self):
        self.send(provider="anthropic", model="claude-opus-5-6")
        self.send(provider="anthropic", model="mystery")
        row = log.summary()["anthropic"]
        self.assertAlmostEqual(row["cost"], (3 * 4 + 5 * 20) / 1_000_000)
        self.assertEqual(row["unpriced"], {"mystery"})


class RateLimitTests(GatewayCase):
    def test_stops_at_the_limit_and_recovers(self):
        self.setenv(LLMGATE_MAX_PER_MINUTE="2")
        self.send()
        self.send(provider="openai")
        with self.assertRaisesRegex(ProviderError, "limit of 2 requests a minute"):
            self.send()
        self.assertEqual(len(self.called()), 2)
        with mock.patch("llmgate.state.time.time", return_value=time.time() + 61):
            self.send()

    def test_cached_replies_do_not_count(self):
        self.setenv(LLMGATE_MAX_PER_MINUTE="1")
        self.send(use_cache=True)
        self.assertTrue(self.send(use_cache=True).cached)

    def test_holds_when_run_in_parallel(self):
        self.setenv(LLMGATE_MAX_PER_MINUTE="3")

        def one(_):
            try:
                state.check_rate()
                return True
            except ProviderError:
                return False

        with ThreadPoolExecutor(8) as pool:
            self.assertEqual(sum(pool.map(one, range(8))), 3)


class RouteTests(GatewayCase):
    def test_route_picks_models_and_falls_back(self):
        FakeAPI.statuses = {"anthropic": [401]}
        self.send(route="cheap")
        self.assertEqual([b["model"] for _, b in FakeAPI.calls], ["claude-haiku-5-5", "gpt-6-luna"])

    def test_haiku_gets_no_refusal_fallback(self):
        self.send(route="cheap")
        self.send(route="smart")
        self.assertEqual(["fallbacks" in b for _, b in FakeAPI.calls], [False, True])

    def test_custom_route(self):
        self.setenv(LLMGATE_ROUTE_CODE="openai:some/model:batch")
        self.assertEqual(self.send(route="code").model, "some/model:batch")

    def test_mistakes_are_explained(self):
        self.setenv(LLMGATE_ROUTE_BAD="openai")
        with self.assertRaisesRegex(ProviderError, "should look like"):
            self.send(route="bad")
        with self.assertRaisesRegex(ProviderError, "unknown route"):
            self.send(route="nope")


class BalanceTests(GatewayCase):
    def setUp(self):
        super().setUp()
        self.setenv(LLMGATE_BALANCE="1")

    def test_takes_turns(self):
        self.assertEqual([self.send().provider for _ in range(4)], ["anthropic", "openai"] * 2)

    def test_still_falls_back(self):
        FakeAPI.statuses = {"openai": [401]}
        self.assertEqual([self.send().provider for _ in range(2)], ["anthropic", "anthropic"])
        self.assertEqual(self.called(), ["anthropic", "openai", "anthropic"])

    def test_cache_works_whoever_goes_first(self):
        self.send(use_cache=True)
        self.assertTrue(self.send(use_cache=True).cached)

    def test_chat_keeps_one_provider(self):
        ChatTests.chat(self, "one", "two")
        self.assertEqual(self.called(), ["anthropic", "anthropic"])


if __name__ == "__main__":
    unittest.main()
