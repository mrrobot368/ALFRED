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
    parser.add_argument("--db", type=Path, default=os.getenv("ALFRED_DB") or None)
    parser.add_argument("--enable-llm", action="store_true", help="Allow /ask and /plan to send prompts to a configured model")
    parser.add_argument("--allow-remote-model", action="store_true", help="Permit an explicitly configured remote HTTPS model")
    parser.add_argument("--allow-remote-context", action="store_true", help="Also allow shared memory, title and opted-in history for remote model")
    parser.add_argument("--offline", action="store_true", help="Block all ALFRED network requests, including models and lookups")
    parser.add_argument("--local-only", action="store_true", help="Allow only a loopback model; block online skills")
    parser.add_argument("--audit", action="store_true", help="Keep a bounded local log of action categories and outcomes, never content")
    parser.add_argument("--command", "-c", help="Execute one explicit command and exit")
    parser.add_argument("--yes", action="store_true", help="Approve the --command action, such as a deletion")
    args = parser.parse_args(argv)
    if args.yes and args.command is None:
        parser.error("--yes needs --command")
    if args.offline and args.enable_llm:
        parser.error("--offline cannot be combined with --enable-llm")
    if args.local_only and args.allow_remote_model:
        parser.error("--local-only cannot be combined with --allow-remote-model")
    if args.allow_remote_model and not args.enable_llm:
        parser.error("--allow-remote-model needs --enable-llm")
    if args.allow_remote_context and not args.allow_remote_model:
        parser.error("--allow-remote-context needs --allow-remote-model")
    try:
        model = ChatModel.from_env(allow_remote=args.allow_remote_model) if args.enable_llm else None
        store = Store(args.db if args.db is not None else Path.home() / ".alfred" / "alfred.sqlite3")
    except ModelError as exc:
        print(safe_terminal(str(exc)), file=sys.stderr)
        return 1
    except (OSError, sqlite3.Error, ValueError, RuntimeError):
        print("ALFRED could not initialize. Check your database path and model configuration.", file=sys.stderr)
        return 1
    try:
        assistant = Alfred(store, model, offline=args.offline, local_only=args.local_only, remote_context=args.allow_remote_context, audit=args.audit)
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
        print(f"ALFRED v{__version__} | {assistant.network_status()}")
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
