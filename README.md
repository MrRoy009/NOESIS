# NOESIS

A local, human-directed multi-agent research workbench. Configure independent specialists, connect them in an editable workflow, control information transfers, and submit compact research packets to a separate Judge.

**This is an operational foundation release, not the complete five-phase research platform.** Demonstration responses are clearly simulated. Live provider inference requires your own configured model endpoint and has not been verified against your accounts.

## Start on Windows

1. Extract the complete distribution to a writable folder.
2. Double-click **start.bat**. The first launch needs internet access to install pinned Python packages. If compatible Python is missing, the launcher attempts a per-user Python 3.12 installation through Windows Package Manager.
3. Keep the launcher window open. NOESIS opens in your default browser, normally at `http://127.0.0.1:8765`. A nearby free port is selected if that port is occupied.
4. Use the seeded demonstration team without credentials. Start a run, review the transfer checkpoint, then approve it to obtain the simulated Judge verdict.

Python 3.12 on Windows is the tested environment. The complete distribution includes the built frontend, so Node.js is unnecessary for normal use. No AI model downloads, subscription, API key or Docker installation is required to launch. Installation errors appear in `logs/bootstrap.log`. Rerunning start.bat preserves research data and skips unchanged dependency installation.

## Working capabilities

- Dark/light research workbench; rooms, specialist configurations, graph editing and run history.
- Single-agent, sequential, parallel and hybrid DAG workflows; zoom, minimap, automatic layout, import/export and duplication.
- Independent agent instructions, provider/model selection, configurable hierarchy, token limits and per-run spending caps.
- Automatic transfers, human checkpoints, edited/redacted manual forwarding and pasted external-model nodes.
- Compact Judge packets, validated verdict schema, preserved original outputs and bounded targeted revisions.
- Demo, OpenAI-compatible, Gemini and Anthropic adapters; OpenRouter, Ollama and LM Studio presets; custom documented compatible endpoints.
- Streaming API events, cancellation, bounded retries, explicit fallback configuration, model-catalog connectivity checks and discovery.
- Local-only policy, Free Mode checks, OS-backed credentials, unknown-price blocking and conservative concurrent budget reservations.
- SQLite persistence, configuration versions, append-only audit records, interruption recovery, backups and JSON exports.
- Room-scoped knowledge notes, plain-text ingestion, keyword retrieval and hypothesis registry. Verification labels record a human assessment; they do not verify sources automatically.

## Boundaries

The initial release does not execute generated Python or trades. General computational experiments, real backtesting, semantic embeddings, PDF/Office parsing, live literature connectors, automatic model selection, measured quality benchmarks, advanced meetings and conditional/feedback tool graphs remain roadmap work. Graph feedback is implemented as explicit bounded targeted revision, not a cyclic scheduler. Profiles control policy for the models you select; they do not automatically route by task complexity.

Budgets apply **per run** and **per agent within that run**, including revisions. The usage dashboard aggregates runs for inspection; it is not a global account billing cap. Actual invoices depend on truthful configured prices and provider behavior. An interrupted HTTP request may still be billed. A loopback inference server can relay to a cloud service; configure that server separately for genuine offline inference.

## Documentation

- [User guide](USER_GUIDE.md)
- [Architecture and tradeoffs](ARCHITECTURE.md)
- [Implementation plan and checklist](IMPLEMENTATION_PLAN.md)
- [Implementation report and verification](IMPLEMENTATION_REPORT.md)
- [Acceptance criteria mapping](docs/ACCEPTANCE.md)
- [Provider protocols and limitations](docs/PROVIDERS.md)
- [Security model](SECURITY.md)
- [Changelog](CHANGELOG.md)

## Development

The application consists of a React/TypeScript/Vite frontend and a FastAPI/SQLite backend. No enterprise infrastructure is required.

```powershell
# From the extracted project directory, after start.bat has prepared .venv:
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.\.venv\Scripts\python.exe -m pytest -q

# Frontend source development requires Node.js 20.19+:
cd frontend
npm ci
npm run build
```

The bootstrap uses `requirements-lock.txt`; direct requirements and dev dependencies are pinned separately. `frontend/package-lock.json` locks the frontend dependency tree. Database files stay in `data/` by default; credentials are outside the database in Windows Credential Manager. Set `NOESIS_DATA_DIR` and `NOESIS_PORT` as environment variables to override locations/port; `.env` is only an example and is not automatically loaded.

Close the launcher to stop the server. Make a backup in Settings before replacing application files. To restore a database backup, stop NOESIS and restore it into a fresh data directory, then set NOESIS_DATA_DIR to that directory. Do not replace a live SQLite database or copy only its main file while a WAL is active.
