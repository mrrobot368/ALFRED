"""Local persistent memory, tasks and settings. No automatic conversation logging."""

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
                name TEXT PRIMARY KEY, value TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS training_log (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                day TEXT NOT NULL,
                kind TEXT NOT NULL CHECK (kind IN ('workout', 'lift')),
                name TEXT NOT NULL,
                note TEXT NOT NULL DEFAULT '',
                weight REAL, unit TEXT, reps INTEGER,
                previous_next TEXT  -- programme position to restore if removed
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

    def start_programme(self, programme: str):
        with self.db:
            self.db.executemany("INSERT OR REPLACE INTO settings VALUES (?, ?)",
                                [("training", programme), ("training_next", "0")])
            # Old positions mean nothing in the new programme.
            self.db.execute("UPDATE training_log SET previous_next=NULL")

    def trained_on(self, day: str) -> bool:
        return self.db.execute(
            "SELECT 1 FROM training_log WHERE kind='workout' AND day=? LIMIT 1", (day,)
        ).fetchone() is not None

    def log_workout(self, day: str, name: str, note: str, following: str):
        """Save a workout and move the programme on, together."""
        with self.db:
            self.db.execute(
                "INSERT INTO training_log(day, kind, name, note, previous_next) VALUES (?, 'workout', ?, ?,"
                " COALESCE((SELECT value FROM settings WHERE name='training_next'), '0'))",
                (day, name, note),
            )
            self.db.execute("INSERT OR REPLACE INTO settings VALUES ('training_next', ?)", (following,))

    def log_lift(self, day: str, name: str, weight: float, unit: str, reps: int):
        with self.db:
            self.db.execute(
                "INSERT INTO training_log(day, kind, name, weight, unit, reps) VALUES (?, 'lift', ?, ?, ?, ?)",
                (day, name, weight, unit, reps),
            )

    def training_log(self, limit: int):
        return list(self.db.execute("SELECT * FROM training_log ORDER BY id DESC LIMIT ?", (limit,)))

    def lifts(self, name: str):
        return list(self.db.execute(
            "SELECT * FROM training_log WHERE kind='lift' AND name=? ORDER BY id DESC", (name,)
        ))

    def delete_training(self, entry_id: int) -> bool:
        """Delete an entry. Removing a workout also moves the programme back."""
        with self.db:
            self.db.execute(
                "INSERT OR REPLACE INTO settings SELECT 'training_next', previous_next FROM training_log"
                " WHERE id=? AND previous_next IS NOT NULL", (entry_id,)
            )
            return self.db.execute("DELETE FROM training_log WHERE id=?", (entry_id,)).rowcount > 0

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
