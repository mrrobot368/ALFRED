"""Interactive and one-shot command-line entry points."""

import argparse
import os
from pathlib import Path
import sqlite3
import sys
import unicodedata

from . import __version__
from .core import Alfred
from .models import ChatModel, ModelError
from .storage import Store


def safe_terminal(text: str) -> str:
    # Remove control/format characters that could issue terminal commands or
    # obscure output. Preserve normal newlines and tabs for readable text.
    return "".join(
        ch if ch in "\n\t" or unicodedata.category(ch) not in {"Cc", "Cf"} else "?"
        for ch in text
    )


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(prog="alfred", description="Local-first personal assistant")
    parser.add_argument("--version", action="version", version=__version__)
    parser.add_argument("--db", type=Path, default=Path(os.getenv("ALFRED_DB", str(Path.home() / ".alfred" / "alfred.sqlite3"))))
    parser.add_argument("--enable-llm", action="store_true", help="Allow /ask and /plan to send prompts to a configured model")
    parser.add_argument("--command", "-c", help="Execute one explicit command and exit")
    parser.add_argument("--yes", action="store_true", help="Approve the --command action, such as a deletion")
    args = parser.parse_args(argv)
    if args.yes and args.command is None:
        parser.error("--yes needs --command")
    try:
        model = ChatModel.from_env() if args.enable_llm else None
        store = Store(args.db)
    except (ModelError, OSError, sqlite3.Error, ValueError):
        print("ALFRED could not initialize. Check your database path and model configuration.", file=sys.stderr)
        return 1
    try:
        assistant = Alfred(store, model)
        if args.command is not None:
            reply = assistant.handle(args.command)
            if assistant.pending:
                if not args.yes:
                    print(safe_terminal(f"{assistant.pending.question} Nothing was done. Add --yes to approve."),
                          file=sys.stderr)
                    return 2
                reply = assistant.handle("yes")
            print(safe_terminal(reply.text), file=sys.stderr if reply.error else sys.stdout)
            return 2 if reply.error else 0
        print(f"ALFRED v{__version__} | {'AI enabled for /ask and /plan' if model else 'Offline'}")
        print(safe_terminal(assistant.greeting()) + " Type /help.")
        while True:
            try:
                text = input("You > ")
            except (EOFError, KeyboardInterrupt):
                print("\n" + safe_terminal(assistant.farewell()))
                return 0
            reply = assistant.handle(text)
            print("ALFRED > " + safe_terminal(reply.text))
            if reply.exit:
                return 0
    except (OSError, sqlite3.Error):
        print("Local storage operation failed.", file=sys.stderr)
        return 1
    finally:
        store.close()


if __name__ == "__main__":
    raise SystemExit(main())
