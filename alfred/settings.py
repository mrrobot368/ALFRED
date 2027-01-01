"""User-configurable persona settings with strict validation."""

from .storage import Store

TONES = {
    "concise": "Be brief and direct.",
    "friendly": "Be warm and conversational.",
    "formal": "Be polite and formal, like a professional butler.",
    "detailed": "Explain your reasoning and give useful detail.",
}
MAX_TURNS = 20
DEFAULTS = {"title": "sir", "tone": "concise", "turns": "6", "city": "none", "units": "metric"}


def _title(value: str) -> str:
    # The title is placed in the model's system prompt, so keep it to a short name.
    value = " ".join(value.split())
    if not 0 < len(value) <= 32 or not all(ch.isalpha() or ch in " .'-" for ch in value):
        raise ValueError("title must be 1-32 letters, spaces or . ' - (use none for no title)")
    return "none" if value.casefold() == "none" else value


def _tone(value: str) -> str:
    value = value.lower()
    if value not in TONES:
        raise ValueError("tone must be one of: " + ", ".join(TONES))
    return value


def _turns(value: str) -> str:
    if not (value.isascii() and value.isdigit() and len(value) <= 2 and 1 <= int(value) <= MAX_TURNS):
        raise ValueError(f"turns must be a number from 1 to {MAX_TURNS}")
    return str(int(value))


def _city(value: str) -> str:
    value = " ".join(value.split())
    if not 0 < len(value) <= 100 or not value.isprintable():
        raise ValueError("city must be 1-100 characters (use none for no city)")
    return "none" if value.casefold() == "none" else value


def _units(value: str) -> str:
    value = value.lower()
    if value not in {"metric", "imperial"}:
        raise ValueError("units must be metric or imperial")
    return value


VALIDATORS = {"title": _title, "tone": _tone, "turns": _turns, "city": _city, "units": _units}


class Settings:
    def __init__(self, store: Store):
        self.store = store

    def get(self, name: str) -> str:
        value = self.store.setting(name)
        if value is None:
            return DEFAULTS[name]
        try:
            return VALIDATORS[name](value)
        except ValueError:
            # The database is user-editable; ignore values we would not accept.
            return DEFAULTS[name]

    def set(self, name: str, value: str) -> str:
        """Validate and save a setting. Raises ValueError with a readable reason."""
        value = VALIDATORS[name](value)
        self.store.save_setting(name, value)
        return value

    def reset(self, name: str):
        self.store.delete_setting(name)

    def address(self) -> str:
        """The title as a suffix, such as " sir", or nothing."""
        title = self.get("title")
        return "" if title == "none" else f" {title}"
