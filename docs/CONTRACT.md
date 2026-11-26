# Internal implementation contract

All backend module interfaces use JSON-compatible dictionaries. Engine persists via Store. Root owns models/store/API/launcher and documentation. Engine and provider owners may add their own helper files/tests. Frontend owner owns frontend/.

## Entities

Store methods: `get(kind,id) -> dict` (KeyError if missing); `list(kind) -> list[dict]`; `save(kind, data) -> dict` (adds id if absent, created_at, updated_at and version); `delete(kind,id)`; `event(run_id,type,data) -> dict` with global integer id,timestamp,run_id,type,data; `events(run_id,after=0) -> list[dict]`. Kinds are plural: providers,agents,rooms,workflows,runs,knowledge,hypotheses,settings. Save returns isolated dictionaries. No asynchronous store methods. `Store(path)` creates schema, `recover()` marks active runs interrupted, `backup()` produces file. Global settings entity id is `global`.

Provider: id,name,protocol (`demo|openai|gemini|anthropic`),base_url,model,context_window,max_output_tokens,temperature,timeout,requests_per_minute,input_price,output_price (USD/million or null),free_eligible,capabilities {streaming,structured_output,tools,multimodal,temperature,reasoning},custom_headers (nonsecret public names only),reasoning (dict),fallback_provider_id (optional). Credentials separately via keyring. No secret in stored provider dict.

Agent: id,name,avatar,role (`researcher|reviewer|synthesis|judge`),department,provider_id,model (optional override),instructions,specialization,methodology,level,input_token_budget,output_token_budget,spending_limit,max_rounds,permissions (list),memory_enabled,independent, rubric (dict).

Room: id,name,template,objective,description. Workflow: id,room_id,name,nodes [{id,agent_id,position:{x,y},external:false}],edges [{id,source,target,mode:`auto|manual|approval`,context:`summary|full|reference`}],max_revision_rounds. External nodes wait for a pasted response without an API request.

Policy for run: mode (`free|economy|hybrid|quality`),local_only,allow_external,max_tokens,spending_limit,max_revision_rounds. Defaults demo, local_only true, allow_external false, free,64000 tokens,$0,2 revisions.

## Provider interface

`ProviderClient(secrets=None)`; `async complete(config, messages, *, model=None,max_output_tokens=None,json_mode=False,on_delta=None,cancel_event=None) -> Completion`; Completion exposes text,input_tokens,output_tokens,cached_tokens,usage_source,finish_reason,latency_ms (attribute dataclass). messages is list of {role,content}; on_delta is async callback(str). `async discover(config) -> list[dict]`; `async test(config) -> dict`. `validate_policy(config,mode,local_only)` raises ValueError. `is_local(config)` checks demo or literal loopback host. Credentials class contract to be sent by owner. API ensures consent for test/discovery.

## Engine interface

`Engine(store, providers)`; `validate(workflow) -> list[str]`; `estimate(workflow, objective, policy) -> dict`; `async start(workflow_id,objective,policy,room_id=None) -> dict` schedules background task and returns persisted run; `async resume(run_id) -> dict`; `async cancel(run_id) -> dict`; `async approve(run_id,edge_id,content=None,reject=False) -> dict`; `async inject(run_id,node_id,content) -> dict`; `async revise(run_id,node_id,instructions) -> dict`. Public `tasks` holds active tasks for shutdown. Engine may add `get(run_id)` API helper if useful.

Run: id,room_id,workflow_id,objective,status (`running|waiting|completed|failed|cancelled|interrupted`),policy,workflow snapshot,agents snapshot,providers snapshot,node_states keyed node ID ({status,output,message_id,error?}),messages (protocol records with id,sender/node_id,content,evidence,assumptions,uncertainties,contradictions,artifact_refs,usage,timestamp),approvals [{edge_id,source,target,mode,status}],judge_packet (dict|null),verdict (dict|null),usage {input_tokens,output_tokens,judge_input_tokens,judge_output_tokens,cached_tokens,cost,estimated},revision_round,created_at,updated_at. Include additional fields if needed; frontend uses these canonical fields.

## HTTP contract

- GET /api/state -> {rooms,agents,providers,workflows,runs,settings,knowledge,hypotheses,templates}; GET /api/health.
- GET /api/{rooms|agents|providers|workflows|knowledge|hypotheses}; POST creates; PUT /api/{kind}/{id} edits; DELETE removes. Providers POST/PUT may contain api_key and secret_headers; response masks as has_api_key. Empty api_key preserves existing key; explicit DELETE /api/providers/{id}/key clears it.
- POST /api/providers/{id}/test and /models with {allow_external:boolean}; test -> dict, models -> {models:[{id,...}]}.
- GET/PUT /api/settings -> policy plus theme; POST /api/backup -> {path}.
- POST /api/workflows/{id}/validate -> {valid,errors}; POST /api/workflows/{id}/estimate {objective,policy} -> dict.
- POST /api/runs {workflow_id,room_id?,objective,policy} -> run (202); GET /api/runs/{id}; GET /api/runs/{id}/events?after=0 -> SSE (event: update, data: run snapshot; event: log, data: audit event).
- POST /api/runs/{id}/cancel or /resume (empty JSON); /approve {edge_id,content?,reject?}; /external {node_id,content}; /revise {node_id,instructions}.
- GET /api/runs/{id}/export -> JSON of run plus events; GET /api/export -> sanitized full project JSON.
- Knowledge: title,room_id,content,source_url,verification (`unverified|accessed|verified`),tags. GET /api/knowledge/search?q=&room_id= returns list; initial plain text ingestion uses POST knowledge with pasted content. Hypotheses: room_id,title,mechanism,predictions,falsification,status,evidence (list).

API uses status 400/409 for invalid requests with {detail:string}. Credentials errors redact provider responses. Settings seeded demo provider plus 4 specialist agents, one research room and 4-node hybrid graph (two researchers -> reviewer -> judge). No completed runs or fabricated metrics seed data.
