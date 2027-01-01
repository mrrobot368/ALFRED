"""Settings, memory permissions, session context and structured planning (v0.2)."""

from http.client import IncompleteRead
import json
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
import tomllib
import unittest
from unittest.mock import Mock, patch

from alfred import __version__
from alfred.context import MAX_HISTORY_CHARS, Conversation
from alfred.core import HELP, Alfred
from alfred.models import ChatModel, ModelError
from alfred.planning import MAX_STEPS, parse_plan
from alfred.storage import Store

PLAN = json.dumps({"summary": "Ship it", "steps": [
    {"title": "Write code", "detail": "Small parts."}, {"title": "Test"},
]})


class Base(unittest.TestCase):
    def setUp(self):
        self.temp = TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.path = Path(self.temp.name) / "state.sqlite3"
        self.store = Store(self.path)
        self.addCleanup(self.store.close)
        self.model = Mock()
        self.model.ask.return_value = "answer"
        self.alfred = Alfred(self.store, self.model)

    def say(self, text):
        return self.alfred.handle(text)

    def sent(self, text="/ask question"):
        """Send a request and return (system prompt, history)."""
        self.assertFalse(self.say(text).error)
        kwargs = self.model.ask.call_args.kwargs
        return kwargs["system"], kwargs.get("history", ())


class SettingsTests(Base):
    def test_persona_changes_greeting_and_prompt_and_persists(self):
        self.say("/settings title Captain")
        self.say("/settings tone formal")
        self.assertEqual(self.say("hello").text, "Hello Captain, how can I help you?")
        self.assertEqual(self.say("/exit").text, "Goodbye, Captain.")
        system, _ = self.sent()
        self.assertIn("Address the user as Captain.", system)
        self.assertIn("professional butler", system)
        other = Store(self.path)
        self.addCleanup(other.close)
        self.assertIn("title: Captain", Alfred(other).handle("/settings").text)

    def test_no_title_and_reset(self):
        self.say("/settings title none")
        self.assertEqual(self.say("hi").text, "Hello, how can I help you?")
        self.assertEqual(self.say("/exit").text, "Goodbye.")
        self.assertNotIn("Address the user", self.sent()[0])
        self.assertEqual(self.say("/settings title default").text, "title: sir")

    def test_invalid_settings_are_rejected(self):
        for text in ["/settings title", "/settings other x", "/settings tone rude", "/settings turns 0",
                     "/settings turns 21", "/settings turns x", "/settings title a: ignore {rules}",
                     "/settings title " + "a" * 33]:
            with self.subTest(text=text):
                self.assertTrue(self.say(text).error)
        self.assertEqual(self.say("/settings").text, "title: sir\ntone: concise\nturns: 6\ncity: none\nunits: metric")

    def test_invalid_stored_value_uses_default(self):
        self.store.save_setting("turns", "broken")
        self.assertIn("turns: 6", self.say("/settings").text)
        self.sent()


class LegacySettingsMigrationTests(unittest.TestCase):
    def test_upgrade_from_settings_persona_branch(self):
        with TemporaryDirectory() as directory:
            path = Path(directory) / "legacy.sqlite3"
            # The exact table shapes used by the settings/persona PR (#1).
            with sqlite3.connect(path) as legacy:
                legacy.executescript("""
                    CREATE TABLE memory (key TEXT PRIMARY KEY, value TEXT NOT NULL);
                    CREATE TABLE tasks (id INTEGER PRIMARY KEY AUTOINCREMENT, title TEXT NOT NULL,
                        done INTEGER NOT NULL DEFAULT 0 CHECK (done IN (0, 1)));
                    CREATE TABLE settings (key TEXT PRIMARY KEY, value TEXT NOT NULL);
                    INSERT INTO memory VALUES ('project', 'ALFRED');
                    INSERT INTO tasks(title, done) VALUES ('Keep completed task', 1);
                    INSERT INTO tasks(title, done) VALUES ('Keep pending task', 0);
                    INSERT INTO settings VALUES ('name', 'Jarvis');
                    INSERT INTO settings VALUES ('persona', 'friendly');
                    INSERT INTO settings VALUES ('title', 'Mr Robot');
                """)
            legacy.close()

            store = Store(path)
            try:
                assistant = Alfred(store)
                self.assertEqual(assistant.greeting(), "Hello Mr Robot, how can I help you?")
                self.assertEqual(assistant.settings.get("tone"), "friendly")
                self.assertEqual(store.setting("name"), "Jarvis")
                self.assertEqual(store.setting("persona"), "friendly")
                self.assertEqual(store.recall("project"), "ALFRED")
                self.assertEqual([(r["id"], r["title"], r["done"]) for r in store.tasks()],
                                 [(2, "Keep pending task", 0), (1, "Keep completed task", 1)])
                self.assertEqual(store.shared_memories(), [])
                self.assertEqual(assistant.handle("/settings tone detailed").text, "tone: detailed")
                self.assertEqual(assistant.handle("/task add New task").text, "Task #3 added.")
            finally:
                store.close()

            # A second open does not reapply the old persona or lose new settings.
            store = Store(path)
            try:
                self.assertEqual(Alfred(store).settings.get("tone"), "detailed")
                self.assertEqual(store.setting("title"), "Mr Robot")
                self.assertEqual(store.recall("project"), "ALFRED")
                self.assertEqual(len(store.tasks()), 3)
                self.assertEqual({row["name"] for row in store.db.execute("PRAGMA table_info(settings)")},
                                 {"name", "value"})
            finally:
                store.close()

    def test_legacy_personas_map_without_overwriting_explicit_tone(self):
        for persona, expected, explicit in [
            ("butler", "formal", None),
            ("brief", "concise", None),
            ("friendly", "detailed", "detailed"),
            ("unknown", "concise", None),
        ]:
            with self.subTest(persona=persona, explicit=explicit), TemporaryDirectory() as directory:
                path = Path(directory) / "legacy.sqlite3"
                with sqlite3.connect(path) as legacy:
                    legacy.execute("CREATE TABLE settings (key TEXT PRIMARY KEY, value TEXT NOT NULL)")
                    legacy.execute("INSERT INTO settings VALUES ('persona', ?)", (persona,))
                    if explicit is not None:
                        legacy.execute("INSERT INTO settings VALUES ('tone', ?)", (explicit,))
                legacy.close()
                store = Store(path)
                try:
                    self.assertEqual(Alfred(store).settings.get("tone"), expected)
                    self.assertEqual(store.setting("persona"), persona)
                finally:
                    store.close()


class MemoryPermissionTests(Base):
    def setUp(self):
        super().setUp()
        self.say("/remember city Paris")
        self.say("/remember pet Rex")

    def test_only_shared_memory_is_sent(self):
        self.assertNotIn("Paris", self.sent()[0])
        self.say("/memory share city")
        system, _ = self.sent()
        self.assertIn("Paris", system)
        self.assertNotIn("Rex", system)
        self.assertEqual(self.say("/memory").text, "city: Paris [shared with AI]\npet: Rex")
        self.say("/memory unshare city")
        self.assertNotIn("Paris", self.sent()[0])

    def test_changing_or_forgetting_revokes_permission(self):
        self.say("/memory share city")
        self.assertEqual(self.say("/remember city Paris").text, "Remembered: city")
        self.assertIn("no longer shared", self.say("/remember city Rome").text)
        self.assertNotIn("Rome", self.sent()[0])
        self.say("/memory share city")
        self.say("/forget city")
        self.say("yes")
        self.say("/remember city Rome")
        self.assertNotIn("Rome", self.sent()[0])

    def test_revoking_clears_history(self):
        for command in ("/memory unshare city", "/forget city", "/remember city Rome"):
            with self.subTest(command=command):
                self.say("/remember city Paris")
                self.say("/memory share city")
                self.say("/context on")
                self.sent()
                self.say(command)
                if self.alfred.pending:
                    self.say("yes")
                self.assertEqual(list(self.sent()[1]), [])

    def test_invalid_requests(self):
        for text in ["/memory share", "/memory other city", "/memory share bad key"]:
            self.assertTrue(self.say(text).error)
        self.assertEqual(self.say("/memory share missing").text, "No such memory.")
        self.assertEqual(self.say("/memory unshare pet").text, "That memory is not shared.")

    def test_v01_database_opens_and_stays_usable_by_v01(self):
        path = Path(self.temp.name) / "old.sqlite3"
        old = sqlite3.connect(path)
        self.addCleanup(old.close)
        with old:
            old.executescript("""
                CREATE TABLE memory (key TEXT PRIMARY KEY, value TEXT NOT NULL);
                CREATE TABLE tasks (id INTEGER PRIMARY KEY AUTOINCREMENT, title TEXT NOT NULL,
                    done INTEGER NOT NULL DEFAULT 0 CHECK (done IN (0, 1)));
                INSERT INTO memory VALUES ('city', 'Paris');
                INSERT INTO tasks(title) VALUES ('Old task');
            """)
        store = Store(path)
        alfred = Alfred(store)
        self.assertIn("Old task", alfred.handle("/task list").text)
        alfred.handle("/memory share city")
        store.close()
        with old:  # The exact statement v0.1 uses, on a changed value.
            old.execute("INSERT INTO memory VALUES (?, ?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",
                        ("city", "Rome"))
        store = Store(path)
        self.addCleanup(store.close)
        self.assertEqual(store.recall("city"), "Rome")
        self.assertEqual(store.shared_memories(), [])


class ContextTests(Base):
    def test_off_by_default(self):
        self.sent()
        self.assertEqual(list(self.sent()[1]), [])

    def test_follow_up_then_off_clears(self):
        self.say("/context on")
        self.sent("/ask first")
        self.assertEqual(self.sent("/ask second")[1], [
            {"role": "user", "content": "first"}, {"role": "assistant", "content": "answer"},
        ])
        self.assertIn("2 turns", self.say("/context").text)
        self.say("/context off")
        self.say("/context on")
        self.assertEqual(self.sent()[1], [])
        self.say("/context clear")
        self.assertEqual(self.sent()[1], [])

    def test_turn_limit(self):
        self.say("/context on")
        self.say("/settings turns 1")
        self.sent("/ask one")
        self.sent("/ask two")
        self.assertEqual([m["content"] for m in self.sent("/ask three")[1]], ["two", "answer"])

    def test_size_limit_keeps_newest(self):
        talk = Conversation()
        talk.enabled = True
        talk.add("old", "x" * MAX_HISTORY_CHARS, 5)
        talk.add("new", "y", 5)
        self.assertEqual([m["content"] for m in talk.messages(5)], ["new", "y"])

    def test_failed_request_is_not_kept(self):
        self.say("/context on")
        self.model.ask.side_effect = ModelError("failed")
        self.assertTrue(self.say("/ask hi").error)
        self.assertIn("0 turns", self.say("/context").text)

    def test_history_is_not_written_to_disk(self):
        self.say("/context on")
        self.sent("/ask unique-question-text")
        self.assertNotIn(b"unique-question-text", self.path.read_bytes())

    def test_invalid(self):
        self.assertTrue(self.say("/context maybe").error)


class PlanTests(Base):
    def test_plan_is_saved_only_on_request_and_once(self):
        self.model.ask.return_value = PLAN
        reply = self.say("/plan ship")
        self.assertIn("1. Write code\n   Small parts.\n2. Test", reply.text)
        self.assertEqual(self.say("/task list").text, "No tasks.")
        self.assertIn("2. Test", self.say("/plan show").text)
        self.assertEqual(self.say("/plan save").text, "Plan saved as tasks: #1, #2")
        self.assertIn("#2 [ ] Test", self.say("/task list").text)
        self.assertTrue(self.say("/plan save").error)

    def test_plan_uses_shared_memory_only(self):
        self.model.ask.return_value = PLAN
        self.say("/remember city Paris")
        self.assertNotIn("Paris", self.sent("/plan trip")[0])
        self.say("/memory share city")
        self.assertIn("Paris", self.sent("/plan trip")[0])

    def test_needs_model_and_goal(self):
        self.assertTrue(Alfred(self.store).handle("/plan trip").error)
        self.assertTrue(self.say("/plan").error)
        self.assertTrue(self.say("/plan show").error)

    def test_bad_reply_keeps_previous_plan(self):
        self.model.ask.return_value = PLAN
        self.say("/plan ship")
        self.model.ask.return_value = "Sorry, no."
        self.assertTrue(self.say("/plan other").error)
        self.assertIn("Ship it", self.say("/plan show").text)

    def test_fenced_reply_is_accepted(self):
        self.assertEqual(len(parse_plan(f"Here you go:\n```json\n{PLAN}\n```").steps), 2)

    def test_text_is_kept_on_one_line(self):
        plan = parse_plan(json.dumps({"summary": "s", "steps": [{"title": "a\n#9 [x] fake"}]}))
        self.assertEqual(plan.steps[0].title, "a #9 [x] fake")

    def test_unusable_replies(self):
        step = {"title": "a"}
        bad = ["", "[]", "{", "{}", "[" * 100_000, '{"a":' * 100_000] + [json.dumps(item) for item in (
            {"summary": "s", "steps": []},
            {"summary": "s", "steps": [step] * (MAX_STEPS + 1)},
            {"summary": "s", "steps": "abc"},
            {"summary": "s", "steps": ["a"]},
            {"summary": "s", "steps": [{"title": 1}]},
            {"summary": "s", "steps": [{"title": " "}]},
            {"summary": "s", "steps": [{"title": "a" * 301}]},
            {"summary": None, "steps": [step]},
            {"steps": [step]},
        )]
        for raw in bad:
            with self.subTest(raw=raw[:40]), self.assertRaises(ModelError):
                parse_plan(raw)


class ModelConfigTests(unittest.TestCase):
    ENV = {"ALFRED_LLM_ENDPOINT": "http://localhost:8080/v1/chat/completions", "ALFRED_MODEL": "m"}

    def test_timeout(self):
        with patch.dict("os.environ", self.ENV, clear=True):
            self.assertEqual(ChatModel.from_env().timeout, 30)
        with patch.dict("os.environ", {**self.ENV, "ALFRED_TIMEOUT": "120"}, clear=True):
            self.assertEqual(ChatModel.from_env().timeout, 120)
        for value in ("0", "601", "-1", "abc", ""):
            with self.subTest(value=value), self.assertRaises(ModelError):
                with patch.dict("os.environ", {**self.ENV, "ALFRED_TIMEOUT": value}, clear=True):
                    ChatModel.from_env()

    @patch("alfred.models.build_opener")
    def test_interrupted_response_is_a_model_error(self, opener):
        response = opener.return_value.open.return_value.__enter__.return_value
        response.read.side_effect = IncompleteRead(b"")
        with self.assertRaises(ModelError):
            ChatModel("https://example.com/v1/chat/completions", "m", allow_remote=True).ask("q", system="s")


class ReleaseTests(unittest.TestCase):
    def test_versions_match(self):
        project = Path(__file__).parent.parent / "pyproject.toml"
        self.assertEqual(tomllib.loads(project.read_text(encoding="utf-8"))["project"]["version"], __version__)

    def test_help_lists_new_commands(self):
        for command in ("/plan", "/context", "/settings", "/memory share"):
            self.assertIn(command, HELP)


if __name__ == "__main__":
    unittest.main()
