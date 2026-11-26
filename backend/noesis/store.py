"""Transactional JSON entities and an append-only, versioned SQLite audit trail."""
from __future__ import annotations

import json
import sqlite3
import threading
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


def now() -> str:
    return datetime.now(timezone.utc).isoformat()


class Store:
    def __init__(self, path: str | Path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.lock = threading.RLock()
        self.db = sqlite3.connect(str(path), check_same_thread=False, timeout=10)
        self.db.row_factory = sqlite3.Row
        self.db.execute("PRAGMA journal_mode=WAL")
        self.db.execute("PRAGMA foreign_keys=ON")
        self.migrate()

    def migrate(self):
        with self.lock, self.db:
            version = self.db.execute("PRAGMA user_version").fetchone()[0]
            if version > 1:
                raise RuntimeError("Database is newer than this NOESIS version. Upgrade the application.")
            if version < 1:
                self.db.executescript("""
                    CREATE TABLE entities (kind TEXT NOT NULL, id TEXT NOT NULL, data TEXT NOT NULL, PRIMARY KEY(kind,id));
                    CREATE TABLE versions (kind TEXT NOT NULL,id TEXT NOT NULL,version INTEGER NOT NULL,data TEXT NOT NULL,PRIMARY KEY(kind,id,version));
                    CREATE TABLE events (id INTEGER PRIMARY KEY AUTOINCREMENT,run_id TEXT NOT NULL,type TEXT NOT NULL,timestamp TEXT NOT NULL,data TEXT NOT NULL);
                    CREATE INDEX events_run ON events(run_id,id);
                    CREATE TRIGGER events_no_update BEFORE UPDATE ON events BEGIN SELECT RAISE(ABORT,'Audit events are immutable'); END;
                    CREATE TRIGGER events_no_delete BEFORE DELETE ON events BEGIN SELECT RAISE(ABORT,'Audit events are immutable'); END;
                    CREATE TRIGGER versions_no_update BEFORE UPDATE ON versions BEGIN SELECT RAISE(ABORT,'Versions are immutable'); END;
                    PRAGMA user_version=1;
                """)

    def get(self, kind: str, id: str) -> dict:
        with self.lock:
            row = self.db.execute("SELECT data FROM entities WHERE kind=? AND id=?", (kind, id)).fetchone()
        if row is None:
            raise KeyError(f"{kind}/{id} not found")
        return json.loads(row[0])

    def list(self, kind: str) -> list[dict]:
        with self.lock:
            rows = self.db.execute("SELECT data FROM entities WHERE kind=? ORDER BY rowid", (kind,)).fetchall()
        return [json.loads(row[0]) for row in rows]

    def save(self, kind: str, data: dict) -> dict:
        value = json.loads(json.dumps(data, allow_nan=False))
        value["id"] = value.get("id") or uuid.uuid4().hex
        with self.lock, self.db:
            row = self.db.execute("SELECT data FROM entities WHERE kind=? AND id=?", (kind, value["id"])).fetchone()
            prior = json.loads(row[0]) if row else {}
            latest = self.db.execute("SELECT MAX(version) FROM versions WHERE kind=? AND id=?", (kind, value["id"])).fetchone()[0] or 0
            value.update(created_at=prior.get("created_at", now()), updated_at=now(), version=max(latest,prior.get("version",0)) + 1)
            serialized = json.dumps(value, ensure_ascii=False, allow_nan=False)
            self.db.execute("INSERT INTO entities VALUES(?,?,?) ON CONFLICT(kind,id) DO UPDATE SET data=excluded.data", (kind,value["id"],serialized))
            # Runs have their own immutable events; snapshot versions would duplicate all messages per stream chunk.
            if kind != "runs":
                self.db.execute("INSERT INTO versions VALUES(?,?,?,?)", (kind,value["id"],value["version"],serialized))
        return value

    def delete(self, kind: str, id: str):
        with self.lock, self.db:
            result = self.db.execute("DELETE FROM entities WHERE kind=? AND id=?", (kind,id))
            if not result.rowcount:
                raise KeyError(f"{kind}/{id} not found")

    def event(self, run_id: str, type: str, data: dict) -> dict:
        timestamp = now()
        serialized = json.dumps(data, ensure_ascii=False, allow_nan=False)
        with self.lock, self.db:
            cur = self.db.execute("INSERT INTO events(run_id,type,timestamp,data) VALUES(?,?,?,?)", (run_id,type,timestamp,serialized))
            return {"id":cur.lastrowid,"run_id":run_id,"type":type,"timestamp":timestamp,"data":json.loads(serialized)}

    def events(self, run_id: str, after: int = 0) -> list[dict]:
        with self.lock:
            rows = self.db.execute("SELECT * FROM events WHERE run_id=? AND id>? ORDER BY id LIMIT 5000", (run_id,after)).fetchall()
        return [{**dict(row),"data":json.loads(row["data"])} for row in rows]

    def versions(self, kind: str, id: str) -> list[dict]:
        with self.lock:
            rows = self.db.execute("SELECT data FROM versions WHERE kind=? AND id=? ORDER BY version", (kind,id)).fetchall()
        return [json.loads(row[0]) for row in rows]

    def recover(self) -> list[str]:
        recovered = []
        for run in self.list("runs"):
            if run.get("status") == "running":
                run["status"] = "interrupted"
                for state in run.get("node_states", {}).values():
                    if state.get("status") == "running":
                        state.update(status="interrupted", error="Server stopped during request. Usage may have been incurred; resolve explicitly.")
                self.save("runs",run)
                self.event(run["id"],"recovery",{"message":"Interrupted run paused; completed outputs retained."})
                recovered.append(run["id"])
        return recovered

    def backup(self) -> Path:
        folder = self.path.parent / "backups"
        folder.mkdir(exist_ok=True)
        target = folder / f"noesis-{datetime.now(timezone.utc).strftime('%Y%m%d-%H%M%S')}-{uuid.uuid4().hex[:6]}.sqlite3"
        with self.lock, sqlite3.connect(target) as backup:
            self.db.backup(backup)
        return target

    def close(self):
        with self.lock:
            self.db.close()
