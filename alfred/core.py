"""Explicit command routing; model output is never executed as a command."""

from collections.abc import Callable
from dataclasses import dataclass, replace
from datetime import datetime
import re

from . import permissions, recipes, weather
from .context import Conversation, system_prompt
from .models import Model, ModelError
from .permissions import Action, Request
from .planning import INSTRUCTIONS, Plan, parse_plan
from .settings import DEFAULTS, Settings
from .storage import Store
from .training import Trainer
from .web import LookupFailed

HELP = """Commands:
  /help                   Show commands
  /remember KEY VALUE     Save or update a memory
  /recall KEY             Read a memory
  /memory                 List saved memories
  /memory share KEY       Let the AI model see one memory
  /memory unshare KEY     Stop sharing a memory
  /forget KEY             Remove a memory (asks first)
  /task add TITLE         Add a task
  /task list              List tasks
  /task done ID           Mark a task complete
  /time                   Show local date and time
  /train                  Show your next workout
  /train setup FOCUS DAYS LEVEL
                          Choose gym, martial or both; 1-5 days a week;
                          beginner, intermediate or advanced
  /train week             Show your whole programme
  /train done [NOTE]      Log the workout and move to the next one
  /train lift NAME 60x5   Log a set (weight x reps); NAME alone shows history
  /train log | undo       Show the log, or remove the last entry (asks first)
  /weather [CITY]         Weather now and for 3 days (online)
  /recipe NAME            Find a recipe by dish or ingredient (online)
  /recipe random          Show a random recipe (online)
  /ask QUESTION           Ask an explicitly enabled AI model
  /plan GOAL              Ask the model for a step-by-step plan
  /plan show | save       Show the last plan, or save its steps as tasks
  /context                Show what the model can see
  /context on|off|clear   Follow-up questions for this session only
  /settings               List settings (title, tone, turns, city, units)
  /settings NAME VALUE    Change a setting (VALUE "default" resets it)
  /permissions            Show what ALFRED must ask you about
  /exit                   End the session"""

KEY = re.compile(r"[a-zA-Z0-9_.-]{1,64}")


@dataclass(frozen=True)
class Reply:
    text: str
    exit: bool = False
    error: bool = False


class Alfred:
    def __init__(self, store: Store, model: Model | None = None):
        self.store = store
        self.model = model
        self.settings = Settings(store)
        self.conversation = Conversation()
        self.trainer = Trainer(store)
        self.plan: Plan | None = None
        self.pending: Request | None = None

    def greeting(self) -> str:
        return f"Hello{self.settings.address()}, how can I help you?"

    def farewell(self) -> str:
        address = self.settings.address()
        return f"Goodbye,{address}." if address else "Goodbye."

    @staticmethod
    def invalid(message):
        return Reply(message, error=True)

    def _request(self, action: Action, question: str, run: Callable[[], str]) -> Reply:
        """Run an allowed action now, or hold it until the user's next input is yes."""
        if not permissions.needs_approval(action):
            return Reply(run())
        self.pending = Request(action, question, run)
        return Reply(f"{question} Type yes to approve. Anything else cancels.")

    def handle(self, text: str) -> Reply:
        text = text.strip()
        # An approval covers one action and only the very next input.
        pending, self.pending = self.pending, None
        if pending is None:
            return self._route(text)
        if text.casefold() in {"yes", "y"}:
            return Reply(pending.run())
        if not text.startswith("/"):
            return Reply("Cancelled. Nothing was done.")
        reply = self._route(text)
        return replace(reply, text=f"Cancelled the earlier request. {reply.text}")

    def _route(self, text: str) -> Reply:
        if len(text) > 8_000:
            return self.invalid("Input is too long (maximum 8,000 characters).")
        if not text:
            return Reply("At your service. Type /help for commands.")
        if text.casefold() in {"hi", "hello", "hey alfred", "hey buddy wake"}:
            return Reply(self.greeting())
        cmd, _, arg = text.partition(" ")
        cmd, arg = cmd.lower(), arg.strip()
        if not cmd.startswith("/"):
            return Reply("I am in command mode. Type /help, or use /ask with a configured AI model.")
        if cmd in {"/help", "/exit", "/time", "/permissions"} and arg:
            return self.invalid(f"Usage: {cmd}")
        if cmd == "/help":
            return Reply(HELP)
        if cmd == "/exit":
            return Reply(self.farewell(), exit=True)
        if cmd == "/time":
            return Reply(datetime.now().astimezone().isoformat(timespec="seconds"))
        if cmd == "/remember":
            key, _, value = arg.partition(" ")
            value = value.strip()
            if not KEY.fullmatch(key) or not value:
                return self.invalid("Usage: /remember KEY VALUE (key: letters, digits, _ . -)")
            was_shared = self._is_shared(key)
            self.store.remember(key, value)
            if was_shared and not self._is_shared(key):
                self.conversation.clear()
                return Reply(f"Remembered: {key} (changed, so no longer shared with the AI model)")
            return Reply(f"Remembered: {key}")
        if cmd in {"/recall", "/forget"}:
            if not KEY.fullmatch(arg):
                return self.invalid(f"Usage: {cmd} KEY")
            if cmd == "/recall":
                value = self.store.recall(arg)
                return Reply(value if value is not None else "No such memory.")
            if self.store.recall(arg) is None:
                return Reply("No such memory.")
            return self._request(Action.DELETE, f"Delete the memory {arg}?", lambda: self._forget(arg))
        if cmd == "/memory":
            return self._memory(arg)
        if cmd == "/task":
            action, _, value = arg.partition(" ")
            value = value.strip()
            if action == "add" and value:
                task_id = self.store.add_task(value)
                return Reply(f"Task #{task_id} added.")
            if action == "list" and not value:
                rows = self.store.tasks()
                return Reply("\n".join(
                    f"#{r['id']} [{'x' if r['done'] else ' '}] {r['title']}" for r in rows
                ) or "No tasks.")
            if action == "done" and value.isascii() and value.isdigit() and 0 < len(value) <= 18:
                return Reply("Task completed." if self.store.complete_task(int(value)) else "No such task.")
            return self.invalid("Usage: /task add TITLE | /task list | /task done ID")
        if cmd == "/permissions":
            return Reply(permissions.describe())
        if cmd == "/train":
            try:
                return self._train(arg)
            except ValueError as exc:
                return self.invalid(f"Trainer: {exc}.")
        if cmd == "/weather":
            city = arg or self.settings.get("city")
            if city == "none":
                return self.invalid("Usage: /weather CITY (or save one with /settings city CITY)")
            return self._lookup(lambda: weather.report(city, self.settings.get("units")))
        if cmd == "/recipe":
            if not arg:
                return self.invalid("Usage: /recipe NAME | /recipe random")
            return self._lookup(lambda: recipes.find(arg))
        if cmd == "/ask":
            if not arg:
                return self.invalid("Usage: /ask QUESTION")
            if self.model is None:
                return self.invalid("AI model disabled. See README for opt-in configuration.")
            turns = int(self.settings.get("turns"))
            history = self.conversation.messages(turns) if self.conversation.enabled else []
            try:
                answer = self.model.ask(
                    arg, system=system_prompt(self.settings, self.store), history=history
                )
            except ModelError as exc:
                return self.invalid(str(exc))
            self.conversation.add(arg, answer, turns)
            return Reply(answer)
        if cmd == "/plan":
            return self._plan(arg)
        if cmd == "/context":
            return self._context(arg)
        if cmd == "/settings":
            return self._settings(arg)
        return self.invalid("Unknown command. Type /help.")

    def _train(self, arg: str) -> Reply:
        action, _, value = arg.partition(" ")
        action, value = action.lower(), value.strip()
        if action == "setup":
            return Reply(self.trainer.setup(value))
        if action == "done":
            return Reply(self.trainer.done(value))
        if action == "lift" and value:
            unit = "kg" if self.settings.get("units") == "metric" else "lb"
            return Reply(self.trainer.lift(value, unit))
        if not value:
            if action in {"", "week", "log"}:
                return Reply({"": self.trainer.next, "week": self.trainer.week, "log": self.trainer.log}[action]())
            if action == "undo":
                entry = self.trainer.last()
                if entry is None:
                    return Reply("Nothing logged yet.")
                return self._request(
                    Action.DELETE, f"Delete the last training entry ({self.trainer.describe(entry)})?",
                    lambda: self.trainer.undo(entry["id"]),
                )
        return self.invalid("Usage: /train | /train setup FOCUS DAYS LEVEL | /train week | /train done [NOTE]"
                            " | /train lift NAME WEIGHTxREPS | /train log | /train undo")

    def _lookup(self, run: Callable[[], str]) -> Reply:
        try:
            return self._request(Action.LOOKUP, "Look this up online?", run)
        except LookupFailed as exc:
            return self.invalid(str(exc))

    def _forget(self, key: str) -> str:
        if self._is_shared(key):
            self.conversation.clear()
        return "Memory removed." if self.store.forget(key) else "No such memory."

    def _is_shared(self, key: str) -> bool:
        return any(row["key"] == key for row in self.store.shared_memories())

    def _memory(self, arg: str) -> Reply:
        if not arg:
            shared = {row["key"] for row in self.store.shared_memories()}
            return Reply("\n".join(
                f"{r['key']}: {r['value']}{' [shared with AI]' if r['key'] in shared else ''}"
                for r in self.store.memories()
            ) or "No saved memories.")
        action, _, key = arg.partition(" ")
        key = key.strip()
        if action not in {"share", "unshare"} or not KEY.fullmatch(key):
            return self.invalid("Usage: /memory | /memory share KEY | /memory unshare KEY")
        if action == "share":
            if self.store.share(key):
                return Reply(f"Shared: {key}. It will be sent to the AI model with /ask and /plan.")
            return Reply("No such memory.")
        if self.store.unshare(key):
            # Earlier answers may repeat the value, so they must not be sent again.
            self.conversation.clear()
            return Reply(f"No longer shared: {key}. Session history cleared.")
        return Reply("That memory is not shared.")

    def _plan(self, arg: str) -> Reply:
        if not arg:
            return self.invalid("Usage: /plan GOAL | /plan show | /plan save")
        if arg in {"show", "save"}:
            if self.plan is None:
                return self.invalid("No plan in this session. Create one with /plan GOAL.")
            if arg == "show":
                return Reply(self.plan.render())
            ids = self.store.add_tasks([step.title for step in self.plan.steps])
            self.plan = None  # A second save would duplicate the tasks.
            return Reply("Plan saved as tasks: " + ", ".join(f"#{task_id}" for task_id in ids))
        if self.model is None:
            return self.invalid("AI model disabled. See README for opt-in configuration.")
        try:
            self.plan = parse_plan(
                self.model.ask(arg, system=system_prompt(self.settings, self.store, INSTRUCTIONS))
            )
        except ModelError as exc:
            return self.invalid(str(exc))
        return Reply(self.plan.render() + "\nNothing is saved yet. In this session, /plan save adds the steps as tasks.")

    def _context(self, arg: str) -> Reply:
        if not arg:
            shared = ", ".join(row["key"] for row in self.store.shared_memories()) or "none"
            state = "on" if self.conversation.enabled else "off"
            return Reply(
                f"Session history: {state} ({len(self.conversation)} turns held, never saved to disk)\n"
                f"Shared memories: {shared}"
            )
        if arg == "on":
            self.conversation.enabled = True
            return Reply("Session history on. Recent /ask questions and answers will be sent with the next /ask.")
        if arg == "off":
            self.conversation.enabled = False
            self.conversation.clear()
            return Reply("Session history off and cleared.")
        if arg == "clear":
            self.conversation.clear()
            return Reply("Session history cleared.")
        return self.invalid("Usage: /context | /context on | /context off | /context clear")

    def _settings(self, arg: str) -> Reply:
        if not arg:
            return Reply("\n".join(f"{name}: {self.settings.get(name)}" for name in DEFAULTS))
        name, _, value = arg.partition(" ")
        value = value.strip()
        if name not in DEFAULTS or not value:
            return self.invalid("Usage: /settings | /settings NAME VALUE (names: " + ", ".join(DEFAULTS) + ")")
        if value == "default":
            self.settings.reset(name)
            return Reply(f"{name}: {self.settings.get(name)}")
        try:
            return Reply(f"{name}: {self.settings.set(name, value)}")
        except ValueError as exc:
            return self.invalid(f"Not changed: {exc}.")
