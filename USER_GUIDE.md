# NOESIS user guide

NOESIS runs a local research workbench with independent specialist agents, a visual workflow, human-controlled transfers and a final Judge. The included demonstration provider is a simulation for learning and testing the application. Its findings and verdicts are not research evidence.

## Start the application

1. Extract the complete distribution into a writable folder.
2. Double-click **start.bat**. Keep its window open while using NOESIS.
3. The bootstrapper creates an isolated Python environment, installs pinned dependencies when needed, initializes the database, starts the local server and opens your browser.
4. If the normal port is occupied, the bootstrapper chooses another available loopback port. The console shows the address.
5. Stop the application with Ctrl+C in its console window. Completed outputs remain saved; an interrupted call requires explicit recovery.

The prebuilt interface removes the normal need for Node.js. Python 3.12 is required for this pinned distribution. If it is missing, the Windows entry point attempts a per-user installation using Windows Package Manager. A machine without that installer needs Python 3.12 installed separately. First installation requires internet access for dependencies; the demo itself requires neither internet access nor an API key. No local AI model is downloaded automatically.

Installation diagnostics are in `logs/bootstrap.log`. The database and backups are local application data. See README and the validation record for the exact installation checks completed on this release.

## Try the complete demonstration

1. Open **Overview** and choose **New research run**, or open **Workflow studio** and select the existing research workflow.
2. Enter a research objective. Keep Free Mode, local-only privacy and a zero-dollar spending limit.
3. Choose **Estimate & review**, inspect the estimate, then start execution.
4. Two researchers work independently. Their results pass to the critical reviewer.
5. The default connection to the Judge is an approval checkpoint. Open **Review transfer** and approve the relevant information, or reject it.
6. Inspect **Agent outputs**, **Judge evaluation**, and **Execution details**. Original responses, caveats, token accounting and the evaluation packet remain available.
7. Export the run with its audit history, or save an output to the knowledge vault. Saved agent output starts as **unverified**.

All displayed usage comes from actual application executions. Demonstration usage is illustrative and is labeled estimated/simulated; it is not billed API usage or a quality benchmark.

## Configure providers

Use **Settings** to add or edit a provider. The application implements demonstration, OpenAI-compatible, Gemini-native and Anthropic-native protocols. Presets are editable endpoint templates, not verified catalogs of current model availability or pricing.

For a local provider, start your own inference server separately, then enter its loopback base URL and exact model ID. Examples of supported protocol shapes include Ollama's OpenAI-compatible endpoint, LM Studio, and a compatible llama.cpp server. NOESIS does not install these servers or download their models.

For a cloud provider:

1. Enter the protocol, HTTPS base URL and exact model ID supplied by that service.
2. Enter an API key if required. Keys are kept in the operating system credential store, not in the SQLite provider configuration or exported project JSON. Leaving a saved key field empty preserves it.
3. Set accurate input/output prices in USD per million tokens. Unknown prices prevent external calls because the engine cannot reserve a defensible spending amount.
4. Set the context window, maximum response tokens, timeout and rate limit. Enable only capabilities actually supported by the chosen model. Reasoning parameters must match the selected protocol and model.
5. Disable local-only privacy and explicitly authorize external access before testing or running a cloud provider. This allows selected research data to leave your computer.
6. Use the provider's connection test and model discovery controls where supported.

The connection test checks discovery/connectivity without generating a completion. Some providers do not implement discovery, so an unavailable discovery endpoint does not establish whether a completion would work. Protocol tests in this distribution use controlled fixtures; a credentialed live service must still be tested with your chosen account and model.

Custom providers such as Hydrogen can be configured only when their documented interface matches an implemented protocol. A provider name alone does not make an integration compatible. Consumer chat subscriptions do not imply API credit.

Public custom headers must not contain credentials. The API also supports separately stored secret headers. Tool and multimodal capability flags record configuration; they do not activate agent tool execution or image input in this release.

## Profiles, privacy and budgets

**Free**, **Economy**, **Hybrid**, and **Quality** are policy profiles for the models you selected. There is no automatic task-based model routing or measured quality optimizer in this release.

- **Free:** permits eligible zero-price cloud configurations, local providers and the demo; rejects paid calls and paid fallbacks. OpenRouter requires an explicitly free model identifier. Free eligibility and quotas depend on the provider and must be verified by the director. A free configuration cannot be used to override an agent to a different cloud model.
- **Economy, Hybrid and Quality:** allow configured paid models only with known prices, external authorization and sufficient run and agent spending limits. The profile label does not independently choose or upgrade models.
- **Local-only:** blocks external endpoints. Enabling it in global settings also blocks subsequent external calls in already saved runs. It cannot retract a request already sent. A custom loopback gateway can itself forward traffic; NOESIS cannot attest to the gateway's behavior.

The run token and spending limits apply to that run, including its revisions. Each agent's input, output and spending limits are also cumulative **within that run**. Two separate runs each have their own limits. There is no account-wide, room-wide or daily cumulative spending cap. The usage page can aggregate history, but that aggregate is not an enforced shared budget.

Before dispatch, the engine reserves a conservative UTF-8 byte-based input bound and the maximum allowed output. Concurrent requests cannot use the same reservation. This estimate is deliberately more conservative than typical tokenization and may reject a request that would fit a provider tokenizer. Shorten context or increase the configured limit when appropriate.

Provider-reported usage is distinguished from estimates. When a real provider omits usage, NOESIS conservatively retains the request's full reservation; an uncertain interrupted request is also retained as estimated usage. A provider reporting more usage than reserved stops further calls. Estimated costs use your configured prices and are not a provider invoice. Cached token counts are recorded; special cache discounts, provider fees and quota behavior are not automatically priced.

The provider's maximum output is a **per-request** limit; the specialist's output budget is a **per-run** limit. To allow revisions, give the specialist enough total input/output budget for multiple calls. Unknown usage may consume the full output reservation on the first call.

An explicitly configured fallback is considered only after a definitely unaccepted, retryable request. Ambiguous failures and partially received streams are not automatically replayed. A free or local zero-cost primary never silently changes to a paid fallback, even outside Free Mode.

## Create specialists and rooms

Under **Specialists**, create separate configurations for researchers, reviewers, synthesis agents and Judges. Choose their provider, optional model override, role, department, instructions, methodology, hierarchy level and limits. Several specialists can share a model while keeping separate instructions and workflow contexts. Their roles simulate professional specialties and do not establish professional credentials.

An agent's hierarchy level is a visual/configuration attribute. Directed graph connections determine execution order. Only authorized upstream output is shared; parallel researchers do not automatically see each other's responses. Memory retrieval, when enabled, uses a small keyword-selected subset from the run's room.

Under **Research rooms**, create an objective and a separate workspace. Workflows, runs, knowledge and hypotheses are associated with their room. A room template supplies an organizational label; choosing Physics Laboratory or Conference Room does not install a physics solver or a meeting engine. Agent and provider configurations are institute-wide. Cross-room automatic knowledge retrieval is blocked. The director can deliberately copy material when needed.

## Build a workflow

Open **Workflow studio** and create a graph or apply a single-agent, sequential, or parallel/review template.

1. Add the required specialists as nodes and drag them into position.
2. Connect a source node's output handle to a recipient's input handle.
3. Select a connection to choose its communication mode and context format.
4. Configure a bounded revision limit, save the graph and validate it.
5. Review the estimate and start a run.

Use arrange, zoom, minimap, JSON import/export and duplicate controls to manage graphs. Imported graphs must reference specialists available in this installation. Graph validation rejects unknown nodes/agents, duplicate connections and cycles. Independent ready nodes run concurrently in deterministic scheduling waves.

Connection modes:

| Mode | Behavior |
| --- | --- |
| Automatic | Forwards the configured context as soon as dependencies are complete. |
| Manual | Waits for the director to submit explicit text to forward. The text may be edited, redacted or replaced. |
| Human approval | Waits for approval or rejection. An unchanged approval preserves the original structured metadata. |

Context formats:

| Format | Behavior |
| --- | --- |
| Compact summary | Uses a deterministic extract of the response body and preserves explicit assumptions, uncertainties, contradictions and references. It is not an AI-written semantic summary. |
| Full response | Transfers the complete response body and structured metadata. Large content may exceed the recipient's configured budget. |
| Reference only | Transfers the message reference and structured metadata without its response body. This does not give the model an autonomous retrieval tool. |

An edited/manual transfer forwards the text you chose and its source reference. Original attached metadata is omitted so that redacted information cannot leak through evidence or caveat fields. Include any caveats and evidence references the recipient still needs in the text itself. The original remains preserved in the run history. A rejected transfer skips its recipient and dependent work; it does not produce a Judge verdict.

Nodes can be configured to wait for a pasted external response. Start the run, open **Paste response**, choose the waiting node, and submit the text. The node records human-supplied provenance and incurs no NOESIS model call. Any tokens or costs used in the external chat application are unknown to NOESIS. Downstream model calls still follow the run policy and budgets.

## Judge evaluation and targeted revisions

The Judge receives a bounded evaluation packet, not the entire room transcript. It includes the original objective, selected findings, evidence references, assumptions, unresolved disagreements, limitations and outstanding verification needs. The packet and original responses are inspectable in the interface and run export.

The possible verdicts are **approved**, **approved with limitations**, **revision required**, **insufficient evidence**, and **rejected**. Invalid structured output becomes insufficient evidence with a parsing limitation. A valid verdict is still a model assessment: agreement among models is not empirical support or proof.

The director can open **Targeted revision**, select a completed node and give precise correction instructions. The engine reruns only that node and its downstream dependents, retains every prior output, and resets affected approvals. Other completed branches remain unchanged. Revisions count toward workflow/run revision limits, specialist execution limits and the same run budgets. Judge suggestions do not trigger unbounded autonomous loops.

Original-response references support human inspection. The model does not have an on-demand source-fetching or calculation tool in this release. If the Judge needs omitted material, inspect it yourself and explicitly supply a relevant excerpt or revise the workflow.

## Stop, recover and reopen work

Use **Stop** to cancel execution or leave a waiting approval unresolved indefinitely. Cancellation closes active provider transports where possible, but a remote provider may already have accepted and billed the request.

After a server interruption, NOESIS keeps completed outputs and marks active work interrupted. Open the run, inspect its execution details and provider billing/usage if relevant, then explicitly choose **Resume** or supply an external response. Resuming does not repeat completed nodes. It can repeat an uncertain unfinished call, so its previous reservation remains counted. Configuration snapshots keep the original workflow and provider settings; editing a specialist now does not silently modify the old run. Global local-only privacy remains an overriding control.

Room and execution history reopen from the SQLite database on restart. Settings offers a database backup, and a run can be exported with its complete audit history. Project export omits provider secrets. A database backup does not contain operating-system credentials. Keep backup/export files private if the research itself is confidential.

## Knowledge, hypotheses and current limits

The **Knowledge vault** accepts pasted text, titles, source URLs and tags. Search is keyword-based and scoped to the selected room. Edit a record's status only to describe what actually happened:

- **Unverified:** no verification has been recorded.
- **Source accessed:** the director records that the source was accessed.
- **Verified by you:** the director records their own verification assessment.

Changing that status does not fetch a URL, inspect a publication or run a fact checker. A model cannot promote a claimed citation to verified merely by stating that it is verified. The Judge packet recognizes references only when they correspond to selected room knowledge records. Source access and verification automation, PDF/Excel ingestion and embedding search are not implemented.

The **Hypothesis registry** records the proposed mechanism, predictions, falsification criteria and status. A status such as experimentally supported is a human assertion and must be backed by real experiments. NOESIS does not run those experiments in this release.

Dedicated meetings, literature connectors, an isolated Python laboratory, simulations, financial backtests, trading, statistical benchmarks, conditional graph nodes, automatic research loops and performance-based routing remain future work. You can organize a sequence of reviewers or paste independently obtained calculations, but these actions do not constitute an implemented experiment or meeting system. No generated code executes on the host.

Keyboard shortcuts: **Alt+1** opens Overview, **Alt+2** opens Workflow studio, and **Ctrl+K** (Cmd+K on compatible browsers) opens Knowledge vault search. Use the top-bar theme control to switch dark/light appearance.
