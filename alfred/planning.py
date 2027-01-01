"""Structured plans: strict parsing of untrusted model text. Nothing is executed."""

from dataclasses import dataclass
import json

from .models import ModelError

MAX_STEPS = 10
MAX_TEXT = 300

INSTRUCTIONS = (
    "Create a practical plan for the goal in the user's message. "
    "Reply with one JSON object only, without any other text, in this form: "
    '{"summary": "one sentence", "steps": [{"title": "short action", "detail": "one sentence"}]}. '
    f"Use 2 to {MAX_STEPS} steps, in the order they should be done."
)


@dataclass(frozen=True)
class Step:
    title: str
    detail: str = ""


@dataclass(frozen=True)
class Plan:
    summary: str
    steps: tuple[Step, ...]

    def render(self) -> str:
        lines = [f"Plan: {self.summary}"]
        for number, step in enumerate(self.steps, 1):
            lines.append(f"{number}. {step.title}")
            if step.detail:
                lines.append(f"   {step.detail}")
        return "\n".join(lines)


def _text(value, *, required: bool) -> str:
    if value is None and not required:
        return ""
    if not isinstance(value, str):
        raise ValueError("expected text")
    value = " ".join(value.split())
    if (required and not value) or len(value) > MAX_TEXT:
        raise ValueError("text is empty or too long")
    return value


def parse_plan(raw: str) -> Plan:
    """Turn a model reply into a Plan, or raise ModelError if it does not fit."""
    try:
        # Models often wrap JSON in a code fence or a short introduction.
        data, _ = json.JSONDecoder().raw_decode(raw, raw.index("{"))
        steps = data["steps"]
        if not isinstance(steps, list) or not 1 <= len(steps) <= MAX_STEPS:
            raise ValueError("wrong number of steps")
        return Plan(
            summary=_text(data["summary"], required=True),
            steps=tuple(
                Step(_text(step["title"], required=True), _text(step.get("detail"), required=False))
                for step in steps
            ),
        )
    except (ValueError, KeyError, TypeError, AttributeError, RecursionError) as exc:
        raise ModelError("The model did not return a usable plan. Try again or rephrase the goal.") from exc
