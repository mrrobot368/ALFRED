"""Which actions need the user's approval. The rules are fixed in code, not settings."""

from collections.abc import Callable
from dataclasses import dataclass
from enum import Enum


class Action(Enum):
    SPEND = "Spend money"
    SEND = "Send a message"
    DELETE = "Delete anything"
    LOOKUP = "Look up weather or recipes"
    DRAFT = "Write text without sending it"


# Everything that is not listed here needs approval, including future actions.
ALLOWED = frozenset({Action.LOOKUP, Action.DRAFT})


def needs_approval(action: Action) -> bool:
    return action not in ALLOWED


def describe() -> str:
    return "\n".join(
        f"{action.value}: {'asks you first' if needs_approval(action) else 'allowed'}" for action in Action
    )


@dataclass(frozen=True)
class Request:
    """One exact action waiting for the user's answer."""

    action: Action
    question: str
    run: Callable[[], str]
