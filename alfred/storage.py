"""Local persistent memory and tasks. No automatic conversation logging."""

from pathlib import Path
import os
import sqlite3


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
                key TEXT PRIMARY KEY, value TEXT NOT NULL
            );
        """)

    def close(self):
        self.db.close()

    def remember(self, key: str, value: str):
        with self.db:
            self.db.execute(
                "INSERT INTO memory VALUES (?, ?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",
                (key, value),
            )

    def recall(self, key: str):
        row = self.db.execute("SELECT value FROM memory WHERE key=?", (key,)).fetchone()
        return row["value"] if row else None

    def memories(self):
        return list(self.db.execute("SELECT key, value FROM memory ORDER BY key"))

    def forget(self, key: str) -> bool:
        with self.db:
            return self.db.execute("DELETE FROM memory WHERE key=?", (key,)).rowcount > 0

    def setting(self, key: str):
        row = self.db.execute("SELECT value FROM settings WHERE key=?", (key,)).fetchone()
        return row["value"] if row else None

    def save_setting(self, key: str, value: str):
        with self.db:
            self.db.execute(
                "INSERT INTO settings VALUES (?, ?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",
                (key, value),
            )

    def delete_setting(self, key: str):
        with self.db:
            self.db.execute("DELETE FROM settings WHERE key=?", (key,))

    def add_task(self, title: str) -> int:
        with self.db:
            cursor = self.db.execute("INSERT INTO tasks(title) VALUES (?)", (title,))
            return cursor.lastrowid

    def tasks(self):
        return list(self.db.execute("SELECT id, title, done FROM tasks ORDER BY done, id"))

    def complete_task(self, task_id: int) -> bool:
        with self.db:
            return self.db.execute("UPDATE tasks SET done=1 WHERE id=?", (task_id,)).rowcount > 0
