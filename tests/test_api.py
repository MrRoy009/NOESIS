import time
import pytest
from fastapi.testclient import TestClient
from noesis.app import create_app


class MemorySecrets:
    def __init__(self): self.values = {}
    def get(self,id): return self.values.get(id,{"api_key":"","headers":{}})
    def has(self,id): return bool(self.get(id)["api_key"])
    def set(self,id,api_key=None,secret_headers=None):
        prior = self.get(id)
        self.values[id] = {"api_key":prior["api_key"] if api_key is None else api_key,"headers":prior["headers"] if secret_headers is None else secret_headers}
    def delete(self,id): self.values.pop(id,None)


@pytest.fixture
def client(tmp_path):
    app = create_app(tmp_path,testing=True,secrets=MemorySecrets())
    with TestClient(app) as client:
        yield client


def wait_run(client,id):
    for _ in range(100):
        run = client.get(f"/api/runs/{id}").json()
        if run["status"] != "running":
            return run
        time.sleep(0.03)
    raise AssertionError("run did not settle")


def test_start_without_credentials_and_demo_hybrid(client):
    assert client.get("/api/health").json()["status"] == "ok"
    state = client.get("/api/state").json()
    assert len(state["agents"]) >= 3 and len(state["runs"]) == 0
    assert client.post("/api/providers/demo/test",json={}).status_code == 200
    assert client.post("/api/workflows/hybrid/validate",json={}).json()["valid"]
    response = client.post("/api/runs",json={"workflow_id":"hybrid","objective":"Compare two falsifiable hypotheses about a simple pendulum."})
    assert response.status_code == 202,response.text
    run = wait_run(client,response.json()["id"])
    assert run["status"] == "waiting",run
    pending = next(a for a in run["approvals"] if a["status"] == "pending")
    approved = client.post(f"/api/runs/{run['id']}/approve",json={"edge_id":pending["edge_id"]})
    assert approved.status_code == 200,approved.text
    run = wait_run(client,run["id"])
    assert run["status"] == "completed",run
    assert run["judge_packet"] and run["verdict"]
    assert run["usage"]["judge_input_tokens"] > 0
    assert run["usage"]["input_tokens"] > run["usage"]["judge_input_tokens"]
    assert run["usage"]["cost"] == 0
    exported = client.get(f"/api/runs/{run['id']}/export").json()
    assert exported["events"] and len(exported["run"]["messages"]) >= 4


def test_create_three_independent_agents_and_persist_roles(client):
    for i,role in enumerate(("researcher","reviewer","judge")):
        res = client.post("/api/agents",json={"name":f"Specialist {i}","provider_id":"demo","role":role,"instructions":f"Independent instructions {i}","model":f"demo-{i}"})
        assert res.status_code == 201,res.text
    values = client.get("/api/agents").json()[-3:]
    assert len({v["id"] for v in values}) == 3
    assert len({v["model"] for v in values}) == 3
    assert len({v["instructions"] for v in values}) == 3


def test_provider_keys_never_reach_database_or_exports(client):
    res = client.post("/api/providers",json={"name":"Test remote","protocol":"openai","base_url":"https://example.com/v1","model":"test","api_key":"TEST-PRIVATE-KEY","secret_headers":{"X-API-Key":"TEST-HEADER-SECRET"}})
    assert res.status_code == 201,res.text
    value = res.json()
    assert value["has_api_key"] and "TEST-PRIVATE-KEY" not in res.text
    assert "TEST-PRIVATE-KEY" not in client.get("/api/export").text
    assert "TEST-HEADER-SECRET" not in client.get("/api/export").text
    assert "api_key" not in client.app.state.store.get("providers",value["id"])
    update = {**value,"name":"Renamed","api_key":""}
    assert client.put(f"/api/providers/{value['id']}",json=update).status_code == 200
    assert client.app.state.secrets.get(value["id"])["api_key"] == "TEST-PRIVATE-KEY"
    assert client.delete(f"/api/providers/{value['id']}/key").status_code == 200


def test_privacy_and_free_mode_block_provider_checks(client):
    res = client.post("/api/providers",json={"name":"Remote","protocol":"openai","base_url":"https://example.com/v1","model":"paid","input_price":1,"output_price":2}).json()
    id = res["id"]
    assert client.post(f"/api/providers/{id}/test",json={"allow_external":True}).status_code == 400
    assert client.post(f"/api/providers/{id}/models",json={"allow_external":True}).status_code == 400
    assert client.put("/api/settings",json={"local_only":False}).status_code == 200
    assert client.post(f"/api/providers/{id}/test",json={"allow_external":True}).status_code == 400


def test_local_security_and_validation(client):
    assert client.get("/api/state",headers={"host":"evil.example"}).status_code == 403
    assert client.post("/api/backup",json={},headers={"origin":"https://evil.example"}).status_code == 403
    assert client.get("/api/state",headers={"sec-fetch-site":"cross-site"}).status_code == 403
    assert client.post("/api/agents",content="{}",headers={"content-type":"text/plain"}).status_code == 415
    res = client.post("/api/providers",json={"name":"Bad","base_url":"https://user:secret@example.com","api_key":"TEST-HIDDEN"})
    assert res.status_code == 422 and "TEST-HIDDEN" not in res.text
    assert client.post("/api/providers",json={"name":"Bad","custom_headers":{"Authorization":"TEST-HIDDEN"}}).status_code == 400
    assert client.delete("/api/agents/judge").status_code == 409
    assert client.post("/api/rooms",json={"id":"laboratory","name":"Overwrite"}).status_code == 409
    assert client.get("/api/not-a-route").status_code == 404


def test_knowledge_room_isolation_backup_and_versions(client):
    other = client.post("/api/rooms",json={"name":"Other room"}).json()
    for room,title in (("laboratory","Pendulum evidence"),(other["id"],"Private pendulum")):
        assert client.post("/api/knowledge",json={"room_id":room,"title":title,"content":"Measured period with uncertainty"}).status_code == 201
    assert client.get("/api/knowledge/search",params={"q":"pendulum"}).status_code == 400
    results = client.get("/api/knowledge/search",params={"q":"pendulum","room_id":"laboratory"}).json()
    assert len(results)==1 and results[0]["title"]=="Pendulum evidence"
    room = client.get("/api/rooms").json()[0]
    assert client.put("/api/rooms/laboratory",json={**room,"name":"Updated Lab"}).status_code == 200
    assert len(client.get("/api/rooms/laboratory/versions").json()) == 2
    assert client.post("/api/backup",json={}).status_code == 200


def test_cross_room_run_blocked(client):
    res = client.post("/api/runs",json={"workflow_id":"hybrid","room_id":"other","objective":"Research"})
    assert res.status_code == 400


def test_persistence_after_server_restart(tmp_path):
    with TestClient(create_app(tmp_path,testing=True,secrets=MemorySecrets())) as first:
        created = first.post("/api/rooms",json={"name":"Persistent project"}).json()
    with TestClient(create_app(tmp_path,testing=True,secrets=MemorySecrets())) as second:
        assert any(room["id"] == created["id"] for room in second.get("/api/rooms").json())


def test_referenced_fallback_cannot_be_deleted(client):
    fallback = client.post("/api/providers",json={"name":"Fallback","protocol":"demo"}).json()
    client.post("/api/providers",json={"name":"Primary","protocol":"demo","fallback_provider_id":fallback["id"]})
    assert client.delete(f"/api/providers/{fallback['id']}").status_code == 409


def test_run_export_paginates_entire_audit(client):
    store = client.app.state.store
    store.save("runs",{"id":"audit-test","status":"completed"})
    for i in range(5002):
        store.event("audit-test","test",{"index":i})
    history = client.get("/api/runs/audit-test/export").json()["events"]
    assert len(history)==5002 and history[-1]["data"]["index"]==5001
