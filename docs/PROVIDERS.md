# Provider adapters and credentials

NOESIS contains four text-generation protocols: a deterministic demonstration,
OpenAI-compatible Chat Completions, native Gemini `generateContent`, and native
Anthropic Messages. The demo is simulated software behavior and never asserts
that research, citation verification, or experiments took place.

## Verification status

These protocols are tested using local HTTP fixtures, including request shape,
streaming, usage, cancellation, discovery, rate limits, and sanitized errors.
No live cloud generation or local-model inference was verified during this build.
The Settings connection test calls the model discovery endpoint only; its success
does not establish generation capability, model quality, API credits, or billing.

A synthetic credential write/read/delete smoke test passed against actual Windows
Credential Manager on 26 November 2026. No real API key was used; the temporary
credential was deleted. Other operating-system keyrings remain unverified here.
The test confirms OS credential persistence, not cloud-provider connectivity.

OpenRouter and local Ollama use the OpenAI-compatible adapter. LM Studio,
llama.cpp, and custom servers can use it when their interfaces are compatible.
Other brands (such as xAI, DeepSeek, Kimi, Qwen, Groq, Mistral, Hugging Face, or
Hydrogen) are not separate verified integrations: use a documented compatible
endpoint, or route available models through OpenRouter. Model identifiers,
prices, and capabilities are configuration values, not hardcoded availability
claims. Discovery returns available metadata without silently changing settings.

## Configuration

- Base URL includes the API version path, for example OpenRouter
  `https://openrouter.ai/api/v1`, Gemini
  `https://generativelanguage.googleapis.com/v1beta`, or local Ollama
  `http://127.0.0.1:11434/v1`. Do not put API keys in URLs.
- Input/output prices are USD per million tokens. Unknown prices must remain
  unknown. A zero value is an explicit claim that the configured model is free.
- Enable temperature, reasoning, and structured output only for models that
  support them. Set the OpenAI output parameter to `max_completion_tokens` for
  models requiring that field; other compatible servers often use `max_tokens`.
- Streaming usage reporting is opt-in via `capabilities.stream_usage`. When
  usage is absent, token counts are estimates and labeled as such. Gemini
  thought tokens and Anthropic cached input tokens are included when reported.
- Custom public headers are stored in configuration. Authentication headers
  must use `secret_headers`, stored with the API key in the OS keyring. No raw
  provider error body, request header, or key is included in error messages.
- Tool/multimodal capabilities are metadata for future execution support. This
  release sends text messages only and never executes provider tool calls.
  Native Anthropic JSON output is prompt-constrained and validated by the engine,
  rather than grammar-constrained by this adapter.

## Spending and privacy boundaries

Free Mode blocks nonzero prices and requires explicitly declared free eligibility
for external providers. OpenRouter additionally requires a `:free` model or
`openrouter/free`. There is no adapter-side fallback. The engine checks fallback
policy and budget independently. A client cannot guarantee a third-party account's
actual billing terms from user-entered prices; set provider-side account spending
limits, disable paid routing, and verify the selected free quota.

Run and agent token/spending limits apply within each run, including revisions.
There is no aggregate lifetime, room, daily, or provider-account spending cap in
this release. See [the security model](../SECURITY.md) for the exact boundaries.

Local-only mode permits demo and literal loopback endpoints only; HTTP is allowed
only on loopback. Explicit cloud-model suffixes are blocked in Free/local-only
mode. A locally configured inference server can itself proxy cloud requests;
NOESIS cannot inspect its internal behavior. Use an offline model/server
configuration when offline processing is required. No proxies inherited from
environment variables or HTTP redirects are followed by the adapter.

On 429 responses the adapter honors short `Retry-After` values, up to the configured
attempt bound (maximum three). It retries pre-connection failures, but never
replays partial streams, read timeouts, or ambiguous 5xx failures because they may
already have been billed. Cancellation closes the in-flight connection; a remote
provider may still finish and bill the accepted work. Uncertain charges retain
conservative reservations in the engine. Incomplete streams are not successful
research results.

## Primary protocol references

- [Gemini content generation](https://ai.google.dev/api/generate-content)
- [Gemini model discovery](https://ai.google.dev/api/models)
- [OpenRouter API overview](https://openrouter.ai/docs/api-reference/overview)
- [OpenRouter model metadata](https://openrouter.ai/docs/api-reference/models)
- [Ollama OpenAI compatibility](https://docs.ollama.com/api/openai-compatibility)
- [Anthropic Messages](https://docs.anthropic.com/en/api/messages)
- [HTTPX async transport](https://www.python-httpx.org/async/)
- [OS keyring backends](https://keyring.readthedocs.io/en/latest/)

Documentation checked on 26 November 2026. Protocol fixtures do not replace
live-provider verification after configuring credentials and a selected model.
