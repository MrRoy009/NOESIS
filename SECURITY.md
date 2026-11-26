# NOESIS security model

NOESIS is a single-user application for a trusted local Windows account. Its
security boundaries limit accidental disclosure, unintended model spending, and
actions induced by untrusted research content. It is not a multi-user service,
an operating-system sandbox, or a defense against malware already running as the
same user. Keep its backend bound to loopback; exposing it to a LAN or the
internet is outside this release's supported configuration.

## Local HTTP and browser boundary

The Windows launcher starts Uvicorn on `127.0.0.1`. The backend serves the
prebuilt frontend on the same origin, checks the Host header against local
hosts, rejects mismatched Origin headers and cross-site browser requests, and
does not enable permissive CORS. These checks reduce cross-origin browser access
and DNS-rebinding exposure. They do not authenticate another local process,
which can send HTTP requests directly.

The application sets a same-origin Content Security Policy, blocks embedding
with `frame-ancestors 'none'`, disables content sniffing, sends no referrer, and
marks API responses `no-store`. Model outputs are rendered as text through
React; they are not evaluated as HTML or JavaScript. JSON configuration is
schema-validated. API mutation request bodies are bounded at 2 MB during receipt.

No login, account roles, TLS termination, remote-session authentication, or
multi-tenant isolation is implemented. Rooms provide research-context separation
inside one trusted account, not security boundaries between different users.

## Credentials

API keys and secret headers are stored in an OS keyring, separately from SQLite,
workflow snapshots, project exports, and backups. Supported production keyring
backends are Windows Credential Manager, macOS Keychain, Secret Service, and
KWallet. Unknown, chained, or plaintext backends are rejected; there is no
plaintext file fallback. Failure to access a keyring prevents secret writes.
Demo and uncredentialed local inference do not require secret storage.

API responses expose key presence rather than the key. Authentication-bearing
headers must use `secret_headers`; public `custom_headers` rejects common
credential names and transport-control headers. Provider URL credentials and
query strings are disallowed. Provider errors omit response bodies and request
headers, and validation errors do not echo submitted key values. Research text
and public custom-header values are still ordinary user data: do not paste API
keys into prompts, notes, or a misleadingly named public header.

On 26 November 2026, a synthetic credential write/read/delete smoke test passed
against the actual Windows Credential Manager in this development environment.
No real API credential was used, and the temporary test credential was removed.
Other operating-system keyrings have not been live-tested in this build. OS
credential protection does not prevent programs running as the same authorized
user from accessing credentials.

## External transmission and providers

Local-only privacy mode blocks external AI requests and model-discovery requests.
The engine checks the current global local-only setting before subsequent model
calls, including resumed runs. Enabling it does not recall data already sent or
cancel a request a provider has already accepted. External runs require explicit
transmission authorization, and remote provider URLs must use HTTPS.

The HTTP adapter disables environment-derived proxies and does not follow
redirects, so an endpoint redirect cannot automatically forward credentials to
another host. Responses have transport/content size bounds, timeouts, and a
maximum of three attempts for explicit rate-limit rejections or pre-connection
failures. Partial streams, read timeouts, and ambiguous server errors are not
automatically replayed. Incomplete streams are failed results.

A loopback URL proves only that NOESIS connects locally. Ollama or another local
gateway may itself relay requests to a cloud service. Obvious cloud-model
suffixes are blocked in local-only/Free Mode, but that is not a general proof of
offline inference. Configure a truly offline inference server and local model
when that guarantee is required. The application does not download local models
automatically. Initial installation may contact package repositories to install
declared dependencies; the research privacy setting applies to application
provider/research traffic, not dependency installation.

Custom endpoints are explicitly configured by the director. They are not chosen
from instructions in model output. A configured provider is trusted to process
the data authorized for it; NOESIS cannot control its retention, upstream routing,
account billing, or execution environment. See [provider details](docs/PROVIDERS.md).

## Spending and execution bounds

Before each model call the engine reserves a conservative byte-based prompt
bound and maximum output tokens. Concurrent nodes within a run share serialized
reservations. Run limits and each agent's input, output, spending, and execution
round limits are enforced across that run, including revisions and fallbacks.
Agent limits are **per run**, not lifetime totals across concurrent or historical
runs. Workspace, provider-account, daily, room, and lifetime aggregate spending
caps are not implemented.

Free Mode checks the exact configured model and any fallback; external providers
require explicitly declared free eligibility and zero input/output prices.
OpenRouter also requires a `:free` model or `openrouter/free`. A free/local
primary is never silently replaced with a paid fallback. Unknown external prices
cannot support a budgeted generation call. Explicit nonzero prices on a local
gateway are accounted for as configured.

Provider-reported tokens are distinguished from estimates. Dollar amounts are
calculations from configured prices, not a reconciliation with the provider's
invoice. Missing usage retains conservative reservations; uncertain interrupted
calls may already be billed. Unexpected usage above the reserved bound stops
further calls in that run. Remote pricing changes, hidden charges, an inaccurate
price configuration, or a provider ignoring output limits can still exceed the
client's expectation. Use provider-side spending limits where available.

The graph engine rejects cycles and limits revision rounds. Manual and approval
edges pause until a human decision; rejected transfers do not reach recipients.
Edited transfers do not silently retain unredacted source metadata. Completed
responses remain in history. A server restart pauses interrupted runs rather
than automatically repeating them; explicit resume may issue a new request for
an interrupted node and retains its prior uncertain reservation.

## Research content and tool execution

Agent responses, pasted external outputs, and retrieved knowledge are untrusted
data. They are placed inside structured user payloads with separate system
instructions. The Judge receives an extractive evaluation packet with source
references and caveats. A model cannot mark its own citations as verified:
the packet uses only matching room knowledge records marked verified by a human.
That status is a user assertion, not automatic proof that a source supports a
claim. Invalid structured verdicts become insufficient evidence.

These measures mitigate prompt injection; they cannot guarantee a model will
ignore malicious text or reach a correct conclusion. Judge approval and model
agreement are not scientific proof. The human director remains responsible for
decisions based on research output.

This release has **no model-directed shell, arbitrary Python runner, autonomous
network research tool, MCP tool executor, or trading execution**. Declared tool
and multimodal capabilities are metadata; provider responses do not authorize
host actions. Installation scripts execute known setup commands, not generated
research code. Arbitrary-code experimentation is deferred until an isolated
runner can enforce filesystem, network, CPU, memory, and wall-time restrictions.
It must not be added as an unrestricted host subprocess.

## Persistence, audit, deletion, and backups

SQLite stores research data locally using transactions and WAL. Configuration
versions and execution events preserve provenance. Audit events have SQL triggers
rejecting update/delete, and the application exposes no event-edit operation.
These records are not signed or tamper-proof: the OS account owning the database
can modify files, drop triggers, or replace backups.

Deleting a knowledge record, agent, workflow, or provider removes the active
record. Historical versions, completed run snapshots, audit events, exports, and
previous backups may retain the old content. This is not secure erasure. Removing
an API key/provider clears its stored credential separately; keys were never
part of database backups. Full research-data removal requires closing the app
and managing its database files, backups, and separately saved exports. No secure
erasure guarantee is made for filesystem or storage-device remnants.

The research database, backups, and exports are not application-encrypted. Protect
them using the account's filesystem permissions and disk protection where
appropriate. Backups use SQLite's consistent backup API; restoration is currently
a manual operation with the app stopped.

## Dependency review and maintenance

The runtime pins FastAPI **0.165.0** and Starlette **1.10.0**. Earlier development
pins were replaced after review found known issues relevant to this Windows
application: [Starlette Windows UNC handling](https://github.com/Kludex/starlette/security/advisories/GHSA-wqp7-x3pw-xc5r)
and [FileResponse Range parsing](https://github.com/Kludex/starlette/security/advisories/GHSA-7f5h-v6xp-fcq8).
The selected versions also exceed the patched minimum for
[FastAPI request-parameter processing](https://github.com/fastapi/fastapi/security/advisories/GHSA-f56c-v883-vx8r).
Version availability was checked against [FastAPI on PyPI](https://pypi.org/project/fastapi/)
and [Starlette on PyPI](https://pypi.org/project/starlette/).

Provider fixtures cover request protocols, secret handling, redirect refusal,
stream termination/size limits, invalid usage, cancellation, and policy gates.
Engine/API tests cover the application boundaries separately. This is targeted
testing and a review of published advisories, not a penetration test, formal
verification, or complete automated dependency audit. Regression results and
remaining feature limitations are recorded in the implementation report.

Keep dependencies and Python maintained, rerun the behavioral test suite after
updates, and review advisories for the exact installed versions. No external
vulnerability report or message was sent during development. If reporting a
NOESIS issue, include a minimal reproduction with synthetic data and remove
credentials, private research, and database contents first.
