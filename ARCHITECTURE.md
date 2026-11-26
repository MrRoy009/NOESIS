# NOESIS architecture

NOESIS is a single-user local research workbench. FastAPI binds to 127.0.0.1 and serves a prebuilt React/TypeScript interface. SQLite stores projects (rooms), agents, provider metadata, workflow versions, checkpointed runs and append-only events. API keys stay in the operating system credential store. No paid account is needed to start.

```mermaid
flowchart LR
  UI[React research workbench] --> API[FastAPI local API]
  API --> DB[(SQLite snapshots and audit events)]
  API --> ENGINE[Deterministic async DAG engine]
  ENGINE --> POLICY[Privacy and budget reservation]
  POLICY --> ADAPTER[Provider adapters]
  ADAPTER --> DEMO[Simulated demo]
  ADAPTER --> LOCAL[Loopback local model]
  ADAPTER --> CLOUD[Authorized cloud provider]
  ENGINE --> JUDGE[Compact Judge packet]
  API --> KEYS[OS credential store]
```

## Boundaries

- `backend/noesis/app.py`: validated HTTP API, same-origin protection, lifecycle, static assets.
- `models.py`: validated configuration schemas; `store.py`: SQLite migration, snapshots, revision history, append-only audit and backups.
- `engine.py`: deterministic scheduler, checkpoints, approvals, manual injection, revisions and accounting. Each run snapshots workflow, agents, providers and policy so edits cannot silently alter a running experiment.
- `context.py`: bounded context and Judge packet construction. Content is untrusted data; originals remain addressable in immutable events.
- `providers.py`: explicit protocol/capability adapters, streaming, discovery, timeouts and bounded retries; `credentials.py`: secret persistence.
- `frontend/`: operational workspaces, editable graph, output inspection, provider/agent forms and human decisions.
- `scripts/`: Windows bootstrap and distribution checks; `tests/`: behavioral and protocol fixtures.

## Execution semantics

Workflow nodes reference agent configurations; role `judge` produces a structured verdict. Directed edges specify `auto`, `manual` or `approval` and transfer `summary`, `full` or `reference`. Reject cycles and unknown references before executing. Independent ready nodes run concurrently with serialized budget reservations. Every node receives the original objective and only authorized upstream content. Pasted external outputs are human supplied and attributed accordingly.

Manual transfer pauses until the director submits edited text; an approval edge can approve or reject the transfer. Runs persist waiting states indefinitely. Revisions are explicit bounded reruns of a selected node and its downstream closure, preserving all prior messages; no unbounded autonomous debate. Interrupted in-flight nodes stay uncertain until explicitly resolved, whereas completed nodes are never silently rerun.

The Judge receives objective, bounded findings, assumptions, contradictions, evidence/artifact references, limitations and verification requirements. Original responses remain retrievable. Unparseable verdicts become insufficient evidence, never automatic approval. A verdict is a model assessment, not scientific proof.

## Data and security

SQLite uses WAL, explicit transactions and numbered migrations. Versioned entities retain prior configurations. Events cannot be updated/deleted through the application or SQL triggers. Backups use SQLite's backup API. UI rendering escapes model content. Host and Origin checks restrict local browser access; no permissive CORS. Keys and sensitive custom headers are excluded from exports and API snapshots. Remote provider calls require local-only to be off and explicit external consent. Free Mode validates every model/fallback independently. The MVP has no autonomous shell, financial execution or arbitrary Python execution.

## Costs and context

Reservations include conservative prompt estimates and bounded output before every concurrent request; no request can spend another node's reservation. Provider reported usage is recorded separately from estimates, including cached tokens. Interrupted/failed calls can consume quota, so reservations are retained conservatively. Unknown price metadata cannot support paid calls with a hard budget. External provider quotas and actual billing cannot be guaranteed by a local application. No free-to-paid fallback is implicit.

## Roadmap boundaries

The initial deliverable targets phases 1–2, plus selected persistent research primitives where verified. Advanced conditional/tool graphs, general autonomous meetings, retrieval embeddings, live literature sources, scientific computation, quantitative backtesting and measured routing remain separate milestones. Their absence must be reflected in the UI and final report, not represented by fake results or inert controls.

## Primary references used

- [FastAPI lifespan](https://fastapi.tiangolo.com/advanced/events/)
- [Python 3.12 sqlite3](https://docs.python.org/3.12/library/sqlite3.html)
- Protocol-specific references and test coverage are documented alongside provider implementation.
