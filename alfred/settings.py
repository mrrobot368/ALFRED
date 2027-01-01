"""Validated user settings. Settings change wording only, never permissions."""

from dataclasses import dataclass
import re

from .storage import Store


@dataclass(frozen=True)
class Persona:
    greeting: str
    farewell: str
    # Fixed public text added to the model's system instructions. Empty for default.
    style: str = ""


PERSONAS = {
    "butler": Persona("Hello{title}, how can I help you?", "Goodbye{comma_title}."),
    "friendly": Persona(
        "Hey{title}! What are we working on?", "See you soon{comma_title}!",
        "Use a warm, casual and encouraging tone.",
    ),
    "brief": Persona(
        "Ready{comma_title}.", "Bye{comma_title}.",
        "Answer in as few words as possible, without small talk.",
    ),
}
DEFAULTS = {"name": "ALFRED", "persona": "butler", "title": "sir"}
# Letters or digits, then single spaces, dots, apostrophes or hyphens between them.
LABEL = re.compile(r"[^\W_]+(?:[ .'-][^\W_]+)*")


class SettingError(ValueError):
    """A setting name or value is not allowed."""


def validate(key: str, value: str) -> str:
    """Return the normalized value, or raise SettingError."""
    if key not in DEFAULTS:
        raise SettingError(f"Unknown setting. Choose from: {', '.join(DEFAULTS)}.")
    if key == "persona":
        value = value.lower()
        if value not in PERSONAS:
            raise SettingError(f"Unknown persona. Choose from: {', '.join(PERSONAS)}.")
        return value
    if key == "title" and value.lower() == "none":
        return "none"
    if len(value) > 32 or not LABEL.fullmatch(value):
        raise SettingError(f"Invalid {key}: use up to 32 letters or digits, with single spaces or . ' - between.")
    return value


class Settings:
    def __init__(self, store: Store):
        self.store = store

    def get(self, key: str) -> str:
        value = self.store.setting(key)
        if value is None:
            return DEFAULTS[key]
        try:
            return validate(key, value)
        except SettingError:
            # A damaged or hand-edited value must not stop the assistant.
            return DEFAULTS[key]

    def set(self, key: str, value: str) -> str:
        value = validate(key, value)
        self.store.save_setting(key, value)
        return value

    def reset(self, key: str):
        if key not in DEFAULTS:
            raise SettingError(f"Unknown setting. Choose from: {', '.join(DEFAULTS)}.")
        self.store.delete_setting(key)

    @property
    def persona(self) -> Persona:
        return PERSONAS[self.get("persona")]

    def _say(self, template: str) -> str:
        title = self.get("title")
        if title == "none":
            return template.format(title="", comma_title="")
        return template.format(title=f" {title}", comma_title=f", {title}")

    def greeting(self) -> str:
        return self._say(self.persona.greeting)

    def farewell(self) -> str:
        return self._say(self.persona.farewell)
