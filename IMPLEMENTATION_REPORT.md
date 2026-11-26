# NOESIS 0.1.0 implementation report

Completed on 2026-11-26. The deliverable is a working local foundation and orchestration release, with selected persistent research features. It does **not** complete every feature in the five-phase brief.

## Completed functionality

- Windows `start.bat` entry point, Python 3.12 selection/install attempt, isolated environment, pinned installation, idempotent dependency checks, database initialization, conflict-aware loopback port selection, browser launch and logs.
- React/TypeScript research interface with dark/light themes, responsive layouts, keyboard shortcuts, real usage statistics and operational navigation. No dormant experiment/meeting/benchmark controls are presented.
- Persistent rooms and independently configurable agents, professional-role templates, custom instructions, model overrides, hierarchy metadata and budgets.
- Visual graph creation/editing, agent nodes, directional edges, auto/manual/approval modes, context transfer policy, layout, zoom/minimap, validation, import/export, duplication and versioned saves.
- Single-agent, sequential, independent parallel and hybrid research execution. Models cannot change graph topology or run commands.
- Pasted external responses, editable/redacted manual transfers, human checkpoints, explicit cancellation/resume, immutable original-output history and checkpoint recovery.
- Compact Judge evaluation packets, strict verdict normalization, evidence limitations, separate Judge usage, targeted downstream revisions and bounded rounds.
- Provider adapters for demo, OpenAI-compatible, native Gemini and native Anthropic protocols. OpenRouter/Ollama/LM Studio presets and compatible custom endpoints; capability-aware parameters, streaming, cancellation, bounded retries, catalog discovery/testing and explicit fallback policy.
- OS credential storage, local-only checks, Free Mode, conservative pre-dispatch reservations, unknown-price blocking, malformed-usage handling, backups, migrations and sanitized exports.
- Room-scoped knowledge notes, text ingestion, keyword search/retrieval, provenance labels and hypothesis records with predictions/falsification criteria.

## Partially implemented capabilities

| Area | Present | Remaining |
|---|---|---|
| Research memory | Room-scoped keyword retrieval of relevant notes, original messages, source metadata | Embeddings, semantic retrieval, PDF/Office parsing, richer dataset indexing |
| Evidence | Human-recorded unverified/accessed/verified state; model assertions cannot verify citations | Live source access, independent automated verification and scholarly connectors |
| Communication | Per-edge transfer policies, human checkpoints and external paste | Attachments in transfers, interactive multi-agent meeting/mention controls, cross-room authorization workflow |
| Judge | Structured packets, verdicts, original response inspection, targeted revisions | Model-driven selective retrieval tools, richer configurable decision rubrics/independence constraints |
| Costs | Per-run and per-agent-per-run limits, conservative reservations, usage provenance | Cumulative room/account/day caps, invoice reconciliation, cache discount pricing, automatic routing and quality-per-dollar benchmarks |
| Graphs | Deterministic DAGs and explicit bounded revision closure | Conditional branches, general feedback loops and computational/retrieval tool nodes |
| Provider capabilities | Capability metadata and tested text protocols | Real account validation, tool invocation, images/multimodal input, vendor-specific noncompatible APIs |
| Windows packaging | One-click entry, prebuilt frontend, verified Python-present installation | Missing-Python winget/UAC clean-machine verification; signed standalone installer and bundled portable runtime |

## Remaining scientific and intelligence work

No arbitrary generated Python execution, isolated compute worker, scientific simulation framework, live dataset connectors, financial backtests, trade execution, statistical strategy validation, experiment artifacts, failure database, autonomous meeting engine, controlled model benchmark harness or learned routing is claimed. These remain phases 3–5. The hypotheses registry records proposals and human assessments, not proof. No research-quality improvement or token-saving benchmark has been invented.

## Architecture decisions

React/TypeScript/Vite and React Flow provide the graph workbench. FastAPI serves the prebuilt assets and a localhost-only API. SQLite uses transactions, WAL, migrations, configuration versions and append-only audit records. A small async scheduler owns execution; direct provider adapters expose explicit parameters and policy checks. Python stdlib SQLite replaces the suggested ORM to keep this single-user foundation small. No Redis, Kubernetes, mandatory Docker, PostgreSQL or desktop runtime is needed.

The initial web-framework pins were upgraded during review to FastAPI 0.165.0 and Starlette 1.10.0 after relevant Windows static-file and Range-header advisories were found. See SECURITY.md for the primary sources and scope.

## Verification results

- **61 automated Python tests passed:** 27 engine/context, 19 provider/credential, 10 API, 3 store and 2 launcher checks. The suite covers all twenty initial acceptance behaviors with the scope stated in docs/ACCEPTANCE.md.
- **Strict TypeScript check and Vite production build passed.** Production frontend dependency audit reported zero known vulnerabilities. This is not a comprehensive penetration test.
- **Python dependency consistency check passed.** One test-only deprecation warning remains: Starlette recommends a future migration from its HTTPX TestClient compatibility path. The actual provider HTTPX adapter remains supported by its fixtures.
- **Native Windows launcher passed:** `start.bat --check`, normal local server startup, and repeated execution skipping unchanged dependencies. A fresh copy in `work/NOESIS path with spaces` created an isolated environment, installed locked packages, initialized schema 1 and passed an idempotent repeat. Prebuilt assets worked without Node dependencies in that copy.
- **Installation failure handling passed:** sandbox DNS denial exited cleanly with an understandable log; retry with authorized network access recovered the same installation. The missing-Python winget branch was not exercised because Python was installed.
- **Windows Credential Manager passed:** synthetic temporary credential write/read/delete, outside sandbox restrictions; no real provider secret used.
- **Browser walkthrough passed:** demo hybrid execution, approval checkpoint, preserved caveats, structured Judge verdict, distinct token counts, persistent reopen, graph validation, new graph/external-node save, pasted response with zero API usage, hypothesis creation, provider catalog-check UI, narrow 420px layout and dark/light themes. Browser console error log was empty.
- Browser testing found and fixed two display/estimate defects: demo discovery now recognizes its configured model ID, and external-response nodes now estimate zero API tokens/cost. Both have regression tests. Human-supplied outputs are visibly attributed and original raw responses are inspectable.

## Known limitations

Cloud/local model inference has not been tested against the user's own accounts or model servers. Protocol fixtures prove request handling, not live model quality, availability or billing. API connection tests use model discovery and do not generate a completion. OpenRouter free eligibility, other cloud quotas and prices must be configured correctly. A loopback gateway may relay traffic externally.

Budget limits are scoped to one run, including its revisions; multiple runs have separate limits. Provider billing can exceed declared metadata or continue after cancellation. Conservative estimates may reject otherwise valid long contexts. Recovery requires explicit human action and can repeat an uncertain unfinished call if the director chooses resume.

This is a single-user localhost application, not a multi-user or internet-hosted service. Stored research and backups are unencrypted; keys are OS-backed. Audit immutability is enforced by the application/database, not against a machine administrator. Deleting a knowledge record removes its active view but preserves versions and any references in run history/backups.

## Installation and next steps

Extract the supplied ZIP and double-click `start.bat`. The first install needs internet access for pinned Python packages and Python 3.12 if absent. The demo subsequently runs without an API key. See USER_GUIDE.md for cloud authorization, provider settings, manual forwarding, Judge review and recovery.

Recommended next development order: (1) validate chosen real local/cloud models with small controlled tasks; (2) add a separately isolated compute worker and reproducible experiment schema; (3) add authenticated literature connectors and document parsing with provenance; (4) establish objective benchmark datasets before measured routing/cost optimization; (5) add controlled meetings, conditional graph execution and global budget ledgers; (6) validate/sign a portable Windows installer on clean machines.

A bundled-runtime distribution is feasible, but embedding Python plus compiled scientific packages needs separate license, update, antivirus/signing and clean-machine tests. This release provides the maintainable source plus prebuilt UI and one launch entry point instead.
