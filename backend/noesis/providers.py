"""Small, explicit async AI protocols with no hidden routing or paid fallback.

Protocols are fixture-tested; live availability, prices, and model capabilities
must be confirmed with the user's selected provider. Never infer a free quota.
"""
from __future__ import annotations

import asyncio
import inspect
import ipaddress
import json
import math
import time
from collections import defaultdict, deque
from dataclasses import dataclass
from typing import Any, Awaitable, Callable
from urllib.parse import quote, urlsplit

import httpx

from .credentials import CredentialError, SecretStore, validate_public_headers


class ProviderError(ValueError):
    def __init__(self, message: str, *, retryable: bool = False, uncertain_billing: bool = False):
        super().__init__(message)
        self.retryable = retryable
        self.uncertain_billing = uncertain_billing


@dataclass
class Completion:
    text: str
    input_tokens: int
    output_tokens: int
    cached_tokens: int = 0
    usage_source: str = "estimated"
    finish_reason: str = "stop"
    latency_ms: float = 0
    simulated: bool = False
    attempts: int = 1
    provider_id: str = ""
    model: str = ""


BASE_CAPABILITIES = {
    "streaming": True, "structured_output": False, "tools": False,
    "multimodal": False, "temperature": False, "reasoning": False,
}

# Templates are editable protocol hints, not verified current model catalogs.
# No paid/free claims or default cloud model names are embedded here.
PRESETS = [
    {"name": "Demonstration", "protocol": "demo", "base_url": "", "model": "simulated-research-v1", "free_eligible": True, "input_price": 0, "output_price": 0},
    {"name": "OpenRouter", "protocol": "openai", "base_url": "https://openrouter.ai/api/v1"},
    {"name": "Google Gemini", "protocol": "gemini", "base_url": "https://generativelanguage.googleapis.com/v1beta"},
    {"name": "Ollama", "protocol": "openai", "base_url": "http://127.0.0.1:11434/v1", "input_price": 0, "output_price": 0},
    {"name": "LM Studio", "protocol": "openai", "base_url": "http://127.0.0.1:1234/v1", "input_price": 0, "output_price": 0},
    {"name": "OpenAI", "protocol": "openai", "base_url": "https://api.openai.com/v1", "output_token_parameter": "max_completion_tokens"},
    {"name": "Anthropic Claude", "protocol": "anthropic", "base_url": "https://api.anthropic.com/v1"},
    {"name": "Custom OpenAI-compatible", "protocol": "openai", "base_url": ""},
]


def provider_presets() -> list[dict]:
    return [{**p, "model": p.get("model", ""), "capabilities": dict(BASE_CAPABILITIES), "verification": "protocol_template"} for p in PRESETS]


def is_local(config: dict) -> bool:
    if config.get("protocol") == "demo":
        return True
    host = (urlsplit(str(config.get("base_url", ""))).hostname or "").lower()
    if host == "localhost":
        return True
    try:
        return ipaddress.ip_address(host).is_loopback
    except ValueError:
        return False


def validate_config(config: dict) -> None:
    protocol = config.get("protocol", "openai")
    if protocol not in {"demo", "openai", "gemini", "anthropic"}:
        raise ProviderError("Unsupported provider protocol. Choose a documented compatible adapter.")
    validate_public_headers(config.get("custom_headers", {}))
    if protocol == "demo":
        return
    try:
        parts = urlsplit(str(config.get("base_url", "")))
        _ = parts.port
    except ValueError:
        raise ProviderError("Invalid provider URL or port.") from None
    if parts.scheme not in {"http", "https"} or not parts.hostname:
        raise ProviderError("Provider base URL must use HTTP or HTTPS.")
    if parts.username or parts.password or parts.query or parts.fragment:
        raise ProviderError("Provider base URL cannot contain credentials, a query, or a fragment.")
    if parts.scheme != "https" and not is_local(config):
        raise ProviderError("External providers require HTTPS. HTTP is allowed only for loopback inference servers.")
    for key in ("input_price", "output_price"):
        value = config.get(key)
        if value is not None and (not isinstance(value, (int, float)) or not math.isfinite(value) or value < 0):
            raise ProviderError("Token prices must be nonnegative finite numbers or unknown.")


def validate_policy(config: dict, mode: str, local_only: bool) -> None:
    validate_config(config)
    if config.get("protocol") == "demo":
        return
    local = is_local(config)
    model = str(config.get("model", "")).lower()
    if local_only and not local:
        raise ProviderError("Local-only privacy mode blocks external provider requests.")
    if (local_only or mode == "free") and (model.endswith(":cloud") or model.endswith("-cloud")):
        raise ProviderError("Cloud-routed local model names are blocked in local-only and Free modes.")
    if mode == "free":
        if local:
            if config.get("input_price") not in (None, 0) or config.get("output_price") not in (None, 0):
                raise ProviderError("Free Mode blocks providers configured with nonzero prices.")
        else:
            if not config.get("free_eligible") or config.get("input_price") != 0 or config.get("output_price") != 0:
                raise ProviderError("Free Mode requires explicit free eligibility and zero input/output prices. No paid fallback is allowed.")
            if urlsplit(config["base_url"]).hostname == "openrouter.ai" and not (model.endswith(":free") or model == "openrouter/free"):
                raise ProviderError("OpenRouter Free Mode requires an explicit :free model or openrouter/free.")


def _estimate_tokens(text: str) -> int:
    return max(1, math.ceil(len(text.encode("utf-8")) / 4))


async def _emit(callback, text: str) -> None:
    if callback and text:
        result = callback(text)
        if inspect.isawaitable(result):
            await result


async def _cancelable(awaitable: Awaitable, event: asyncio.Event | None):
    if event is None:
        return await awaitable
    if event.is_set():
        if inspect.iscoroutine(awaitable):
            awaitable.close()
        raise asyncio.CancelledError
    task = asyncio.create_task(awaitable)
    watcher = asyncio.create_task(event.wait())
    try:
        done, _ = await asyncio.wait({task, watcher}, return_when=asyncio.FIRST_COMPLETED)
        if watcher in done:
            task.cancel()
            await asyncio.gather(task, return_exceptions=True)
            raise asyncio.CancelledError
        return await task
    finally:
        watcher.cancel()
        if not task.done():
            task.cancel()
        await asyncio.gather(task, watcher, return_exceptions=True)


class ProviderClient:
    def __init__(self, secrets: SecretStore | None = None, *, transport: httpx.AsyncBaseTransport | None = None):
        self.secrets = secrets or SecretStore()
        self.transport = transport
        self._calls: dict[str, deque] = defaultdict(deque)
        self._locks: dict[str, asyncio.Lock] = defaultdict(asyncio.Lock)

    async def _rate_limit(self, config: dict) -> None:
        rpm = max(1, min(int(config.get("requests_per_minute", 60)), 10000))
        key = str(config.get("id") or config.get("base_url"))
        async with self._locks[key]:
            history = self._calls[key]
            now = time.monotonic()
            while history and history[0] <= now - 60:
                history.popleft()
            if len(history) >= rpm:
                await asyncio.sleep(max(0, 60 - (now - history[0])))
                now = time.monotonic()
                while history and history[0] <= now - 60:
                    history.popleft()
            history.append(time.monotonic())

    def _headers(self, config: dict) -> dict[str, str]:
        headers = {"Content-Type": "application/json", **validate_public_headers(config.get("custom_headers", {}))}
        try:
            values = self.secrets.get(str(config.get("id", "")))
        except CredentialError:
            # A local server does not require a keyring to be installed/unlocked.
            if is_local(config):
                values = {"api_key": "", "headers": {}}
            else:
                raise
        api_key = values.get("api_key", "")
        protocol = config.get("protocol", "openai")
        if protocol == "gemini" and api_key:
            headers["x-goog-api-key"] = api_key
        elif protocol == "anthropic":
            headers["anthropic-version"] = "2023-06-01"
            if api_key:
                headers["x-api-key"] = api_key
        elif api_key:
            headers["Authorization"] = f"Bearer {api_key}"
        headers.update(values.get("headers", {}))
        return headers

    def _client(self, config: dict) -> httpx.AsyncClient:
        return httpx.AsyncClient(timeout=max(1, min(float(config.get("timeout", 60)), 600)), follow_redirects=False, trust_env=False, transport=self.transport)

    async def complete(self, config: dict, messages: list[dict], *, model: str | None = None,
                       max_output_tokens: int | None = None, json_mode: bool = False,
                       on_delta: Callable | None = None, cancel_event: asyncio.Event | None = None) -> Completion:
        validate_config(config)
        effective_model = model or config.get("model") or ("simulated-research-v1" if config.get("protocol") == "demo" else "")
        if not effective_model:
            raise ProviderError("Select a model ID before making a generation request.")
        if not messages or any(m.get("role") not in {"system", "user", "assistant"} or not isinstance(m.get("content"), str) for m in messages):
            raise ProviderError("Provider messages must contain text and a valid role.")
        cap = max(1, min(int(max_output_tokens or config.get("max_output_tokens", 1024)), int(config.get("max_output_tokens", 1024))))
        if sum(len(m["content"].encode("utf-8")) for m in messages) > 4_000_000:
            raise ProviderError("Provider input exceeds the application message size limit.")
        started = time.perf_counter()
        async def run():
            if config.get("protocol") == "demo":
                return await self._demo(config, messages, effective_model, cap, on_delta)
            try:
                async with asyncio.timeout(max(1, min(float(config.get("timeout", 60)), 600))):
                    return await self._request_completion(config, messages, effective_model, cap, json_mode, on_delta)
            except TimeoutError:
                raise ProviderError("Provider request timed out. It was not replayed because billing may be uncertain.", uncertain_billing=True) from None
        result = await _cancelable(run(), cancel_event)
        result.latency_ms = round((time.perf_counter() - started) * 1000, 2)
        result.provider_id = str(config.get("id", ""))
        result.model = effective_model
        return result

    def _payload(self, config, messages, model, cap, json_mode, streaming):
        protocol = config.get("protocol", "openai")
        capabilities = {**BASE_CAPABILITIES, **config.get("capabilities", {})}
        system = "\n\n".join(m["content"] for m in messages if m["role"] == "system")
        ordinary = [m for m in messages if m["role"] != "system"]
        base = config["base_url"].rstrip("/")
        if protocol == "gemini":
            encoded_model = quote(model.removeprefix("models/"), safe="")
            endpoint = f"{base}/models/{encoded_model}:" + ("streamGenerateContent?alt=sse" if streaming else "generateContent")
            generation: dict = {"maxOutputTokens": cap}
            if capabilities["temperature"]:
                generation["temperature"] = float(config.get("temperature", .3))
            if json_mode and capabilities["structured_output"]:
                generation["responseMimeType"] = "application/json"
            if capabilities["reasoning"] and config.get("reasoning"):
                allowed = {k: v for k, v in config["reasoning"].items() if k in {"thinkingBudget", "thinkingLevel", "includeThoughts"}}
                if allowed:
                    generation["thinkingConfig"] = allowed
            payload = {"contents": [{"role": "model" if m["role"] == "assistant" else "user", "parts": [{"text": m["content"]}]} for m in ordinary], "generationConfig": generation}
            if system:
                payload["systemInstruction"] = {"parts": [{"text": system}]}
        elif protocol == "anthropic":
            endpoint = f"{base}/messages"
            payload = {"model": model, "messages": ordinary, "max_tokens": cap, "stream": streaming}
            if system:
                payload["system"] = system
            if capabilities["temperature"]:
                payload["temperature"] = float(config.get("temperature", .3))
            if capabilities["reasoning"] and config.get("reasoning", {}).get("budget_tokens"):
                budget = int(config["reasoning"]["budget_tokens"])
                if budget < 1024 or budget >= cap:
                    raise ProviderError("Anthropic thinking budget must be at least 1024 and less than max output tokens.")
                payload["thinking"] = {"type": "enabled", "budget_tokens": budget}
                payload.pop("temperature", None)
        else:
            endpoint = f"{base}/chat/completions"
            token_parameter = config.get("output_token_parameter", "max_tokens")
            if token_parameter not in {"max_tokens", "max_completion_tokens"}:
                raise ProviderError("Output token parameter must be max_tokens or max_completion_tokens.")
            payload = {"model": model, "messages": messages, token_parameter: cap, "stream": streaming}
            if capabilities["temperature"]:
                payload["temperature"] = float(config.get("temperature", .3))
            if json_mode and capabilities["structured_output"]:
                payload["response_format"] = {"type": "json_object"}
            if streaming and capabilities.get("stream_usage", False):
                payload["stream_options"] = {"include_usage": True}
            if capabilities["reasoning"] and config.get("reasoning", {}).get("effort"):
                payload["reasoning_effort"] = str(config["reasoning"]["effort"])
        return endpoint, payload

    async def _request_completion(self, config, messages, model, cap, json_mode, callback):
        streaming = bool(config.get("capabilities", {}).get("streaming", True))
        endpoint, payload = self._payload(config, messages, model, cap, json_mode, streaming)
        headers = self._headers(config)
        # Retrying an ambiguous 5xx/read timeout may cause duplicate billing.
        # Retry only explicit 429 rejections and pre-connection failures.
        attempts = max(1, min(int(config.get("max_attempts", 3)), 3))
        async with self._client(config) as client:
            for attempt in range(1, attempts + 1):
                await self._rate_limit(config)
                try:
                    async with client.stream("POST", endpoint, headers=headers, json=payload) as response:
                        if response.status_code == 429 and attempt < attempts:
                            delay = self._retry_after(response, attempt)
                            await asyncio.sleep(delay)
                            continue
                        self._check_status(response)
                        if streaming:
                            result = await self._read_stream(response, config, messages, callback)
                        else:
                            body = await self._read_json(response)
                            result = self._parse_response(body, config, messages)
                            await _emit(callback, result.text)
                        result.attempts = attempt
                        return result
                except (httpx.ConnectError, httpx.ConnectTimeout):
                    if attempt < attempts:
                        await asyncio.sleep(min(.25 * 2 ** (attempt - 1), 2))
                        continue
                    raise ProviderError("Could not connect to the provider. Check its URL and whether the server is running.", retryable=True) from None
                except httpx.HTTPError:
                    raise ProviderError("Provider transport failed. Request was not replayed; billing may be uncertain.", uncertain_billing=True) from None
        raise ProviderError("Provider did not return a completion.")

    @staticmethod
    def _retry_after(response: httpx.Response, attempt: int) -> float:
        try:
            delay = float(response.headers.get("Retry-After", str(.5 * attempt)))
            if not math.isfinite(delay) or delay < 0:
                delay = .5 * attempt
        except ValueError:
            delay = .5 * attempt
        if delay > 10:
            raise ProviderError("Provider rate limited this request. Retry after the provider's waiting period.", retryable=True)
        return delay

    @staticmethod
    def _check_status(response: httpx.Response):
        code = response.status_code
        if 200 <= code < 300:
            return
        messages = {401: "Provider authentication failed. Check its API key.", 403: "Provider denied access to this model or account.", 404: "Provider endpoint or model was not found.", 429: "Provider rate limit reached. Try again later."}
        if 300 <= code < 400:
            raise ProviderError("Provider redirected this request. Set the final HTTPS API URL explicitly; secrets are never forwarded through redirects.")
        raise ProviderError(messages.get(code, f"Provider returned HTTP {code}. Check the model configuration; response details are redacted."), retryable=code == 429, uncertain_billing=code >= 500)

    @staticmethod
    async def _read_json(response: httpx.Response) -> dict:
        data = bytearray()
        async for chunk in response.aiter_bytes():
            data.extend(chunk)
            if len(data) > 8_000_000:
                raise ProviderError("Provider response exceeded the 8 MB safety limit.", uncertain_billing=True)
        try:
            parsed = json.loads(data)
            if not isinstance(parsed, dict):
                raise ValueError
            return parsed
        except (ValueError, UnicodeDecodeError):
            raise ProviderError("Provider returned invalid JSON.", uncertain_billing=True) from None

    def _parse_response(self, data, config, messages):
        protocol = config.get("protocol", "openai")
        try:
            if protocol == "gemini":
                candidate = (data.get("candidates") or [{}])[0]
                text = "".join(p.get("text", "") for p in candidate.get("content", {}).get("parts", []) if not p.get("thought"))
                usage = data.get("usageMetadata", {})
                finish = candidate.get("finishReason", "stop")
            elif protocol == "anthropic":
                text = "".join(p.get("text", "") for p in data.get("content", []) if p.get("type") == "text")
                usage = data.get("usage", {})
                finish = data.get("stop_reason", "stop")
            else:
                choice = (data.get("choices") or [{}])[0]
                text = choice.get("message", {}).get("content") or ""
                usage = data.get("usage", {})
                finish = choice.get("finish_reason", "stop")
            if not isinstance(text, str) or not text:
                raise ProviderError("Provider returned no text (possibly blocked, unsupported tools, or an empty completion).", uncertain_billing=True)
            return self._result(text, usage, protocol, messages, finish)
        except (KeyError, TypeError, IndexError, AttributeError, ValueError) as error:
            if isinstance(error, ProviderError):
                raise
            raise ProviderError("Provider response did not match its configured protocol.", uncertain_billing=True) from None

    @staticmethod
    def _result(text, usage, protocol, messages, finish):
        if not isinstance(usage, dict):
            raise ProviderError("Provider returned invalid usage metadata.", uncertain_billing=True)
        def count(name, default=None):
            value = usage.get(name, default)
            if value is not None and (isinstance(value, bool) or not isinstance(value, int) or value < 0):
                raise ProviderError("Provider returned invalid token counts.", uncertain_billing=True)
            return value
        if protocol == "gemini":
            input_count = count("promptTokenCount")
            output_count = count("candidatesTokenCount")
            if output_count is not None:
                output_count += count("thoughtsTokenCount", 0)
            cached = count("cachedContentTokenCount", 0)
        elif protocol == "anthropic":
            input_count = count("input_tokens")
            cached = count("cache_read_input_tokens", 0)
            if input_count is not None:
                input_count += cached + count("cache_creation_input_tokens", 0)
            output_count = count("output_tokens")
        else:
            input_count = count("prompt_tokens")
            output_count = count("completion_tokens")
            details = usage.get("prompt_tokens_details") or {}
            if not isinstance(details, dict):
                raise ProviderError("Provider returned invalid token details.", uncertain_billing=True)
            cached = details.get("cached_tokens", 0)
            if isinstance(cached, bool) or not isinstance(cached, int) or cached < 0:
                raise ProviderError("Provider returned invalid cached token count.", uncertain_billing=True)
        reported = isinstance(input_count, int) and input_count >= 0 and isinstance(output_count, int) and output_count >= 0
        return Completion(text=text, input_tokens=input_count if reported else _estimate_tokens(json.dumps(messages)), output_tokens=output_count if reported else _estimate_tokens(text), cached_tokens=max(0, int(cached or 0)), usage_source="provider" if reported else "estimated", finish_reason=str(finish or "stop"))

    async def _read_stream(self, response, config, messages, callback):
        protocol = config.get("protocol", "openai")
        pieces: list[str] = []
        usage: dict = {}
        finish = "stop"
        total_bytes = 0
        data_lines: list[str] = []
        finished = False

        async def consume(raw):
            nonlocal finish, usage, total_bytes, finished
            if raw == "[DONE]":
                finished = True
                return
            try:
                chunk = json.loads(raw)
            except ValueError:
                raise ProviderError("Provider stream contained malformed JSON. It was not replayed.", uncertain_billing=True) from None
            if not isinstance(chunk, dict):
                raise ProviderError("Provider stream contained an invalid event.", uncertain_billing=True)
            if chunk.get("error") or chunk.get("type") == "error":
                raise ProviderError("Provider reported a streaming error. Partial output is not treated as a completed result.", uncertain_billing=True)
            delta = ""
            if protocol == "gemini":
                candidate = (chunk.get("candidates") or [{}])[0]
                delta = "".join(p.get("text", "") for p in candidate.get("content", {}).get("parts", []) if not p.get("thought"))
                usage = chunk.get("usageMetadata") or usage
                finish = candidate.get("finishReason") or finish
                finished = finished or bool(candidate.get("finishReason"))
            elif protocol == "anthropic":
                if chunk.get("type") == "message_start":
                    usage.update(chunk.get("message", {}).get("usage", {}))
                elif chunk.get("type") == "message_delta":
                    usage.update(chunk.get("usage", {}))
                    finish = chunk.get("delta", {}).get("stop_reason") or finish
                elif chunk.get("type") == "content_block_delta" and chunk.get("delta", {}).get("type") == "text_delta":
                    delta = chunk["delta"].get("text", "")
                elif chunk.get("type") == "message_stop":
                    finished = True
            else:
                choice = (chunk.get("choices") or [{}])[0]
                delta = choice.get("delta", {}).get("content") or ""
                usage = chunk.get("usage") or usage
                finish = choice.get("finish_reason") or finish
                finished = finished or bool(choice.get("finish_reason"))
            if not isinstance(delta, str):
                raise ProviderError("Provider streamed an unsupported content format.", uncertain_billing=True)
            if delta:
                total_bytes += len(delta.encode("utf-8"))
                if total_bytes > 4_000_000:
                    raise ProviderError("Provider stream exceeded the 4 MB safety limit.", uncertain_billing=True)
                pieces.append(delta)
                await _emit(callback, delta)

        async def bounded_lines():
            # Bound bytes before parsing lines: aiter_lines alone may accumulate
            # an unbounded malicious line before yielding it to the caller.
            buffer = bytearray()
            received = 0
            async for chunk in response.aiter_bytes():
                received += len(chunk)
                if received > 8_000_000:
                    raise ProviderError("Provider stream exceeded the 8 MB transport limit.", uncertain_billing=True)
                buffer.extend(chunk)
                while b"\n" in buffer:
                    line, _, rest = buffer.partition(b"\n")
                    buffer = bytearray(rest)
                    try:
                        yield line.rstrip(b"\r").decode("utf-8")
                    except UnicodeDecodeError:
                        raise ProviderError("Provider stream is not UTF-8 text.", uncertain_billing=True) from None
                if len(buffer) > 4_000_000:
                    raise ProviderError("Provider event exceeded the safety limit.", uncertain_billing=True)
            if buffer:
                try:
                    yield buffer.rstrip(b"\r").decode("utf-8")
                except UnicodeDecodeError:
                    raise ProviderError("Provider stream is not UTF-8 text.", uncertain_billing=True) from None

        try:
            async for line in bounded_lines():
                if line == "":
                    if data_lines:
                        await consume("\n".join(data_lines))
                        data_lines.clear()
                elif line.startswith("data:"):
                    data_lines.append(line[5:].lstrip())
            if data_lines:
                await consume("\n".join(data_lines))
        except (KeyError, TypeError, IndexError, AttributeError) as error:
            raise ProviderError("Provider stream did not match its configured protocol.", uncertain_billing=True) from None
        text = "".join(pieces)
        if not text:
            raise ProviderError("Provider stream completed without text.", uncertain_billing=True)
        if not finished:
            raise ProviderError("Provider stream ended before a completion marker. Partial text was not accepted as a result.", uncertain_billing=True)
        return self._result(text, usage, protocol, messages, finish)

    async def _demo(self, config, messages, model, cap, callback):
        system = "\n".join(m["content"] for m in messages if m["role"] == "system")
        prompt = next((m["content"] for m in reversed(messages) if m["role"] == "user"), "")
        if "[NOESIS_ROLE:judge]" in system:
            output = {"verdict": "insufficient_evidence", "rationale": "SIMULATED DEMONSTRATION. The workflow delivered an evaluation packet, but no sources or experiments were verified. This is a software demonstration, not a research conclusion.", "key_findings": ["Structured Judge evaluation completed in demonstration mode."], "limitations": ["No external model reasoning, literature access, or computation was performed.", "Agreement between simulated agents is not evidence."], "revision_requests": [], "rubric": {"evidence_quality": 0, "reproducibility": 0}, "simulated": True}
        else:
            role = next((role for role in ("reviewer", "synthesis", "researcher") if f"[NOESIS_ROLE:{role}]" in system), "researcher")
            output = {"content": f"SIMULATED DEMONSTRATION · {role.title()}\n\nObjective/context received: {prompt[:240]}\n\nSuggested next steps: define measurable claims, collect primary sources, compare independent explanations, and design a falsifiable test. No findings are asserted by this demonstration.", "evidence": [], "assumptions": ["The objective needs explicit scope and test criteria."], "uncertainties": ["No source has been accessed or verified.", "No real model or experiment was run."], "contradictions": [], "artifact_refs": [], "simulated": True}
        text = json.dumps(output, ensure_ascii=False)
        estimated = _estimate_tokens(text)
        if estimated > cap:
            # Preserve a valid structured response even with a small token cap.
            if "[NOESIS_ROLE:judge]" in system:
                output = {"verdict": "insufficient_evidence", "rationale": "SIMULATED: no evidence verified.", "limitations": ["Demo only."], "revision_requests": []}
            else:
                output = {"content": "SIMULATED: no research performed.", "evidence": [], "uncertainties": ["Demo only."]}
            text = json.dumps(output)
            if _estimate_tokens(text) > cap:
                raise ProviderError("Demo response needs at least 64 output tokens.")
        for i in range(0, len(text), 64):
            await asyncio.sleep(.015)
            await _emit(callback, text[i:i + 64])
        return Completion(text=text, input_tokens=_estimate_tokens(json.dumps(messages)), output_tokens=_estimate_tokens(text), usage_source="estimated", simulated=True)

    async def discover(self, config: dict) -> list[dict]:
        validate_config(config)
        if config.get("protocol") == "demo":
            return [{"id": config.get("model") or "simulated-research-v1", "name": "Simulated research (no AI)", "context_window": 32768, "capabilities": {**BASE_CAPABILITIES, "structured_output": True}, "simulated": True}]
        protocol = config.get("protocol", "openai")
        async with self._client(config) as client:
            await self._rate_limit(config)
            try:
                async with client.stream("GET", config["base_url"].rstrip("/") + "/models", headers=self._headers(config)) as response:
                    self._check_status(response)
                    data = await self._read_json(response)
            except httpx.HTTPError:
                raise ProviderError("Model discovery could not connect. Check the URL and credentials.") from None
        raw = data.get("models" if protocol == "gemini" else "data", [])
        if not isinstance(raw, list):
            raise ProviderError("Provider model discovery response was invalid.")
        result = []
        for model in raw[:5000]:
            if not isinstance(model, dict):
                continue
            if protocol == "gemini":
                if "generateContent" not in model.get("supportedGenerationMethods", []):
                    continue
                model_id = model.get("name", "").removeprefix("models/")
                item = {"id": model_id, "name": model.get("displayName", model_id), "context_window": model.get("inputTokenLimit"), "max_output_tokens": model.get("outputTokenLimit"), "capabilities": {"reasoning": bool(model.get("thinking"))}}
            else:
                model_id = model.get("id", "")
                supported = model.get("supported_parameters", [])
                item = {"id": model_id, "name": model.get("name") or model.get("display_name") or model_id}
                if model.get("context_length"):
                    item["context_window"] = model["context_length"]
                if supported:
                    item["capabilities"] = {"temperature": "temperature" in supported, "structured_output": "response_format" in supported or "structured_outputs" in supported, "tools": "tools" in supported, "reasoning": "reasoning" in supported or "reasoning_effort" in supported}
                if model.get("pricing"):
                    try:
                        item["input_price"] = float(model["pricing"]["prompt"]) * 1_000_000
                        item["output_price"] = float(model["pricing"]["completion"]) * 1_000_000
                    except (KeyError, ValueError, TypeError):
                        pass
            if model_id:
                result.append(item)
        return result

    async def test(self, config: dict) -> dict:
        started = time.perf_counter()
        models = await self.discover(config)
        selected = config.get("model", "")
        return {"ok": True, "message": "Model discovery endpoint responded. Generation and billing were not tested.", "models_found": len(models), "selected_model_found": any(m["id"] == selected for m in models) if selected else None, "latency_ms": round((time.perf_counter() - started) * 1000, 2), "simulated": config.get("protocol") == "demo"}
