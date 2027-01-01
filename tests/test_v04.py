"""Privacy boundary regressions; loopback-only HTTP integration (no cloud calls)."""

from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Thread
import unittest
from unittest.mock import Mock, patch
from urllib.request import ProxyHandler

from alfred.cli import main
from alfred.core import Alfred
from alfred.models import ChatModel, ModelError
from alfred.storage import AUDIT_LIMIT, Store


class ModelPrivacyTests(unittest.TestCase):
    def test_remote_requires_separate_permission(self):
        with self.assertRaisesRegex(ModelError, "Remote model blocked"):
            ChatModel("https://example.com/v1/chat/completions", "m")
        self.assertTrue(ChatModel(
            "https://example.com/v1/chat/completions", "m", allow_remote=True
        ).is_remote)

    def test_unsafe_destinations_are_rejected_even_with_remote_permission(self):
        for url in (
            "http://example.com/v1/chat/completions",
            "http://localhost.example.com/v1/chat/completions",
            "http://127.0.0.1@evil.example/v1/chat/completions",
            "https://user:pass@example.com/v1/chat/completions",
            "https://example.com:99999/v1/chat/completions",
            "https://example.com/v1/chat/completions?secret=x",
            "https://example.com/v1/chat/completions#secret",
            "https://exa\nmple.com/v1/chat/completions",
        ):
            with self.subTest(url=url), self.assertRaises(ModelError):
                ChatModel(url, "m", allow_remote=True)

    def test_ollama_defaults_to_literal_loopback(self):
        with patch.dict("os.environ", {"ALFRED_PROVIDER": "ollama", "ALFRED_MODEL": "test"}, clear=True):
            model = ChatModel.from_env()
        self.assertEqual(model.endpoint, "http://127.0.0.1:11434/v1/chat/completions")
        self.assertFalse(model.is_remote)
        self.assertEqual(model.provider, "ollama")
        self.assertEqual(
            ChatModel("http://localhost:11434/v1/chat/completions", "test").endpoint,
            model.endpoint,
        )

    @patch("alfred.models.build_opener")
    def test_explicit_proxy_bypass_and_safe_output(self, opener):
        response = opener.return_value.open.return_value.__enter__.return_value
        response.read.return_value = b'{"choices":[{"message":{"content":"Hello"}}]}'
        model = ChatModel("http://127.0.0.1:11434/v1/chat/completions", "m")
        self.assertEqual(model.ask("hello", system="rules"), "Hello")
        proxy = opener.call_args.args[0]
        self.assertIsInstance(proxy, ProxyHandler)
        self.assertEqual(proxy.proxies, {})


class PrivacyAndAuditTests(unittest.TestCase):
    def setUp(self):
        self.temp = TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.store = Store(Path(self.temp.name) / "state.sqlite3")
        self.addCleanup(self.store.close)
        self.store.remember("private", "PRIVATE-MARKER")
        self.store.remember("shared", "SHARED-MARKER")
        self.store.share("shared")
        self.store.save_setting("title", "Unique Title")
        self.store.add_task("TASK-MARKER")

    def test_remote_prompts_do_not_include_context_by_default(self):
        remote = ChatModel("https://example.com/v1/chat/completions", "m", allow_remote=True)
        assistant = Alfred(self.store, remote)
        with patch.object(ChatModel, "ask", return_value="Answer") as ask:
            self.assertTrue(assistant.handle("/context on").error)
            # Even if history was externally enabled, the policy omits it.
            assistant.conversation.enabled = True
            assistant.conversation.add("HISTORY-MARKER", "old answer", 6)
            self.assertEqual(assistant.handle("/ask hello").text, "Answer")
            self.assertEqual(ask.call_args.args, ("hello",))
            self.assertEqual(ask.call_args.kwargs["history"], [])
            system = ask.call_args.kwargs["system"]
            for marker in ("PRIVATE-MARKER", "SHARED-MARKER", "Unique Title", "TASK-MARKER", "HISTORY-MARKER"):
                self.assertNotIn(marker, system)
            ask.return_value = '{"summary":"s","steps":[{"title":"step"}]}'
            self.assertFalse(assistant.handle("/plan goal").error)
            self.assertNotIn("SHARED-MARKER", ask.call_args.kwargs["system"])
        self.assertIn("blocked", assistant.handle("/privacy").text)
        self.assertIn("blocked from remote model", assistant.handle("/context").text)

    def test_separate_context_opt_in_still_honours_memory_sharing(self):
        remote = ChatModel("https://example.com/v1/chat/completions", "m", allow_remote=True)
        assistant = Alfred(self.store, remote, remote_context=True)
        with patch.object(ChatModel, "ask", return_value="Answer") as ask:
            assistant.handle("/context on")
            assistant.handle("/ask first")
            assistant.handle("/ask second")
            system = ask.call_args.kwargs["system"]
            self.assertIn("SHARED-MARKER", system)
            self.assertIn("Unique Title", system)
            self.assertNotIn("PRIVATE-MARKER", system)
            self.assertNotIn("TASK-MARKER", system)
            self.assertEqual(ask.call_args.kwargs["history"][0]["content"], "first")
            assistant.handle("/memory unshare shared")
            assistant.handle("/ask third")
            self.assertNotIn("SHARED-MARKER", ask.call_args.kwargs["system"])
            self.assertEqual(ask.call_args.kwargs["history"], [])

    def test_offline_blocks_every_network_route_but_local_tasks_work(self):
        model = Mock()
        assistant = Alfred(self.store, model, offline=True, audit=True)
        with patch("alfred.core.weather.report") as weather, patch("alfred.core.recipes.find") as recipe:
            for command in ("/weather Sheffield", "/recipe soup", "/ask hello", "/plan project"):
                self.assertTrue(assistant.handle(command).error, command)
            weather.assert_not_called()
            recipe.assert_not_called()
            model.ask.assert_not_called()
        self.assertIn("TASK-MARKER", assistant.handle("/task list").text)
        self.assertIn("Offline", assistant.handle("/privacy").text)
        self.assertEqual({r["outcome"] for r in self.store.audit_entries()}, {"blocked"})

    def test_local_only_permits_local_model_but_blocks_lookups_and_remote_models(self):
        local = ChatModel("http://127.0.0.1:11434/v1/chat/completions", "m")
        remote = ChatModel("https://example.com/v1/chat/completions", "m", allow_remote=True)
        with patch.object(ChatModel, "ask", return_value="Answer") as ask, patch("alfred.core.weather.report") as weather:
            assistant = Alfred(self.store, local, local_only=True)
            self.assertEqual(assistant.handle("/ask hello").text, "Answer")
            self.assertTrue(assistant.handle("/weather Sheffield").error)
            weather.assert_not_called()
            self.assertTrue(Alfred(self.store, remote, local_only=True).handle("/ask hello").error)
            ask.assert_called_once()

    def test_audit_is_opt_in_and_contains_no_content(self):
        Alfred(self.store).handle("/ask secret-prompt")
        self.assertEqual(self.store.audit_entries(), [])
        assistant = Alfred(self.store, Mock(), audit=True)
        assistant.model.ask.return_value = "secret-answer"
        assistant.handle("/ask secret-prompt")
        assistant.handle("/forget private")
        assistant.handle("no")
        assistant.handle("/forget private")
        assistant.handle("yes")
        log = assistant.handle("/audit").text
        for event in ("model_ask success", "delete cancelled", "delete success"):
            self.assertIn(event, log)
        for marker in ("secret-prompt", "secret-answer", "PRIVATE-MARKER", "private", "SHARED-MARKER", "TASK-MARKER"):
            self.assertNotIn(marker, log)
        assistant.handle("/audit clear")
        self.assertTrue(self.store.audit_entries())
        assistant.handle("yes")
        self.assertEqual(self.store.audit_entries(), [])

    def test_log_bounded_and_validated(self):
        for _ in range(AUDIT_LIMIT + 5):
            self.store.audit("model_ask", "blocked")
        self.assertEqual(self.store.db.execute("SELECT COUNT(*) FROM audit_log").fetchone()[0], AUDIT_LIMIT)
        self.assertEqual(len(self.store.audit_entries()), 20)
        with self.assertRaises(ValueError):
            self.store.audit("private prompt", "success")

    def test_cli_remote_and_offline_guards(self):
        env = {"ALFRED_LLM_ENDPOINT": "https://example.com/v1/chat/completions", "ALFRED_MODEL": "m"}
        path = str(Path(self.temp.name) / "state.sqlite3")
        with patch.dict("os.environ", env, clear=True), patch("builtins.print"):
            self.assertEqual(main(["--db", path, "--enable-llm", "-c", "/privacy"]), 1)
            self.assertEqual(main(["--db", path, "--enable-llm", "--allow-remote-model", "-c", "/privacy"]), 0)
            with patch("alfred.core.weather.report") as weather:
                self.assertEqual(main(["--db", path, "--offline", "-c", "/weather London"]), 2)
                weather.assert_not_called()
        with patch("sys.stderr"):
            for flags in (
                ["--offline", "--enable-llm"],
                ["--local-only", "--enable-llm", "--allow-remote-model"],
                ["--allow-remote-context"],
            ):
                with self.subTest(flags=flags), self.assertRaises(SystemExit):
                    main(flags)


class LoopbackIntegrationTests(unittest.TestCase):
    def test_real_http_transport_redirect_rejection_and_proxy_bypass(self):
        requests = []

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *_):
                pass

            def do_POST(self):
                body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                requests.append((self.path, body))
                if body["messages"][-1]["content"] == "redirect":
                    self.send_response(307)
                    self.send_header("Location", "/should-not-follow")
                    self.end_headers()
                    return
                data = b'{"choices":[{"message":{"content":"Local test response"}}]}'
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

        with ThreadingHTTPServer(("127.0.0.1", 0), Handler) as server:
            thread = Thread(target=server.serve_forever, daemon=True)
            thread.start()
            try:
                endpoint = f"http://localhost:{server.server_port}/v1/chat/completions"
                model = ChatModel(endpoint, "local-test")
                with patch.dict("os.environ", {"http_proxy": "http://127.0.0.1:1", "no_proxy": ""}, clear=True):
                    self.assertEqual(model.ask("hello", system="rules"), "Local test response")
                    with self.assertRaises(ModelError):
                        model.ask("redirect", system="rules")
                self.assertEqual([path for path, _ in requests], ["/v1/chat/completions"] * 2)
                self.assertEqual(requests[0][1]["messages"][-1], {"role": "user", "content": "hello"})
            finally:
                server.shutdown()
                thread.join(timeout=5)


if __name__ == "__main__":
    unittest.main()
