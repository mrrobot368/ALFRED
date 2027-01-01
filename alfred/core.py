"""Explicit command routing; model output is never executed as a command."""

from dataclasses import dataclass
from datetime import datetime
import re

from .models import Model, ModelError
from .settings import DEFAULTS, SettingError, Settings
from .storage import Store

HELP = """Commands:
  /help                   Show commands
  /remember KEY VALUE     Save or update a memory
  /recall KEY             Read a memory
  /memory                 List saved memories
  /forget KEY             Remove a memory
  /task add TITLE          Add a task
  /task list               List tasks
  /task done ID            Mark a task complete
  /settings               Show settings
  /set KEY VALUE          Change name, persona or title
  /reset KEY              Restore a setting's default
  /time                   Show local date and time
  /ask QUESTION            Ask an explicitly enabled AI model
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

    @staticmethod
    def invalid(message):
        return Reply(message, error=True)

    def handle(self, text: str) -> Reply:
        text = text.strip()
        if len(text) > 8_000:
            return self.invalid("Input is too long (maximum 8,000 characters).")
        if not text:
            return Reply("At your service. Type /help for commands.")
        wake = f"hey {self.settings.get('name')}".casefold()
        if text.casefold() in {"hi", "hello", "hey alfred", "hey buddy wake", wake}:
            return Reply(self.settings.greeting())
        cmd, _, arg = text.partition(" ")
        cmd, arg = cmd.lower(), arg.strip()
        if not cmd.startswith("/"):
            return Reply("I am in command mode. Type /help, or use /ask with a configured AI model.")
        if cmd in {"/help", "/exit", "/time", "/memory", "/settings"} and arg:
            return self.invalid(f"Usage: {cmd}")
        if cmd == "/help":
            return Reply(HELP)
        if cmd == "/exit":
            return Reply(self.settings.farewell(), exit=True)
        if cmd == "/time":
            return Reply(datetime.now().astimezone().isoformat(timespec="seconds"))
        if cmd == "/remember":
            key, _, value = arg.partition(" ")
            value = value.strip()
            if not KEY.fullmatch(key) or not value:
                return self.invalid("Usage: /remember KEY VALUE (key: letters, digits, _ . -)")
            self.store.remember(key, value)
            return Reply(f"Remembered: {key}")
        if cmd in {"/recall", "/forget"}:
            if not KEY.fullmatch(arg):
                return self.invalid(f"Usage: {cmd} KEY")
            if cmd == "/recall":
                value = self.store.recall(arg)
                return Reply(value if value is not None else "No such memory.")
            return Reply("Memory removed." if self.store.forget(arg) else "No such memory.")
        if cmd == "/memory":
            rows = self.store.memories()
            return Reply("\n".join(f"{r['key']}: {r['value']}" for r in rows) or "No saved memories.")
        if cmd == "/settings":
            return Reply("\n".join(f"{key}: {self.settings.get(key)}" for key in DEFAULTS))
        if cmd in {"/set", "/reset"}:
            key, _, value = arg.partition(" ")
            key, value = key.lower(), value.strip()
            try:
                if cmd == "/set" and key and value:
                    return Reply(f"{key} set to: {self.settings.set(key, value)}")
                if cmd == "/reset" and key and not value:
                    self.settings.reset(key)
                    return Reply(f"{key} reset to: {self.settings.get(key)}")
            except SettingError as exc:
                return self.invalid(str(exc))
            return self.invalid("Usage: /set KEY VALUE | /reset KEY")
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
        if cmd == "/ask":
            if not arg:
                return self.invalid("Usage: /ask QUESTION")
            if self.model is None:
                return self.invalid("AI model disabled. See README for opt-in configuration.")
            try:
                style = self.settings.persona.style
                return Reply(self.model.ask(arg, style) if style else self.model.ask(arg))
            except ModelError as exc:
                return self.invalid(str(exc))
        return self.invalid("Unknown command. Type /help.")
