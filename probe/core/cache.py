"""SQLite cache of model replies, keyed by a hash of task, prompt and model."""

import hashlib
import json
import sqlite3
from pathlib import Path


def prompt_key(task_name: str, system: str, user: str) -> str:
    """Hash of the prompt alone (model-independent); used by demo mode."""
    return hashlib.sha256(f"{task_name}\x00{system}\x00{user}".encode()).hexdigest()


def cache_key(task_name: str, system: str, user: str, model: str) -> str:
    """Cache key: sha256(task_name + system + user + model)."""
    return hashlib.sha256(f"{task_name}\x00{system}\x00{user}\x00{model}".encode()).hexdigest()


class Cache:
    """Tiny key-value store for validated model replies (raw JSON text)."""

    def __init__(self, path: str = ":memory:") -> None:
        if path != ":memory:":
            Path(path).parent.mkdir(parents=True, exist_ok=True)
        self._conn = sqlite3.connect(path, check_same_thread=False)
        self._conn.execute(
            "CREATE TABLE IF NOT EXISTS replies ("
            "key TEXT PRIMARY KEY, prompt_key TEXT NOT NULL, model TEXT NOT NULL, "
            "response TEXT NOT NULL)"
        )
        self._conn.execute("CREATE INDEX IF NOT EXISTS idx_prompt ON replies(prompt_key)")
        self._conn.commit()

    def get(self, key: str) -> str | None:
        """Return the cached reply for an exact key, or None."""
        row = self._conn.execute("SELECT response FROM replies WHERE key=?", (key,)).fetchone()
        return row[0] if row else None

    def get_by_prompt(self, pkey: str) -> str | None:
        """Return any cached reply for this prompt regardless of model."""
        row = self._conn.execute(
            "SELECT response FROM replies WHERE prompt_key=? LIMIT 1", (pkey,)
        ).fetchone()
        return row[0] if row else None

    def put(self, key: str, pkey: str, model: str, response: str) -> None:
        """Store a reply, replacing any previous value for the key."""
        self._conn.execute(
            "INSERT OR REPLACE INTO replies(key, prompt_key, model, response) VALUES (?,?,?,?)",
            (key, pkey, model, response),
        )
        self._conn.commit()

    def __len__(self) -> int:
        return self._conn.execute("SELECT COUNT(*) FROM replies").fetchone()[0]

    def export_json(self, path: str) -> int:
        """Write all entries to a JSON file (used to build the committed demo cache)."""
        rows = self._conn.execute("SELECT key, prompt_key, model, response FROM replies").fetchall()
        data = [{"key": k, "prompt_key": p, "model": m, "response": r} for k, p, m, r in rows]
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        Path(path).write_text(json.dumps(data, indent=1), encoding="utf-8")
        return len(data)

    def import_json(self, path: str) -> int:
        """Load entries from a JSON file produced by export_json. Missing file loads nothing."""
        p = Path(path)
        if not p.exists():
            return 0
        data = json.loads(p.read_text(encoding="utf-8"))
        for row in data:
            self.put(row["key"], row["prompt_key"], row["model"], row["response"])
        return len(data)

    def close(self) -> None:
        self._conn.close()
