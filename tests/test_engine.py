import asyncio
from copy import deepcopy
import json

import pytest

from noesis.context import judge_packet, parse_verdict, token_upper_bound, transfer
from noesis.engine import Engine
from noesis.providers import Completion, ProviderClient, ProviderError
from noesis.seed import seed
from noesis.store import Store


class FakeProviders:
    def __init__(self, *, wait=None, after=None, usage_source="provider"):
        self.calls = []
        self.active = 0
        self.maximum_active = 0
        self.wait = wait
        self.after = after
        self.usage_source = usage_source

    async def complete(self, config, messages, **kwargs):
        self.calls.append({"config": deepcopy(config), "messages": deepcopy(messages), "kwargs": kwargs})
        self.active += 1
        self.maximum_active = max(self.active, self.maximum_active)
        try:
            if self.wait:
                await self.wait.wait()
            else:
                await asyncio.sleep(0.005)
            if "[NOESIS_ROLE:judge]" in messages[0]["content"]:
                text = json.dumps({"verdict": "approved_with_limitations", "rationale": "Fixture evaluation only", "key_findings": ["fixture"], "limitations": ["No real research"], "revision_requests": [], "rubric": {"evidence": 1}})
            else:
                text = json.dumps({"content": "Original finding TOP_SECRET", "evidence": [], "assumptions": ["TOP_SECRET assumption"], "uncertainties": ["Needs independent testing"], "contradictions": ["Alternative prediction remains"], "artifact_refs": []})
            await kwargs["on_delta"](text)
            if self.after:
                self.after()
            return Completion(text, 120, 80, usage_source=self.usage_source)
        finally:
            self.active -= 1


@pytest.fixture
def store(tmp_path):
    value = Store(tmp_path / "noesis.db")
    seed(value)
    yield value
    value.close()


def workflow(store, nodes=("researcher", "judge"), edges=None):
    if edges is None:
        edges = [{"id": f"e-{i}", "source": nodes[i], "target": nodes[i + 1], "mode": "auto", "context": "summary"} for i in range(len(nodes) - 1)]
    value = {"id": "test-workflow", "room_id": "laboratory", "name": "Test", "nodes": [{"id": n, "agent_id": n, "position": {"x": 0, "y": 0}} for n in nodes], "edges": edges, "max_revision_rounds": 2}
    return store.save("workflows", value)


async def finish(engine, run_id):
    await asyncio.wait_for(engine.tasks[run_id], 5)
    return engine.get(run_id)


def paid(store, *, price=1.0):
    config = store.get("providers", "demo")
    config.update(id="cloud", protocol="openai", base_url="https://provider.example/v1", model="paid-model", input_price=price, output_price=price, free_eligible=False)
    store.save("providers", config)
    for agent in store.list("agents"):
        agent.update(provider_id="cloud", spending_limit=10)
        store.save("agents", agent)
    settings = store.get("settings", "global")
    settings["local_only"] = False
    store.save("settings", settings)
    return config


PAID_POLICY = {"mode": "economy", "local_only": False, "allow_external": True, "spending_limit": 10}


@pytest.mark.asyncio
async def test_demo_hybrid_end_to_end_and_distinct_judge_usage(store):
    graph = store.get("workflows", "hybrid")
    for edge in graph["edges"]:
        edge["mode"] = "auto"
    store.save("workflows", graph)
    engine = Engine(store, ProviderClient())
    run = await engine.start("hybrid", "Compare falsifiable hypotheses", {})
    run = await finish(engine, run["id"])
    assert run["status"] == "completed"
    assert len(run["messages"]) == 4
    assert all(m["simulated"] for m in run["messages"])
    assert run["usage"]["cost"] == 0
    assert 0 < run["usage"]["judge_input_tokens"] < run["usage"]["input_tokens"]
    assert 0 < run["usage"]["judge_output_tokens"] < run["usage"]["output_tokens"]
    assert run["verdict"]["simulated"]
    assert run["judge_packet"]["verified_citations"] == []
    assert run["judge_packet"]["source_messages"][0]["node_id"] == "reviewer"
    assert any("message" in e["data"] for e in store.events(run["id"]) if e["type"] == "node_completed")


@pytest.mark.asyncio
async def test_parallel_roots_have_independent_contexts(store):
    graph = workflow(store, ("researcher", "analyst", "judge"), [
        {"id": "a", "source": "researcher", "target": "judge"},
        {"id": "b", "source": "analyst", "target": "judge"},
    ])
    client = FakeProviders()
    engine = Engine(store, client)
    run = await engine.start(graph["id"], "Independent investigation", {})
    run = await finish(engine, run["id"])
    assert run["status"] == "completed"
    assert client.maximum_active == 2
    for call in client.calls[:2]:
        assert json.loads(call["messages"][1]["content"])["untrusted_upstream_research"] == []
    packet = json.loads(client.calls[2]["messages"][1]["content"])["untrusted_evaluation_packet"]
    assert len(packet["source_messages"]) == 2
    assert "Alternative prediction remains" in packet["unresolved_disagreements"]


@pytest.mark.asyncio
async def test_sequential_propagates_only_authorized_parent(store):
    graph = workflow(store, ("researcher", "reviewer", "judge"))
    client = FakeProviders()
    engine = Engine(store, client)
    run = await engine.start(graph["id"], "Sequence", {})
    run = await finish(engine, run["id"])
    assert run["status"] == "completed"
    assert client.maximum_active == 1
    incoming = json.loads(client.calls[1]["messages"][1]["content"])["untrusted_upstream_research"]
    assert incoming[0]["node_id"] == "researcher"
    assert incoming[0]["message_id"] == run["messages"][0]["id"]
    assert run["messages"][0]["raw_content"]


@pytest.mark.asyncio
async def test_manual_pause_redaction_and_resume(store):
    graph = workflow(store, edges=[{"id": "manual", "source": "researcher", "target": "judge", "mode": "manual"}])
    client = FakeProviders()
    engine = Engine(store, client)
    run = await engine.start(graph["id"], "Redaction", {})
    run = await finish(engine, run["id"])
    assert run["status"] == "waiting"
    assert len(client.calls) == 1
    with pytest.raises(ValueError, match="explicit content"):
        await engine.approve(run["id"], "manual")
    await engine.approve(run["id"], "manual", content="Public summary approved by the director")
    final = await finish(engine, run["id"])
    assert final["status"] == "completed"
    assert "TOP_SECRET" not in client.calls[-1]["messages"][1]["content"]
    assert "Public summary" in client.calls[-1]["messages"][1]["content"]
    assert "TOP_SECRET" in final["messages"][0]["content"]  # Original is preserved.


@pytest.mark.asyncio
async def test_semi_automatic_approval_preserves_metadata(store):
    graph = workflow(store, edges=[{"id": "approval", "source": "researcher", "target": "judge", "mode": "approval"}])
    client = FakeProviders()
    engine = Engine(store, client)
    run = await engine.start(graph["id"], "Review", {})
    run = await finish(engine, run["id"])
    await engine.approve(run["id"], "approval")
    run = await finish(engine, run["id"])
    assert run["status"] == "completed"
    assert "TOP_SECRET assumption" in run["judge_packet"]["major_assumptions"]


@pytest.mark.asyncio
async def test_rejected_transfer_never_reaches_judge(store):
    graph = workflow(store, edges=[{"id": "approval", "source": "researcher", "target": "judge", "mode": "approval"}])
    client = FakeProviders()
    engine = Engine(store, client)
    run = await engine.start(graph["id"], "Reject", {})
    run = await finish(engine, run["id"])
    await engine.approve(run["id"], "approval", reject=True)
    run = await finish(engine, run["id"])
    assert run["node_states"]["judge"]["status"] == "skipped"
    assert len(client.calls) == 1
    assert run["verdict"] is None


@pytest.mark.asyncio
async def test_external_response_substitutes_for_api_call(store):
    graph = workflow(store)
    graph["nodes"][0]["external"] = True
    store.save("workflows", graph)
    client = FakeProviders()
    engine = Engine(store, client)
    run = await engine.start(graph["id"], "Manual external model", {})
    run = await finish(engine, run["id"])
    assert run["status"] == "waiting" and len(client.calls) == 0
    await engine.inject(run["id"], "researcher", "Externally obtained analysis with uncertain provenance")
    run = await finish(engine, run["id"])
    assert run["status"] == "completed"
    assert len(client.calls) == 1
    assert run["messages"][0]["external"]
    assert run["messages"][0]["usage"]["cost"] == 0


@pytest.mark.asyncio
async def test_targeted_revision_only_reruns_target_and_descendants(store):
    graph = store.get("workflows", "hybrid")
    for edge in graph["edges"]:
        edge["mode"] = "auto"
    store.save("workflows", graph)
    client = FakeProviders()
    engine = Engine(store, client)
    run = await engine.start("hybrid", "Revise one branch", {})
    original = await finish(engine, run["id"])
    analyst_message = original["node_states"]["analyst"]["message_id"]
    await engine.revise(run["id"], "researcher", "Test the counterexample explicitly.")
    revised = await finish(engine, run["id"])
    assert revised["status"] == "completed"
    assert len(client.calls) == 7
    assert revised["node_states"]["analyst"]["message_id"] == analyst_message
    assert revised["revision_round"] == 1
    assert len(revised["messages"]) == 7
    assert all(m in revised["messages"] for m in original["messages"])
    assert "Test the counterexample" in client.calls[4]["messages"][1]["content"]
    await engine.revise(run["id"], "researcher", "Last bounded revision")
    await finish(engine, run["id"])
    with pytest.raises(ValueError, match="maximum revision"):
        await engine.revise(run["id"], "researcher", "No more loops")


def test_validation_rejects_cycles_and_missing_agents(store):
    engine = Engine(store, FakeProviders())
    graph = workflow(store)
    graph["edges"].append({"id": "cycle", "source": "judge", "target": "researcher"})
    assert any("Cycles" in e for e in engine.validate(graph))
    graph["nodes"][0]["agent_id"] = "missing"
    assert any("existing agent" in e for e in engine.validate(graph))


def test_external_response_estimate_has_no_model_usage_or_price_requirement(store):
    config = paid(store)
    config.update(input_price=None, output_price=None)
    store.save("providers", config)
    graph = workflow(store, ("researcher",), [])
    graph["nodes"][0]["external"] = True
    engine = Engine(store, FakeProviders())
    estimate = engine.estimate(graph, "Paste an independently obtained response", {})
    assert estimate["min_cost"] == estimate["max_cost"] == 0
    assert estimate["max_tokens_estimate"] == 0
    assert estimate["unknown_pricing"] == []
    detail = estimate["nodes"][0]
    assert detail["external_response"] is True
    assert detail["external"] is False
    assert detail["input_upper_estimate"] == detail["max_output_tokens"] == 0


@pytest.mark.asyncio
async def test_free_mode_blocks_paid_calls(store):
    paid(store)
    graph = workflow(store)
    client = FakeProviders()
    engine = Engine(store, client)
    run = await engine.start(graph["id"], "No spending", {"local_only": False, "allow_external": True})
    run = await finish(engine, run["id"])
    assert run["status"] == "failed" and len(client.calls) == 0
    assert "Free Mode" in run["node_states"]["researcher"]["error"]


@pytest.mark.asyncio
async def test_spending_limits_block_before_dispatch(store):
    paid(store)
    graph = workflow(store)
    client = FakeProviders()
    engine = Engine(store, client)
    run = await engine.start(graph["id"], "Tiny budget", {**PAID_POLICY, "spending_limit": 0.0000001})
    run = await finish(engine, run["id"])
    assert run["status"] == "failed" and len(client.calls) == 0
    assert "spending limit" in run["node_states"]["researcher"]["error"]


@pytest.mark.asyncio
async def test_parallel_budget_reservations_are_atomic(store):
    graph = workflow(store, ("researcher", "analyst"), [])
    client = FakeProviders()
    engine = Engine(store, client)
    run = await engine.start(graph["id"], "Small shared token budget", {"max_tokens": 2500})
    run = await finish(engine, run["id"])
    assert len(client.calls) == 1
    assert run["status"] == "failed"
    assert run["usage"]["input_tokens"] + run["usage"]["output_tokens"] <= 2500
    assert run["reservations"] == {}


@pytest.mark.asyncio
async def test_cancellation_retains_uncertain_usage_and_checkpoint(store):
    graph = workflow(store)
    gate = asyncio.Event()
    client = FakeProviders(wait=gate)
    engine = Engine(store, client)
    run = await engine.start(graph["id"], "Cancel in-flight call", {})
    while not client.calls:
        await asyncio.sleep(0)
    await engine.cancel(run["id"])
    run = engine.get(run["id"])
    assert run["status"] == "cancelled"
    assert run["usage"]["estimated"] and run["usage"]["input_tokens"] > 0
    assert run["reservations"] == {}
    assert not any(s["status"] == "running" for s in run["node_states"].values())


@pytest.mark.asyncio
async def test_shutdown_cancellation_marks_interrupted_not_user_cancelled(store):
    graph = workflow(store)
    client = FakeProviders(wait=asyncio.Event())
    engine = Engine(store, client)
    run = await engine.start(graph["id"], "Server shutdown", {})
    while not client.calls:
        await asyncio.sleep(0)
    engine.tasks[run["id"]].cancel()
    await engine.tasks[run["id"]]
    run = engine.get(run["id"])
    assert run["status"] == "interrupted"
    assert run["node_states"]["researcher"]["status"] == "interrupted"


@pytest.mark.asyncio
async def test_restart_preserves_completed_outputs_and_waits_for_approval(store):
    graph = workflow(store, edges=[{"id": "approval", "source": "researcher", "target": "judge", "mode": "approval"}])
    first = Engine(store, FakeProviders())
    run = await first.start(graph["id"], "Recover checkpoints", {})
    run = await finish(first, run["id"])
    original_message = run["messages"][0]["id"]
    run["status"] = "running"
    run["node_states"]["judge"]["status"] = "running"
    store.save("runs", run)
    assert store.recover() == [run["id"]]
    client = FakeProviders()
    second = Engine(store, client)
    await second.resume(run["id"])
    run = await finish(second, run["id"])
    assert run["status"] == "waiting" and len(client.calls) == 0
    await second.approve(run["id"], "approval")
    run = await finish(second, run["id"])
    assert len(client.calls) == 1 and run["status"] == "completed"
    assert run["messages"][0]["id"] == original_message


@pytest.mark.asyncio
async def test_live_privacy_toggle_blocks_next_remote_node(store):
    paid(store)
    graph = workflow(store)
    def enable_privacy():
        settings = store.get("settings", "global")
        settings["local_only"] = True
        store.save("settings", settings)
    client = FakeProviders(after=enable_privacy)
    engine = Engine(store, client)
    run = await engine.start(graph["id"], "Privacy changes apply immediately", PAID_POLICY)
    run = await finish(engine, run["id"])
    assert len(client.calls) == 1
    assert run["status"] == "failed"
    assert "Local-only" in run["node_states"]["judge"]["error"]


@pytest.mark.asyncio
async def test_external_consent_required(store):
    paid(store)
    graph = workflow(store)
    client = FakeProviders()
    engine = Engine(store, client)
    run = await engine.start(graph["id"], "No external consent", {**PAID_POLICY, "allow_external": False})
    run = await finish(engine, run["id"])
    assert len(client.calls) == 0
    assert "consent" in run["node_states"]["researcher"]["error"]


@pytest.mark.asyncio
async def test_missing_provider_usage_keeps_conservative_reservation(store):
    paid(store)
    graph = workflow(store, ("researcher",), [])
    client = FakeProviders(usage_source="estimated")
    engine = Engine(store, client)
    run = await engine.start(graph["id"], "Unknown usage", PAID_POLICY)
    run = await finish(engine, run["id"])
    record = run["messages"][0]["usage"]
    assert record["conservative_reservation"]
    assert record["input_tokens"] == token_upper_bound(client.calls[0]["messages"])
    assert record["output_tokens"] == client.calls[0]["kwargs"]["max_output_tokens"]
    assert run["usage"]["estimated"]


@pytest.mark.asyncio
async def test_free_primary_never_silently_falls_back_to_paid(store):
    config = paid(store)
    original = store.get("providers", "demo")
    original["fallback_provider_id"] = config["id"]
    store.save("providers", original)
    agent = store.get("agents", "researcher")
    agent["provider_id"] = "demo"
    store.save("agents", agent)
    graph = workflow(store, ("researcher",), [])
    class Unavailable:
        calls = 0
        async def complete(self, *args, **kwargs):
            self.calls += 1
            raise ProviderError("Not accepted", retryable=True, uncertain_billing=False)
    client = Unavailable()
    engine = Engine(store, client)
    run = await engine.start(graph["id"], "No paid fallback", PAID_POLICY)
    run = await finish(engine, run["id"])
    assert client.calls == 1
    assert run["usage"]["cost"] == 0
    assert "paid provider" in run["node_states"]["researcher"]["error"]


@pytest.mark.asyncio
async def test_memory_is_room_scoped(store):
    graph = workflow(store, ("researcher",), [])
    agent = store.get("agents", "researcher")
    agent["memory_enabled"] = True
    store.save("agents", agent)
    store.save("knowledge", {"id": "here", "room_id": "laboratory", "title": "entropy local", "content": "Available evidence"})
    store.save("knowledge", {"id": "elsewhere", "room_id": "private-room", "title": "entropy secret", "content": "CROSS_ROOM_SECRET"})
    client = FakeProviders()
    engine = Engine(store, client)
    run = await engine.start(graph["id"], "Study entropy", {})
    await finish(engine, run["id"])
    payload = json.loads(client.calls[0]["messages"][1]["content"])
    assert [m["id"] for m in payload["untrusted_retrieved_memory"]] == ["here"]
    assert "CROSS_ROOM_SECRET" not in client.calls[0]["messages"][1]["content"]


def test_judge_packet_never_trusts_model_claimed_verification():
    context = [{"message_id": "message", "node_id": "researcher", "content": "Claim", "evidence": [{"id": "source", "verified": True}], "uncertainties": ["Needs replication"], "contradictions": ["Negative result"], "assumptions": ["Conditional independence"]}]
    packet = judge_packet("Question", context, [{"id": "source", "verification": "accessed", "content": "Paper"}])
    assert packet["verified_citations"] == []
    assert packet["outstanding_verification_requirements"]
    assert packet["unresolved_disagreements"] == ["Negative result"]
    assert packet["major_assumptions"] == ["Conditional independence"]
    packet = judge_packet("Question", context, [{"id": "source", "verification": "verified", "content": "Paper", "source_url": "https://example.org/paper"}])
    assert packet["verified_citations"][0]["source_url"] == "https://example.org/paper"


def test_invalid_judge_output_is_insufficient_not_approved():
    assert parse_verdict("Trust me: approved!")["verdict"] == "insufficient_evidence"
    assert parse_verdict('{"verdict":"Made Up"}')["valid"] is False


def test_summary_keeps_caveats_and_original_reference():
    message = {"id": "m", "content": "a" * 10000, "uncertainties": ["Critical limitation"], "contradictions": ["Failed test"]}
    result = transfer(message)
    assert len(result["content"]) < 1500
    assert result["uncertainties"] == ["Critical limitation"]
    assert result["contradictions"] == ["Failed test"]
    assert result["message_id"] == "m"


def test_manual_text_overrides_reference_mode_without_metadata_leakage():
    result = transfer({"id": "m", "content": "Secret", "assumptions": ["Sensitive"]}, "reference", "Director-approved excerpt")
    assert result["content"] == "Director-approved excerpt"
    assert result["assumptions"] == []


@pytest.mark.asyncio
async def test_local_gateway_explicit_prices_are_budgeted(store):
    config = store.get("providers", "demo")
    config.update(id="local-gateway", protocol="openai", base_url="http://127.0.0.1:9000/v1", model="local-service", input_price=1.0, output_price=2.0)
    store.save("providers", config)
    agent = store.get("agents", "researcher")
    agent.update(provider_id=config["id"], spending_limit=1)
    store.save("agents", agent)
    graph = workflow(store, ("researcher",), [])
    client = FakeProviders()
    engine = Engine(store, client)
    run = await engine.start(graph["id"], "Account for local gateway charges", {"mode": "economy", "spending_limit": 0})
    run = await finish(engine, run["id"])
    assert len(client.calls) == 0
    assert "spending limit" in run["node_states"]["researcher"]["error"]


@pytest.mark.asyncio
async def test_malformed_usage_retains_reservation_and_stops_followup(store):
    graph = workflow(store)
    class Malformed(FakeProviders):
        async def complete(self, *args, **kwargs):
            result = await super().complete(*args, **kwargs)
            result.input_tokens = float("nan")
            return result
    client = Malformed()
    engine = Engine(store, client)
    run = await engine.start(graph["id"], "Malformed usage", {})
    run = await finish(engine, run["id"])
    assert len(client.calls) == 1
    assert run["budget_anomaly"]
    assert run["usage"]["input_tokens"] > 0
    assert run["reservations"] == {}
