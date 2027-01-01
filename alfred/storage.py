"""Local persistent memory, tasks and settings. No automatic conversation logging."""

from pathlib import Path
import os
import sqlite3
from datetime import datetime, timezone

AUDIT_LIMIT = 500
AUDIT_EVENTS = frozenset({"model_ask", "model_plan", "online_lookup", "delete"})
AUDIT_OUTCOMES = frozenset({"success", "failed", "blocked", "cancelled"})


class Store:
    def __init__(self, path: Path):
        path = path.expanduser()
        path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        # Create a private file on POSIX; existing paths remain user-managed.
        try:
            fd = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
        except FileExistsError:
            pass
        else:
            os.close(fd)
        self.db = sqlite3.connect(path)
        self.db.row_factory = sqlite3.Row
        self.db.executescript("""
            CREATE TABLE IF NOT EXISTS memory (
                key TEXT PRIMARY KEY, value TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS tasks (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                title TEXT NOT NULL,
                done INTEGER NOT NULL DEFAULT 0 CHECK (done IN (0, 1))
            );
            CREATE TABLE IF NOT EXISTS settings (
                name TEXT PRIMARY KEY, value TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS audit_log (
                id INTEGER PRIMARY KEY AUTOINCREMENT, occurred_at TEXT NOT NULL,
                event TEXT NOT NULL, outcome TEXT NOT NULL
            );
            -- Permission to share covers one exact value, so changing a memory
            -- revokes it. A separate table keeps v0.1 able to use this file.
            CREATE TABLE IF NOT EXISTS shared_memory (
                key TEXT PRIMARY KEY, value TEXT NOT NULL
            );
        """)
        self._migrate_settings()
        self._drop_stale_shares()

    def close(self):
        self.db.close()

    def _migrate_settings(self):
        """Upgrade the settings/persona branch schema without discarding values."""
        # Take a write lock before inspecting the schema so concurrent startups
        # cannot both attempt the same rename. SQLite DDL is transactional here.
        with self.db:
            self.db.execute("BEGIN IMMEDIATE")
            columns = {row["name"] for row in self.db.execute("PRAGMA table_info(settings)")}
            if "key" not in columns or "name" in columns:
                return

            self.db.execute('ALTER TABLE settings RENAME COLUMN "key" TO name')
            # Retain legacy name and persona rows, and translate known personas
            # into v0.3 tones only if an explicit tone was not already saved.
            self.db.execute("""
                INSERT OR IGNORE INTO settings(name, value)
                SELECT 'tone', CASE value
                    WHEN 'butler' THEN 'formal'
                    WHEN 'friendly' THEN 'friendly'
                    WHEN 'brief' THEN 'concise'
                END
                FROM settings
                WHERE name = 'persona' AND value IN ('butler', 'friendly', 'brief')
            """)

    def _drop_stale_shares(self):
        with self.db:
            self.db.execute(
                "DELETE FROM shared_memory WHERE NOT EXISTS (SELECT 1 FROM memory"
                " WHERE memory.key=shared_memory.key AND memory.value=shared_memory.value)"
            )

    def remember(self, key: str, value: str):
        with self.db:
            self.db.execute(
                "INSERT INTO memory VALUES (?, ?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",
                (key, value),
            )
            self.db.execute("DELETE FROM shared_memory WHERE key=? AND value<>?", (key, value))

    def recall(self, key: str):
        row = self.db.execute("SELECT value FROM memory WHERE key=?", (key,)).fetchone()
        return row["value"] if row else None

    def memories(self):
        return list(self.db.execute("SELECT key, value FROM memory ORDER BY key"))

    def forget(self, key: str) -> bool:
        with self.db:
            self.db.execute("DELETE FROM shared_memory WHERE key=?", (key,))
            return self.db.execute("DELETE FROM memory WHERE key=?", (key,)).rowcount > 0

    def share(self, key: str) -> bool:
        with self.db:
            return self.db.execute(
                "INSERT OR REPLACE INTO shared_memory SELECT key, value FROM memory WHERE key=?", (key,)
            ).rowcount > 0

    def unshare(self, key: str) -> bool:
        with self.db:
            return self.db.execute("DELETE FROM shared_memory WHERE key=?", (key,)).rowcount > 0

    def shared_memories(self):
        return list(self.db.execute(
            "SELECT key, value FROM memory JOIN shared_memory USING (key, value) ORDER BY key"
        ))

    def setting(self, name: str):
        row = self.db.execute("SELECT value FROM settings WHERE name=?", (name,)).fetchone()
        return row["value"] if row else None

    def save_setting(self, name: str, value: str):
        with self.db:
            self.db.execute("INSERT OR REPLACE INTO settings VALUES (?, ?)", (name, value))

    def delete_setting(self, name: str):
        with self.db:
            self.db.execute("DELETE FROM settings WHERE name=?", (name,))

    def add_task(self, title: str) -> int:
        return self.add_tasks([title])[0]

    def add_tasks(self, titles) -> list[int]:
        """Add all the tasks, or none if one fails."""
        with self.db:
            return [
                self.db.execute("INSERT INTO tasks(title) VALUES (?)", (title,)).lastrowid
                for title in titles
            ]

    def tasks(self):
        return list(self.db.execute("SELECT id, title, done FROM tasks ORDER BY done, id"))

    def complete_task(self, task_id: int) -> bool:
        with self.db:
            return self.db.execute("UPDATE tasks SET done=1 WHERE id=?", (task_id,)).rowcount > 0

    def audit(self, event: str, outcome: str):
        """Bounded metadata only: never a prompt, response, key, URL or value."""
        if event not in AUDIT_EVENTS or outcome not in AUDIT_OUTCOMES:
            raise ValueError("Unknown audit event or outcome.")
        with self.db:
            self.db.execute(
                "INSERT INTO audit_log(occurred_at, event, outcome) VALUES (?, ?, ?)",
                (datetime.now(timezone.utc).isoformat(timespec="seconds"), event, outcome),
            )
            self.db.execute(
                "DELETE FROM audit_log WHERE id NOT IN "
                "(SELECT id FROM audit_log ORDER BY id DESC LIMIT ?)", (AUDIT_LIMIT,)
            )

    def audit_entries(self):
        return list(self.db.execute(
            "SELECT occurred_at, event, outcome FROM audit_log ORDER BY id DESC LIMIT 20"
        ))

    def clear_audit(self):
        with self.db:
            self.db.execute("DELETE FROM audit_log")
