# Initial acceptance evidence

This matrix maps the brief's 20 initial criteria to implemented behavior and reproducible checks. Automated tests use a temporary SQLite database and either the explicitly simulated demo or controlled provider fixtures. Passing a fixture establishes our request/response handling, not the availability, price or quality of a live remote service.

Run the Python checks from the project folder:

```powershell
.\.venv\Scripts\python.exe -m pytest -q
```

The final suite contains 61 passing tests, including 27 engine/context checks. Strict TypeScript/production build, native Windows launch, a fresh installation in a path containing spaces, idempotence, and the browser walkthrough passed. See [the implementation report](../IMPLEMENTATION_REPORT.md) for exact evidence and remaining verification limits; native results are recorded separately from fixtures.

| # | Initial requirement | Implemented behavior and evidence | Scope or limit |
| --- | --- | --- | --- |
| 1 | Launch through start.bat | Actual Windows startup and --check passed; fresh installation in a path containing spaces and idempotent repeat passed. Bootstrap selects Python 3.12, prepares dependencies/database/frontend and starts the local server. | Missing-Python/winget and administrator-dialog paths require separate clean-machine testing. |
| 2 | Open without purchasing API credits | `test_api.py::test_start_without_credentials_and_demo_hybrid` starts the API, checks health and executes demo research. | Demo responses are simulated and carry no claims of research validity. |
| 3 | Configure supported cloud or local provider | `test_api.py::test_provider_keys_never_reach_database_or_exports` exercises provider persistence; protocol fixture tests cover OpenAI-compatible, Gemini and Anthropic request shapes. | Exact live models/capabilities/prices remain user configuration. |
| 4 | Test provider connectivity | `test_providers.py::test_discovery_and_connection_test_never_generate`; API demo connection test. | Tests verify non-generating discovery. A service without a model-list endpoint may require separate diagnosis. No credentialed cloud/live local model test is claimed. |
| 5 | Create at least three independent agents | `test_api.py::test_create_three_independent_agents_and_persist_roles`. | Configurations are independent; model competence is not inferred from assigned titles. |
| 6 | Assign different roles and models | Same API test stores three roles, independent instructions and model overrides; adapter tests verify effective model requests. | Free Mode refuses a cloud model override not registered in its provider configuration. |
| 7 | Create hierarchical workflow | Seeded four-node hybrid graph plus graph CRUD/validation; `test_engine.py::test_validation_rejects_cycles_and_missing_agents`. | Directed edges control order; arbitrary hierarchy levels are metadata. Cyclic graphs are rejected. |
| 8 | Execute sequentially or in parallel | `test_sequential_propagates_only_authorized_parent`; `test_parallel_roots_have_independent_contexts`. | Independent ready nodes run concurrently in scheduling waves. |
| 9 | Manually forward responses | `test_manual_pause_redaction_and_resume`; `test_manual_text_overrides_reference_mode_without_metadata_leakage`. | Edited transfers omit original metadata to prevent redaction leaks. Original responses remain in history. |
| 10 | Automatically forward information | Sequential/parallel engine tests inspect the actual downstream provider payload. `test_semi_automatic_approval_preserves_metadata` and `test_rejected_transfer_never_reaches_judge` cover checkpoints. | No room-wide broadcast; only configured incoming edges transfer content. |
| 11 | Submit compressed Judge packet | `test_demo_hybrid_end_to_end_and_distinct_judge_usage`; `test_summary_keeps_caveats_and_original_reference`. | Compression is deterministic extraction, not an evaluated semantic summarizer. Explicit caveats/references are retained; oversized packets fail budget checks. |
| 12 | Receive structured verdict | Demo end-to-end test and `test_invalid_judge_output_is_insufficient_not_approved`. | Invalid output fails closed to insufficient evidence. A verdict is a model assessment. |
| 13 | Request targeted revisions | `test_targeted_revision_only_reruns_target_and_descendants`. | Explicit director action resets only the target/downstream closure. Revision, execution and token/cost limits still apply. |
| 14 | Inspect original responses/evidence | Run messages retain raw content, structured caveats and provenance; immutable completion/external-response events preserve full records. `test_api.py::test_run_export_paginates_entire_audit` verifies complete export beyond a single page. | References are inspectable by the human; models do not have a selective source-retrieval tool. |
| 15 | Track Judge separately from total tokens | Demo engine/API tests assert nonzero Judge counts smaller than system totals; usage records distinguish sources. | Estimated/simulated counts are not provider-reported measurements. |
| 16 | Enforce execution and spending limits | `test_spending_limits_block_before_dispatch`; `test_parallel_budget_reservations_are_atomic`; `test_missing_provider_usage_keeps_conservative_reservation`; `test_malformed_usage_retains_reservation_and_stops_followup`; bounded revision test. | Limits are per run and per agent within that run. No cumulative room/account/day cap. Configured prices cannot guarantee provider billing. |
| 17 | Save and reopen projects | `test_api.py::test_persistence_after_server_restart`; `test_store.py::test_persistence_versions_and_immutable_history`. | Rooms represent project workspaces; agent/provider configurations are institute-wide. |
| 18 | Recover interrupted workflows safely | `test_restart_preserves_completed_outputs_and_waits_for_approval`; `test_shutdown_cancellation_marks_interrupted_not_user_cancelled`; `test_cancellation_retains_uncertain_usage_and_checkpoint`; store recovery test. | Recovery pauses for explicit action. Retrying an uncertain unfinished call can incur a second charge; previous reservations remain consumed. |
| 19 | Prevent paid requests in Free Mode | `test_free_mode_blocks_paid_calls`; `test_free_primary_never_silently_falls_back_to_paid`; provider policy fixtures. | Free eligibility/quotas are configurable and depend on the service. Wrong declared prices cannot be independently reconciled to an invoice. |
| 20 | Test core without external credentials | Demo hybrid engine/API tests, approvals and Judge flow all run without live AI credentials. | Demonstration findings and verdicts are explicitly simulated. |

## Additional security and reliability checks

- `test_live_privacy_toggle_blocks_next_remote_node` and `test_external_consent_required`: local-only and external-consent checks apply before calls.
- `test_memory_is_room_scoped` and API room-isolation checks: selected knowledge cannot silently cross room boundaries.
- `test_judge_packet_never_trusts_model_claimed_verification`: model text cannot set stored source verification.
- `test_local_gateway_explicit_prices_are_budgeted`: declared nonzero loopback service prices still consume the budget.
- Provider fixtures: cancellation, bounded retry on definitely unaccepted requests, no replay after partial streams, redirects do not forward secrets, native streaming variants and malformed usage handling.
- Store tests: backup reopen, isolated snapshots, durable versions, recovery and SQL triggers preventing event mutation/deletion.
- API tests: hostile Host/Origin/Fetch-Site rejection, JSON-only mutations, credential masking, safe validation errors, reference integrity and export pagination.

## Not established by this evidence

The tests do not establish improved scientific accuracy, reduced Judge workload relative to a controlled single-model baseline, lower total cost per correct answer, current cloud free-tier eligibility, or the quality of any financial strategy. These require real controlled benchmarks and evidence. No experiment runner, live literature search, autonomous meeting engine, backtester, embedding search or dynamic model router is claimed as completed.

Browser appearance, interactive graph behavior, packaged contents and native launcher idempotence have separate release evidence. Missing-runtime clean-machine installation and live-provider inference remain unverified. Later phases remain incomplete until implemented and tested.
