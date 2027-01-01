"""Explicit command routing; model output is never executed as a command."""

from collections.abc import Callable
from dataclasses import dataclass, replace
from datetime import datetime
import re

from . import permissions, recipes, weather
from .context import Conversation, system_prompt
from .models import ChatModel, Model, ModelError
from .permissions import Action, Request
from .planning import INSTRUCTIONS, Plan, parse_plan
from .settings import DEFAULTS, Settings
from .storage import Store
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
  /privacy                Explain network, context and audit settings
  /audit                  Show recent metadata-only audit events
  /audit clear            Delete the audit log (asks first)
  /exit                   End the session"""

KEY = re.compile(r"[a-zA-Z0-9_.-]{1,64}")


@dataclass(frozen=True)
class Reply:
    text: str
    exit: bool = False
    error: bool = False


class Alfred:
    def __init__(self, store: Store, model: Model | None = None, *, offline=False, local_only=False, remote_context=False, audit=False):
        self.store = store
        self.model = model
        self.offline = offline
        self.local_only = local_only or offline
        self.audit_enabled = audit
        self.remote = isinstance(model, ChatModel) and model.is_remote
        self.context_allowed = not self.remote or remote_context
        self.model_blocked = offline or (local_only and self.remote)
        self.settings = Settings(store)
        self.conversation = Conversation()
        self.plan: Plan | None = None
        self.pending: Request | None = None

    def network_status(self) -> str:
        if self.offline:
            return "Offline — all network requests blocked"
        if self.local_only:
            return "Local-only — remote network requests blocked; " + (
                "local AI enabled" if self.model is not None and not self.model_blocked else "AI disabled"
            )
        if self.model is None:
            return "AI disabled; explicit weather and recipe lookups available"
        return ("Remote" if self.remote else "Local") + " AI enabled; explicit online lookups available"

    def _audit(self, event: str, outcome: str):
        if self.audit_enabled:
            self.store.audit(event, outcome)

    def _privacy(self) -> Reply:
        mode = "none" if self.model is None or self.model_blocked else ("remote" if self.remote else "local")
        context = "blocked" if not self.context_allowed or mode == "none" else "eligible with opt-in"
        return Reply(
            f"{self.network_status()}\n"
            f"Model: {mode}" + (f" ({self.model.provider})" if mode != "none" and isinstance(self.model, ChatModel) else "") + "\n"
            f"Shared memory, title and session history: {context}\n"
            "Only explicit prompts and tone are sent when context is blocked. "
            "Tasks are not automatically sent.\n"
            f"Local audit recording: {'on' if self.audit_enabled else 'off'} (metadata only; 500 events maximum)\n"
            "Local SQLite data is not encrypted. ALFRED never executes model output."
        )

    def _clear_audit(self) -> str:
        self.store.clear_audit()
        return "Audit log cleared."

    def _audit_command(self, arg: str) -> Reply:
        if arg == "clear":
            return self._request(Action.DELETE, "Clear the local audit log?", self._clear_audit)
        if arg:
            return self.invalid("Usage: /audit | /audit clear")
        rows = self.store.audit_entries()
        return Reply("\n".join(f"{r['occurred_at']} {r['event']} {r['outcome']}" for r in rows) or "No audit events.")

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
            result = pending.run()
            # Audit clearing deliberately leaves the log empty.
            if pending.run != self._clear_audit:
                self._audit("delete", "success")
            return Reply(result)
        self._audit("delete", "cancelled")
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
        if cmd in {"/help", "/exit", "/time", "/permissions", "/privacy"} and arg:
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
        if cmd == "/privacy":
            return self._privacy()
        if cmd == "/audit":
            return self._audit_command(arg)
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
            if self.model_blocked or self.model is None:
                self._audit("model_ask", "blocked")
                return self.invalid("AI model disabled. See README for opt-in configuration.")
            turns = int(self.settings.get("turns"))
            history = self.conversation.messages(turns) if self.context_allowed and self.conversation.enabled else []
            try:
                answer = self.model.ask(
                    arg, system=system_prompt(self.settings, self.store, include_context=self.context_allowed), history=history
                )
            except ModelError as exc:
                self._audit("model_ask", "failed")
                return self.invalid(str(exc))
            self._audit("model_ask", "success")
            if self.context_allowed:
                self.conversation.add(arg, answer, turns)
            return Reply(answer)
        if cmd == "/plan":
            return self._plan(arg)
        if cmd == "/context":
            return self._context(arg)
        if cmd == "/settings":
            return self._settings(arg)
        return self.invalid("Unknown command. Type /help.")

    def _lookup(self, run: Callable[[], str]) -> Reply:
        if self.local_only:
            self._audit("online_lookup", "blocked")
            return self.invalid("Network lookups are blocked by the selected privacy mode.")
        try:
            result = self._request(Action.LOOKUP, "Look this up online?", run)
        except LookupFailed as exc:
            self._audit("online_lookup", "failed")
            return self.invalid(str(exc))
        self._audit("online_lookup", "success")
        return result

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
                return Reply(f"Shared: {key}. It can be sent with /ask and /plan unless context is blocked by privacy policy.")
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
        if self.model_blocked or self.model is None:
            self._audit("model_plan", "blocked")
            return self.invalid("AI model disabled. See README for opt-in configuration.")
        try:
            self.plan = parse_plan(
                self.model.ask(arg, system=system_prompt(self.settings, self.store, INSTRUCTIONS, include_context=self.context_allowed))
            )
        except ModelError as exc:
            self._audit("model_plan", "failed")
            return self.invalid(str(exc))
        self._audit("model_plan", "success")
        return Reply(self.plan.render() + "\nNothing is saved yet. In this session, /plan save adds the steps as tasks.")

    def _context(self, arg: str) -> Reply:
        if not arg:
            shared = ", ".join(row["key"] for row in self.store.shared_memories()) or "none"
            state = "on" if self.conversation.enabled else "off"
            return Reply(
                f"Session history: {state} ({len(self.conversation)} turns held, never saved to disk)\n"
                f"Shared memories: {shared}" + (" (blocked from remote model)" if not self.context_allowed else "")
            )
        if arg == "on":
            if not self.context_allowed:
                return self.invalid("Remote conversation context is blocked. Explicitly enable --allow-remote-context at startup.")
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
