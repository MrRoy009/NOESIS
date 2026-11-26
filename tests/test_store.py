import sqlite3
import pytest
from noesis.store import Store


def test_persistence_versions_and_immutable_history(tmp_path):
    db = tmp_path / "research.sqlite3"
    store = Store(db)
    first = store.save("rooms",{"id":"r","name":"First"})
    second = store.save("rooms",{"id":"r","name":"Second"})
    assert second["version"] == first["version"]+1
    event = store.event("run","output",{"content":"original"})
    with pytest.raises(sqlite3.IntegrityError):
        store.db.execute("UPDATE events SET type='tampered'")
    store.db.rollback()
    with pytest.raises(sqlite3.IntegrityError):
        store.db.execute("DELETE FROM events")
    store.db.rollback()
    assert store.events("run")[0]["data"]["content"] == "original"
    backup = store.backup()
    store.close()
    reopened = Store(db)
    assert reopened.get("rooms","r")["name"] == "Second"
    assert [v["name"] for v in reopened.versions("rooms","r")] == ["First","Second"]
    reopened.close()
    backup_store = Store(backup)
    assert backup_store.get("rooms","r")["name"] == "Second"
    backup_store.close()


def test_recovery_preserves_completed_outputs(tmp_path):
    store = Store(tmp_path/"db.sqlite3")
    store.save("runs",{"id":"run","status":"running","node_states":{"a":{"status":"completed","output":"retained"},"b":{"status":"running"}}})
    assert store.recover() == ["run"]
    result = store.get("runs","run")
    assert result["status"] == "interrupted"
    assert result["node_states"]["a"]["output"] == "retained"
    assert result["node_states"]["b"]["status"] == "interrupted"
    assert store.recover() == []
    store.close()


def test_json_snapshots_are_isolated(tmp_path):
    store = Store(tmp_path/"db.sqlite3")
    value = {"id":"a","nested":{"name":"original"}}
    store.save("agents",value)
    value["nested"]["name"] = "mutated"
    result = store.get("agents","a")
    result["nested"]["name"] = "read mutated"
    assert store.get("agents","a")["nested"]["name"] == "original"
    store.close()
