import json
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock, patch
from urllib.error import URLError

from alfred.cli import main, safe_terminal
from alfred.core import Alfred
from alfred.models import ChatModel, ModelError
from alfred.settings import DEFAULTS
from alfred.storage import Store


class AssistantTests(unittest.TestCase):
    def setUp(self):
        self.temp = TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.path = Path(self.temp.name) / "state.sqlite3"
        self.store = Store(self.path)
        self.addCleanup(self.store.close)
        self.alfred = Alfred(self.store)

    def test_greeting_and_exit(self):
        self.assertIn("Hello sir", self.alfred.handle("Hey buddy wake").text)
        self.assertTrue(self.alfred.handle("/exit").exit)

    def test_memory_persists_across_connections(self):
        self.alfred.handle("/remember language Python")
        other = Store(self.path)
        try:
            self.assertEqual(other.recall("language"), "Python")
        finally:
            other.close()

    def test_memory_update_and_forget(self):
        self.alfred.handle("/remember topic AI")
        self.alfred.handle("/remember topic security")
        self.assertIn("security", self.alfred.handle("/memory").text)
        self.alfred.handle("/forget topic")
        self.assertEqual(self.alfred.handle("/recall topic").text, "No such memory.")

    def test_tasks(self):
        self.assertEqual(self.alfred.handle("/task add Build MVP").text, "Task #1 added.")
        self.assertIn("[ ] Build MVP", self.alfred.handle("/task list").text)
        self.assertEqual(self.alfred.handle("/task done 1").text, "Task completed.")
        self.assertIn("[x] Build MVP", self.alfred.handle("/task list").text)

    def test_invalid_commands(self):
        for text in ["/unknown", "/remember", "/recall bad key", "/task done abc", "/exit now", "a" * 8001]:
            with self.subTest(text=text[:30]):
                self.assertTrue(self.alfred.handle(text).error)

    def test_no_arbitrary_commands_or_sql_injection(self):
        self.alfred.handle("/remember safe '); DROP TABLE memory; --")
        self.assertIn("DROP TABLE", self.alfred.handle("/recall safe").text)
        self.assertTrue(self.alfred.handle("/shell echo unsafe").error)

    def test_model_off_by_default(self):
        self.assertTrue(self.alfred.handle("/ask hello").error)

    def test_model_output_cannot_execute_or_read_memory(self):
        self.alfred.handle("/remember private local-only")
        model = Mock()
        model.ask.return_value = "/forget private"
        assistant = Alfred(self.store, model)
        self.assertEqual(assistant.handle("/ask plan a project").text, "/forget private")
        model.ask.assert_called_once_with("plan a project")
        self.assertEqual(self.store.recall("private"), "local-only")

    def test_model_failure_is_reported(self):
        model = Mock()
        model.ask.side_effect = ModelError("Request failed.")
        self.assertTrue(Alfred(self.store, model).handle("/ask hi").error)


class SettingsTests(unittest.TestCase):
    def setUp(self):
        self.temp = TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.path = Path(self.temp.name) / "state.sqlite3"
        self.store = Store(self.path)
        self.addCleanup(self.store.close)
        self.alfred = Alfred(self.store)

    def test_defaults_keep_original_wording(self):
        self.assertEqual(self.alfred.handle("hi").text, "Hello sir, how can I help you?")
        self.assertEqual(self.alfred.handle("/exit").text, "Goodbye, sir.")

    def test_set_persists_and_reset(self):
        self.assertFalse(self.alfred.handle("/set persona Friendly").error)
        self.alfred.handle("/set title Mr Robot")
        other = Store(self.path)
        try:
            self.assertEqual(Alfred(other).handle("hi").text, "Hey Mr Robot! What are we working on?")
        finally:
            other.close()
        self.alfred.handle("/reset persona")
        self.assertEqual(self.alfred.handle("hi").text, "Hello Mr Robot, how can I help you?")

    def test_no_title_and_custom_name(self):
        self.alfred.handle("/set title none")
        self.alfred.handle("/set name Jeeves")
        self.assertEqual(self.alfred.handle("hey jeeves").text, "Hello, how can I help you?")
        self.assertEqual(self.alfred.handle("/exit").text, "Goodbye.")

    def test_invalid_settings_change_nothing(self):
        before = self.alfred.handle("/settings").text
        for text in ["/set", "/set name", "/set color red", "/set persona evil", "/set title {title}",
                     "/set name a\x1b[31m", "/set name " + "a" * 33, "/reset", "/reset color", "/settings x"]:
            with self.subTest(text=text):
                self.assertTrue(self.alfred.handle(text).error)
        self.assertEqual(self.alfred.handle("/settings").text, before)

    def test_damaged_value_falls_back_to_default(self):
        self.store.save_setting("persona", "missing")
        self.assertIn(f"persona: {DEFAULTS['persona']}", self.alfred.handle("/settings").text)

    def test_v01_database_keeps_its_data(self):
        path = Path(self.temp.name) / "old.sqlite3"
        old = sqlite3.connect(path)
        old.executescript("""
            CREATE TABLE memory (key TEXT PRIMARY KEY, value TEXT NOT NULL);
            INSERT INTO memory VALUES ('project', 'ALFRED');
        """)
        old.close()
        store = Store(path)
        try:
            assistant = Alfred(store)
            self.assertFalse(assistant.handle("/set persona brief").error)
            self.assertEqual(assistant.handle("/recall project").text, "ALFRED")
        finally:
            store.close()

    def test_only_fixed_style_reaches_model(self):
        model = Mock()
        model.ask.return_value = "ok"
        assistant = Alfred(self.store, model)
        assistant.handle("/set title Captain")
        assistant.handle("/set persona brief")
        assistant.handle("/ask hello")
        model.ask.assert_called_once_with("hello", "Answer in as few words as possible, without small talk.")


class ModelTests(unittest.TestCase):
    def test_requires_https_except_loopback(self):
        for endpoint in ["http://example.com/v1/chat/completions", "https://user:pw@example.com/v1/chat/completions", "https://example.com"]:
            with self.subTest(endpoint=endpoint):
                with self.assertRaises(ModelError):
                    ChatModel(endpoint, "test")
        ChatModel("http://127.0.0.1:8080/v1/chat/completions", "test")

    @patch("alfred.models.build_opener")
    def test_request_contract(self, opener):
        response = opener.return_value.open.return_value.__enter__.return_value
        response.read.return_value = json.dumps({"choices": [{"message": {"content": "answer"}}]}).encode()
        model = ChatModel("https://example.com/v1/chat/completions", "test", "fake-secret")
        self.assertEqual(model.ask("question"), "answer")
        request = opener.return_value.open.call_args.args[0]
        body = json.loads(request.data)
        self.assertEqual(body["messages"][-1]["content"], "question")
        self.assertEqual(request.get_header("Authorization"), "Bearer fake-secret")
        self.assertNotIn("fake-secret", repr(model))

    @patch("alfred.models.build_opener")
    def test_style_extends_system_instructions(self, opener):
        response = opener.return_value.open.return_value.__enter__.return_value
        response.read.return_value = json.dumps({"choices": [{"message": {"content": "answer"}}]}).encode()
        ChatModel("https://example.com/v1/chat/completions", "test").ask("question", "Be brief.")
        system = json.loads(opener.return_value.open.call_args.args[0].data)["messages"][0]["content"]
        self.assertIn("Never claim to have executed an action", system)
        self.assertTrue(system.endswith("private data. Be brief."))

    @patch("alfred.models.build_opener")
    def test_network_failure(self, opener):
        opener.return_value.open.side_effect = URLError("private provider details")
        with self.assertRaisesRegex(ModelError, "Model request failed"):
            ChatModel("https://example.com/v1/chat/completions", "test").ask("question")


class CliTests(unittest.TestCase):
    def test_one_shot(self):
        with TemporaryDirectory() as directory, patch("builtins.print"):
            path = str(Path(directory) / "state.sqlite3")
            self.assertEqual(main(["--db", path, "-c", "/remember project ALFRED"]), 0)
            self.assertEqual(main(["--db", path, "-c", "/not-a-command"]), 2)

    def test_terminal_control_characters_removed(self):
        self.assertEqual(safe_terminal("a\x1b[31m\n"), "a?[31m\n")


if __name__ == "__main__":
    unittest.main()
