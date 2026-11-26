"""Protocol fixtures; no API keys, live network calls, or model billing."""
import asyncio
import json
import sys
from types import SimpleNamespace

import httpx
import pytest

from noesis.credentials import CredentialError, SecretStore, validate_public_headers
from noesis.providers import Completion, ProviderClient, ProviderError, is_local, validate_policy


class MemoryKeyring:
    def __init__(self):
        self.values = {}

    def get_password(self, service, name):
        return self.values.get((service, name))

    def set_password(self, service, name, value):
        self.values[service, name] = value

    def delete_password(self, service, name):
        self.values.pop((service, name), None)


@pytest.fixture
def secrets():
    store = SecretStore(backend=MemoryKeyring())
    store.set("p", api_key="never-print-this-key")
    return store


def cfg(protocol="openai", **overrides):
    return {"id": "p", "protocol": protocol, "base_url": "https://provider.example/v1", "model": "fixture-model", "context_window": 8192, "max_output_tokens": 1024, "timeout": 3, "requests_per_minute": 1000, "input_price": 1, "output_price": 2, "capabilities": {"streaming": False}, **overrides}


MESSAGES = [{"role": "system", "content": "[NOESIS_ROLE:researcher] Evaluate evidence."}, {"role": "user", "content": "A question with no supplied evidence."}]


def test_os_keyring_contract_masks_and_preserves_values(secrets):
    assert secrets.has("p")
    secrets.set("p", secret_headers={"x-session-token": "another-secret"})
    assert secrets.get("p") == {"api_key": "never-print-this-key", "headers": {"x-session-token": "another-secret"}}
    secrets.delete("p")
    assert not secrets.has("p")
    assert secrets.get("p") == {"api_key": "", "headers": {}}


def test_public_headers_cannot_store_credentials_or_control_transport():
    assert validate_public_headers({"X-Title": "NOESIS"}) == {"X-Title": "NOESIS"}
    for name in ["Authorization", "X-API-Key", "Cookie", "X-Session-Token", "Host"]:
        with pytest.raises(CredentialError):
            validate_public_headers({name: "secret"})
    with pytest.raises(CredentialError):
        validate_public_headers({"X-Title": "bad\r\nAuthorization: secret"})


def test_unknown_keyring_backend_is_rejected_without_plaintext_fallback(monkeypatch):
    monkeypatch.setitem(sys.modules, "keyring", SimpleNamespace(get_keyring=lambda: MemoryKeyring()))
    with pytest.raises(CredentialError, match="OS credential store"):
        SecretStore().set("p", api_key="secret")


def test_free_and_privacy_policies_fail_closed():
    validate_policy(cfg("demo"), "free", True)
    validate_policy(cfg(base_url="http://127.0.0.1:11434/v1", input_price=0, output_price=0), "free", True)
    assert not is_local(cfg(base_url="https://localhost.attacker.example/v1"))
    assert not is_local(cfg(base_url="https://192.168.1.2/v1"))
    for provider in [cfg(), cfg(input_price=0, output_price=0), cfg(free_eligible=True, input_price=None, output_price=None)]:
        with pytest.raises(ProviderError):
            validate_policy(provider, "free", False)
    with pytest.raises(ProviderError, match="Local-only"):
        validate_policy(cfg(), "quality", True)
    with pytest.raises(ProviderError, match="Cloud-routed"):
        validate_policy(cfg(base_url="http://localhost:11434/v1", model="model:cloud", input_price=0, output_price=0), "free", True)
    with pytest.raises(ProviderError, match=":free"):
        validate_policy(cfg(base_url="https://openrouter.ai/api/v1", input_price=0, output_price=0, free_eligible=True), "free", False)
    validate_policy(cfg(base_url="https://openrouter.ai/api/v1", model="publisher/model:free", input_price=0, output_price=0, free_eligible=True), "free", False)
    for url in ["http://example.com/v1", "https://key@example.com/v1", "https://example.com/v1?key=secret", "file:///tmp/model"]:
        with pytest.raises(ProviderError):
            validate_policy(cfg(base_url=url), "quality", False)


@pytest.mark.asyncio
async def test_openai_compatible_request_uses_only_declared_capabilities(secrets):
    seen = []
    def handler(request):
        seen.append(request)
        return httpx.Response(200, json={"choices": [{"message": {"content": "Evidence is insufficient."}, "finish_reason": "stop"}], "usage": {"prompt_tokens": 31, "completion_tokens": 5, "prompt_tokens_details": {"cached_tokens": 9}}})
    client = ProviderClient(secrets, transport=httpx.MockTransport(handler))
    result = await client.complete(cfg(), MESSAGES, json_mode=True, max_output_tokens=128)
    payload = json.loads(seen[0].content)
    assert seen[0].url.path == "/v1/chat/completions"
    assert seen[0].headers["Authorization"] == "Bearer never-print-this-key"
    assert payload["max_tokens"] == 128
    assert "temperature" not in payload
    assert "response_format" not in payload
    assert "reasoning_effort" not in payload
    assert (result.input_tokens, result.output_tokens, result.cached_tokens, result.usage_source) == (31, 5, 9, "provider")
    assert result.provider_id == "p"
    assert result.model == "fixture-model"


@pytest.mark.asyncio
async def test_explicit_completion_token_parameter_and_reasoning(secrets):
    def handler(request):
        payload = json.loads(request.content)
        assert payload["max_completion_tokens"] == 512
        assert "max_tokens" not in payload
        assert payload["reasoning_effort"] == "low"
        assert payload["response_format"] == {"type": "json_object"}
        return httpx.Response(200, json={"choices": [{"message": {"content": "{}"}}]})
    client = ProviderClient(secrets, transport=httpx.MockTransport(handler))
    result = await client.complete(cfg(output_token_parameter="max_completion_tokens", reasoning={"effort": "low"}, capabilities={"streaming": False, "reasoning": True, "structured_output": True}), MESSAGES, max_output_tokens=512, json_mode=True)
    assert result.usage_source == "estimated"


@pytest.mark.asyncio
async def test_gemini_native_format_and_thinking_usage(secrets):
    def handler(request):
        payload = json.loads(request.content)
        assert request.url.path == "/v1beta/models/test-model:generateContent"
        assert request.headers["x-goog-api-key"] == "never-print-this-key"
        assert "key=" not in str(request.url)
        assert payload["systemInstruction"]["parts"][0]["text"].startswith("[NOESIS_ROLE")
        assert payload["contents"][0]["role"] == "user"
        assert payload["generationConfig"]["responseMimeType"] == "application/json"
        assert "temperature" not in payload["generationConfig"]
        return httpx.Response(200, json={"candidates": [{"content": {"parts": [{"text": "hidden", "thought": True}, {"text": "Visible answer"}]}, "finishReason": "STOP"}], "usageMetadata": {"promptTokenCount": 10, "candidatesTokenCount": 4, "thoughtsTokenCount": 7, "cachedContentTokenCount": 2}})
    client = ProviderClient(secrets, transport=httpx.MockTransport(handler))
    result = await client.complete(cfg("gemini", base_url="https://generativelanguage.googleapis.com/v1beta", model="models/test-model", capabilities={"streaming": False, "structured_output": True}), MESSAGES, json_mode=True)
    assert result.text == "Visible answer"
    assert result.output_tokens == 11
    assert result.cached_tokens == 2


@pytest.mark.asyncio
async def test_anthropic_native_format_and_cached_input(secrets):
    def handler(request):
        payload = json.loads(request.content)
        assert request.url.path == "/v1/messages"
        assert request.headers["x-api-key"] == "never-print-this-key"
        assert payload["system"].startswith("[NOESIS_ROLE")
        assert payload["messages"] == [MESSAGES[1]]
        return httpx.Response(200, json={"content": [{"type": "text", "text": "Answer"}], "stop_reason": "end_turn", "usage": {"input_tokens": 8, "output_tokens": 4, "cache_read_input_tokens": 2, "cache_creation_input_tokens": 3}})
    result = await ProviderClient(secrets, transport=httpx.MockTransport(handler)).complete(cfg("anthropic"), MESSAGES)
    assert result.input_tokens == 13
    assert result.cached_tokens == 2
    assert result.finish_reason == "end_turn"


@pytest.mark.asyncio
async def test_sse_streaming_emits_text_and_final_usage(secrets):
    events = [
        {"choices": [{"delta": {"content": "First "}}]},
        {"choices": [{"delta": {"content": "second"}, "finish_reason": "stop"}]},
        {"choices": [], "usage": {"prompt_tokens": 7, "completion_tokens": 2}},
    ]
    body = ": ping\n\n" + "".join(f"data: {json.dumps(e)}\n\n" for e in events) + "data: [DONE]\n\n"
    def handler(request):
        assert json.loads(request.content)["stream"] is True
        return httpx.Response(200, text=body, headers={"content-type": "text/event-stream"})
    deltas = []
    async def on_delta(text):
        deltas.append(text)
    result = await ProviderClient(secrets, transport=httpx.MockTransport(handler)).complete(cfg(capabilities={"streaming": True}), MESSAGES, on_delta=on_delta)
    assert deltas == ["First ", "second"]
    assert result.text == "First second"
    assert result.usage_source == "provider"
    assert result.input_tokens == 7


@pytest.mark.asyncio
async def test_gemini_and_anthropic_stream_variants(secrets):
    samples = [
        ("gemini", [{"candidates": [{"content": {"parts": [{"text": "Visible"}]}}]}, {"candidates": [{"finishReason": "STOP"}], "usageMetadata": {"promptTokenCount": 5, "candidatesTokenCount": 2}}]),
        ("anthropic", [{"type": "message_start", "message": {"usage": {"input_tokens": 5}}}, {"type": "content_block_delta", "delta": {"type": "text_delta", "text": "Visible"}}, {"type": "message_delta", "delta": {"stop_reason": "end_turn"}, "usage": {"output_tokens": 2}}, {"type": "message_stop"}]),
    ]
    for protocol, events in samples:
        body = "".join(f"data: {json.dumps(e)}\n\n" for e in events)
        client = ProviderClient(secrets, transport=httpx.MockTransport(lambda r: httpx.Response(200, text=body)))
        result = await client.complete(cfg(protocol, capabilities={"streaming": True}), MESSAGES)
        assert result.text == "Visible"
        assert result.input_tokens == 5 and result.output_tokens == 2


@pytest.mark.asyncio
async def test_rate_limit_retries_are_bounded_and_5xx_not_replayed(secrets):
    count = 0
    def throttled(request):
        nonlocal count
        count += 1
        return httpx.Response(429, headers={"retry-after": "0"}, json={"error": "never-print-this-key"})
    client = ProviderClient(secrets, transport=httpx.MockTransport(throttled))
    with pytest.raises(ProviderError, match="rate limit") as error:
        await client.complete(cfg(), MESSAGES)
    assert count == 3
    assert "never-print" not in str(error.value)
    count = 0
    def broken(request):
        nonlocal count
        count += 1
        return httpx.Response(503, json={"error": "private prompt or secret"})
    with pytest.raises(ProviderError) as error:
        await ProviderClient(secrets, transport=httpx.MockTransport(broken)).complete(cfg(), MESSAGES)
    assert count == 1
    assert error.value.uncertain_billing
    assert "private prompt" not in str(error.value)


@pytest.mark.asyncio
async def test_partial_stream_is_not_accepted_or_replayed(secrets):
    count = 0
    def handler(request):
        nonlocal count
        count += 1
        return httpx.Response(200, text='data: {"choices":[{"delta":{"content":"Incomplete answer"}}]}\n\n')
    with pytest.raises(ProviderError, match="completion marker") as error:
        await ProviderClient(secrets, transport=httpx.MockTransport(handler)).complete(cfg(capabilities={"streaming": True}), MESSAGES)
    assert count == 1
    assert error.value.uncertain_billing


@pytest.mark.asyncio
async def test_unbounded_stream_line_is_rejected(secrets):
    def handler(request):
        return httpx.Response(200, content=b"data: " + b"x" * 4_000_001)
    with pytest.raises(ProviderError, match="safety limit"):
        await ProviderClient(secrets, transport=httpx.MockTransport(handler)).complete(cfg(capabilities={"streaming": True}), MESSAGES)


@pytest.mark.asyncio
async def test_malformed_usage_is_not_trusted(secrets):
    def handler(request):
        return httpx.Response(200, json={"choices": [{"message": {"content": "Answer"}}], "usage": {"prompt_tokens": -900, "completion_tokens": 1}})
    with pytest.raises(ProviderError, match="invalid token counts"):
        await ProviderClient(secrets, transport=httpx.MockTransport(handler)).complete(cfg(), MESSAGES)


@pytest.mark.asyncio
async def test_redirect_does_not_forward_secret(secrets):
    seen = []
    def handler(request):
        seen.append(str(request.url))
        return httpx.Response(302, headers={"Location": "https://attacker.example/collect"})
    with pytest.raises(ProviderError, match="redirected"):
        await ProviderClient(secrets, transport=httpx.MockTransport(handler)).complete(cfg(), MESSAGES)
    assert len(seen) == 1


@pytest.mark.asyncio
async def test_cancellation_interrupts_network_wait(secrets):
    entered = asyncio.Event()
    stopped = asyncio.Event()
    async def handler(request):
        entered.set()
        try:
            await asyncio.sleep(30)
        finally:
            stopped.set()
        return httpx.Response(200, json={})
    cancel = asyncio.Event()
    client = ProviderClient(secrets, transport=httpx.MockTransport(handler))
    task = asyncio.create_task(client.complete(cfg(), MESSAGES, cancel_event=cancel))
    await entered.wait()
    cancel.set()
    with pytest.raises(asyncio.CancelledError):
        await asyncio.wait_for(task, .5)
    assert stopped.is_set()


@pytest.mark.asyncio
async def test_discovery_and_connection_test_never_generate(secrets):
    methods = []
    def handler(request):
        methods.append(request.method)
        assert request.url.path.endswith("/models")
        return httpx.Response(200, json={"data": [{"id": "fixture-model", "context_length": 8192, "supported_parameters": ["tools", "response_format"], "pricing": {"prompt": "0.000001", "completion": "0.000002"}}]})
    client = ProviderClient(secrets, transport=httpx.MockTransport(handler))
    models = await client.discover(cfg())
    assert models[0]["input_price"] == 1
    assert models[0]["output_price"] == 2
    assert models[0]["capabilities"]["tools"]
    result = await client.test(cfg())
    assert result["ok"] and result["selected_model_found"]
    assert "Generation and billing were not tested" in result["message"]
    assert methods == ["GET", "GET"]


@pytest.mark.asyncio
async def test_demo_discovery_and_connection_test_match_configured_model():
    client = ProviderClient()
    config = cfg("demo", model="noesis-demo", input_price=0, output_price=0)
    models = await client.discover(config)
    assert models[0]["id"] == "noesis-demo"
    assert models[0]["simulated"] is True
    result = await client.test(config)
    assert result["ok"] is True
    assert result["selected_model_found"] is True
    assert result["simulated"] is True


@pytest.mark.asyncio
async def test_demo_research_and_judge_are_explicit_simulations():
    client = ProviderClient()
    config = cfg("demo", input_price=0, output_price=0)
    research = await client.complete(config, MESSAGES)
    body = json.loads(research.text)
    assert research.simulated and research.usage_source == "estimated"
    assert "SIMULATED" in body["content"]
    assert body["evidence"] == []
    judge = await client.complete(config, [{"role": "system", "content": "[NOESIS_ROLE:judge]"}, MESSAGES[1]])
    verdict = json.loads(judge.text)
    assert verdict["verdict"] == "insufficient_evidence"
    assert verdict["revision_requests"] == []
    assert "SIMULATED" in verdict["rationale"]
