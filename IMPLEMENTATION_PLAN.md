# NOESIS implementation plan

Prepared before production implementation, 2026-11-26. The workspace contained no existing application to preserve. The complete supplied brief is the product roadmap; the first release targets all twenty initial acceptance criteria through a tested vertical slice.

## Scope and milestones

1. **Foundation:** Windows start.bat, isolated Python environment, pinned dependencies, prebuilt React interface, SQLite migrations, providers and agents, offline demonstration mode. Verify API persistence, credential masking, provider protocol fixtures and installer behavior on this Windows host.
2. **Orchestration:** deterministic DAG engine, sequential/parallel/hybrid graphs, visual editing, immutable message provenance, edge-specific manual/automatic/checkpoint transfer, external pasted responses, Judge packets/verdicts, targeted bounded revisions, cancellation/recovery, free/local policy, token and cost accounting. Verify automated behavioral tests before expanding scope.
3. **Research foundation:** persistent rooms, versioned knowledge notes and text ingestion/search, hypotheses and evidence status; preserve original responses. Only implement additional research capabilities after foundation checks pass.
4. **Later scientific infrastructure:** vetted literature connectors, PDF/Office parsing, semantic retrieval, isolated computation, reproducible experiments, backtesting and failure database. No arbitrary generated code executes on the host. These require a real sandbox and empirical validation.
5. **Later optimization:** controlled benchmarks, learned routing, richer meetings, safe bounded feedback/conditional graphs, cross-project permissions. No invented research findings or quality scores.

## Architecture alternatives

| Decision | Alternatives | Choice and reason |
|---|---|---|
| Interface | Streamlit, Electron, React web app | React/TypeScript/Vite with React Flow, served by FastAPI. Rich graph interaction without Electron's runtime footprint. Node is a development dependency only. |
| Orchestration | LangGraph, agent framework, custom scheduler | Small deterministic async scheduler. Models cannot choose graph execution or bypass budgets; checkpoints and human approval states remain explicit. |
| Database | SQLAlchemy/PostgreSQL, SQLite | stdlib SQLite with schema migrations, transactions, append-only audit table and JSON entity snapshots. Avoid an ORM until relational complexity justifies it. |
| Provider layer | LiteLLM, direct adapters | Small direct adapters for OpenAI-compatible, Gemini and Anthropic protocols plus deterministic demo. Fewer hidden defaults; other vendors use explicitly compatible custom endpoints. |
| Credentials | plaintext .env, encrypted file, OS keyring | OS credential store, with no plaintext fallback. Mask secrets in API responses; header values that may contain secrets are stored there too. |
| Compute isolation | unrestricted subprocess, Docker, dedicated worker | Defer arbitrary execution until a separately provisioned restricted sandbox is available. No mandatory Docker or unsafe pretend sandbox. |

## Acceptance and validation

- Launch and initialize using start.bat, including a path with spaces and repeat invocation; verify existing prerequisites on this Windows host. Fresh-machine prerequisite installation is a separate environment-dependent check.
- Launch with no credentials. Create three independent agents and change their roles/models. Test demo and mocked native provider protocols; live paid/cloud credentials are not assumed.
- Save a graph, execute independent roots concurrently and downstream nodes in order. Persist original outputs and provenance.
- Pause on manual and checkpoint edges. Forward redacted content or reject it. Paste an external response without an API request.
- Produce a bounded Judge packet with original-output references, caveats and disagreements. Parse structured verdicts safely; malformed output must never become approval.
- Revision requests target one node and its descendants with a round limit, preserving previous events. Other branches stay intact.
- Count Judge and subordinate input/output independently. Distinguish reported/estimated usage. Reserve concurrent requests before dispatch. Block paid/free-policy violations and unknown-price paid requests.
- Save/reopen projects and interrupted runs. Recovery must require explicit resume and not invisibly repeat uncertain requests.
- Test privacy boundaries, external-call consent, hostile origins, invalid graphs, missing credentials, cancellations, budget exhaustion and credential masking.
- Build TypeScript frontend and inspect actual browser interactions. Final report separates implementation, automated fixtures, live verification and unverified integrations.

## Checklist (maintained during implementation)

- [x] Read complete brief and inspect workspace
- [x] Compare approaches, document risks, define MVP and interfaces
- [x] Foundation and launcher implemented
- [x] Provider adapters and policy tests passing
- [x] Graph scheduler and acceptance tests passing
- [x] Interface connected to persistent API
- [x] Windows launch and browser walkthrough
- [x] Documentation and clean distributable
- [x] Record remaining phases and limitations accurately

Final verification and exact remaining scope are recorded in IMPLEMENTATION_REPORT.md. Phases 3–5 are not complete. Release runtime is deliberately restricted to tested Python 3.12; other versions need a separate compatible lock and validation.

## Design risks and improvements

Model agreement is not evidence. Demo findings are visibly simulated and never scientifically validated. Evidence verification is a separate recorded human/tool action. Prompt delimiters mitigate injection but are not a security boundary; models cannot execute commands or change orchestration. Cost limits depend on configured truthful prices and provider token behavior: reserve conservative text-token estimates plus maximum output, retain uncertain usage after interruption, and stop on overrun. This bounds further calls, not a provider's billing system. Local-only forbids remote HTTP calls, including discovery/testing. Cloud transfer is disclosed and requires explicit authorization. Crash recovery favors avoiding duplicate charged calls over automatic convenience. SQLite audit immutability is application-level, not tamper-proof against the machine owner.
