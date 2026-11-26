import { useState, type FormEvent } from "react";
import { api, date, download, money, number } from "./api";
import { Badge, Empty, Field, Icon, JsonView, Modal, Stat, Status } from "./ui";
import {
  defaultPolicy,
  type Agent,
  type Policy,
  type Run,
  type Workflow,
  type Room,
  type Message,
} from "./types";

export function RunLauncher({
  workflow,
  room,
  policy,
  onClose,
  onStarted,
}: {
  workflow: Workflow;
  room?: Room;
  policy: Policy;
  onClose: () => void;
  onStarted: (run: Run) => void;
}) {
  const [objective, setObjective] = useState(room?.objective ?? "");
  const [limits, setLimits] = useState<Policy>({
    mode: policy.mode ?? defaultPolicy.mode,
    local_only: policy.local_only ?? true,
    allow_external: policy.allow_external ?? false,
    max_tokens: policy.max_tokens ?? 64000,
    spending_limit: policy.spending_limit ?? 0,
    max_revision_rounds: policy.max_revision_rounds ?? 2,
  });
  const [estimate, setEstimate] = useState<Record<string, unknown> | null>(
    null,
  );
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  function change(key: keyof Policy, value: unknown) {
    setLimits((p) => ({
      ...p,
      [key]: value,
      ...(key === "local_only" && value ? { allow_external: false } : {}),
      ...(key === "mode" && value === "free" ? { spending_limit: 0 } : {}),
    }));
    setEstimate(null);
  }
  async function submit(e: FormEvent) {
    e.preventDefault();
    setError("");
    setBusy(true);
    try {
      if (!estimate) {
        const result = await api<Record<string, unknown>>(
          `/workflows/${workflow.id}/estimate`,
          "POST",
          { objective, policy: limits },
        );
        setEstimate(result);
      } else {
        const run = await api<Run>("/runs", "POST", {
          workflow_id: workflow.id,
          room_id: room?.id ?? workflow.room_id,
          objective,
          policy: limits,
        });
        onStarted(run);
        onClose();
      }
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  }
  return (
    <Modal
      title="Start a research run"
      subtitle={workflow.name}
      onClose={onClose}
      wide
    >
      <form onSubmit={submit}>
        <Field label="Research objective">
          <textarea
            required
            rows={5}
            value={objective}
            onChange={(e) => {
              setObjective(e.target.value);
              setEstimate(null);
            }}
            placeholder="Describe the question, constraints, required evidence and desired outcome…"
          />
        </Field>
        <div className="form-grid">
          <Field label="Execution profile">
            <select
              value={limits.mode}
              onChange={(e) => change("mode", e.target.value)}
            >
              <option value="free">Free · zero paid calls</option>
              <option value="economy">Economy</option>
              <option value="hybrid">Hybrid</option>
              <option value="quality">Maximum quality</option>
            </select>
          </Field>
          <Field label="Total token limit">
            <input
              type="number"
              required
              min="256"
              value={limits.max_tokens}
              onChange={(e) => change("max_tokens", Number(e.target.value))}
            />
          </Field>
          <Field label="Run spending limit · USD">
            <input
              type="number"
              min="0"
              step="any"
              required
              value={limits.spending_limit}
              onChange={(e) => change("spending_limit", Number(e.target.value))}
            />
          </Field>
          <Field label="Maximum revision rounds">
            <input
              type="number"
              min="0"
              max="20"
              value={limits.max_revision_rounds}
              onChange={(e) =>
                change("max_revision_rounds", Number(e.target.value))
              }
            />
          </Field>
        </div>
        <label className="check-field">
          <input
            type="checkbox"
            checked={limits.local_only}
            onChange={(e) => change("local_only", e.target.checked)}
          />
          <span>Local-only privacy · block all external providers</span>
        </label>
        {!limits.local_only && (
          <label className="check-field">
            <input
              type="checkbox"
              checked={limits.allow_external}
              onChange={(e) => change("allow_external", e.target.checked)}
            />
            <span>
              I authorize this objective and connected research outputs to be
              sent to the configured external providers.
            </span>
          </label>
        )}
        <div className="notice">
          <Icon name="info" />
          <span>
            Profiles apply spending policy to your selected models. Model
            selection stays under your control. Demonstration agents return
            simulated research, not verified findings.
          </span>
        </div>
        {estimate && (
          <div className="estimate-box">
            <div className="section-line">
              <strong>Preflight estimate</strong>
              <Badge tone="mint">Review before execution</Badge>
            </div>
            <JsonView value={estimate} />
            <p className="small muted">
              Configured prices and conservative token reservations determine
              the estimate. Actual usage is recorded separately.
            </p>
          </div>
        )}
        {error && (
          <div className="notice error" role="alert">
            {error}
          </div>
        )}
        <div className="form-footer">
          <button type="button" className="button ghost" onClick={onClose}>
            Cancel
          </button>
          <button className="button primary" disabled={busy}>
            <Icon name={estimate ? "play" : "chart"} />
            {busy
              ? "Checking…"
              : estimate
                ? "Start execution"
                : "Estimate & review"}
          </button>
        </div>
      </form>
    </Modal>
  );
}

function runAgents(run: Run, agents: Agent[]): Agent[] {
  const saved = Array.isArray(run.agents)
    ? run.agents
    : Object.values(run.agents ?? {});
  return saved.length ? saved : agents;
}
export function RunPanel({
  run,
  agents,
  onRefresh,
  onError,
  onSaveFinding,
}: {
  run: Run;
  agents: Agent[];
  onRefresh: () => void;
  onError: (message: string) => void;
  onSaveFinding: (message: Message) => void;
}) {
  const [tab, setTab] = useState<"outputs" | "evaluation" | "history">(
    "outputs",
  );
  const [selectedNode, setSelectedNode] = useState("");
  const [action, setAction] = useState<"external" | "revision" | null>(null);
  const [content, setContent] = useState("");
  const [busy, setBusy] = useState(false);
  const [approvalId, setApprovalId] = useState<string | null>(null);
  const [transfer, setTransfer] = useState("");
  const savedAgents = runAgents(run, agents);
  const agentFor = (nodeId: string) =>
    savedAgents.find(
      (a) =>
        a.id === run.workflow?.nodes?.find((n) => n.id === nodeId)?.agent_id,
    );
  const pendingApprovals = (run.approvals ?? []).filter(
    (a) => a.status === "pending",
  );
  const isActive = run.status === "running";
  const nodes = run.workflow?.nodes ?? [];
  const externalNodes = nodes.filter((n) =>
    ["pending", "waiting", "interrupted", "failed", "cancelled", "skipped"].includes(
      run.node_states?.[n.id]?.status ?? "pending",
    ),
  );
  const revisionNodes = nodes.filter(
    (n) => run.node_states?.[n.id]?.status === "completed",
  );
  const usage = run.usage;
  const messages = run.messages ?? [];
  async function mutate(path: string, body: unknown = {}) {
    setBusy(true);
    try {
      await api(`/runs/${run.id}/${path}`, "POST", body);
      onRefresh();
      return true;
    } catch (e) {
      onError((e as Error).message);
      return false;
    } finally {
      setBusy(false);
    }
  }
  function openAction(type: "external" | "revision") {
    const available = type === "revision" ? revisionNodes : externalNodes;
    setSelectedNode(available[0]?.id ?? "");
    setContent("");
    setAction(type);
  }
  async function submitAction(e: FormEvent) {
    e.preventDefault();
    const ok = await mutate(
      action === "external" ? "external" : "revise",
      action === "external"
        ? { node_id: selectedNode, content }
        : { node_id: selectedNode, instructions: content },
    );
    if (ok) setAction(null);
  }
  return (
    <section className="run-panel">
      <div className="run-heading">
        <div>
          <span className="eyebrow">EXECUTION RECORD</span>
          <div className="title-with-status">
            <h2>{run.workflow?.name ?? "Research run"}</h2>
            <Status value={run.status} />
          </div>
          <p>
            {date(run.created_at)}{" "}
            <span className="mono">· {run.id.slice(0, 8)}</span>
          </p>
        </div>
        <div className="actions">
          {["waiting", "interrupted", "cancelled", "failed"].includes(
            run.status,
          ) && (
            <button
              className="button secondary compact"
              onClick={() => mutate("resume")}
              disabled={busy}
            >
              <Icon name="play" />
              Resume
            </button>
          )}
          {["running", "waiting"].includes(run.status) && (
            <button
              className="button secondary compact"
              onClick={() => mutate("cancel")}
              disabled={busy}
            >
              <Icon name="pause" />
              Stop
            </button>
          )}
          <button
            className="icon-button"
            aria-label="Export run and audit history"
            title="Export run and audit history"
            onClick={async () => {
              try {
                download(
                  `noesis-run-${run.id.slice(0, 8)}.json`,
                  await api(`/runs/${run.id}/export`),
                );
              } catch (e) {
                onError((e as Error).message);
              }
            }}
          >
            <Icon name="download" />
          </button>
        </div>
      </div>
      <p className="run-objective">{run.objective}</p>
      {run.error && <div className="notice error">{run.error}</div>}
      {run.status === "interrupted" && (
        <div className="notice warning">
          <Icon name="info" />
          <span>
            This run was interrupted. Completed outputs are preserved. Resolve
            uncertain calls before resuming to avoid duplicate provider charges.
          </span>
        </div>
      )}
      <div className="run-metrics">
        <Stat
          label="Total tokens"
          value={number(
            (usage?.input_tokens ?? 0) + (usage?.output_tokens ?? 0),
          )}
          detail={`${number(usage?.input_tokens)} in / ${number(usage?.output_tokens)} out`}
          icon="chart"
        />
        <Stat
          label="Judge tokens"
          value={number(
            (usage?.judge_input_tokens ?? 0) +
              (usage?.judge_output_tokens ?? 0),
          )}
          detail="Tracked independently"
          icon="shield"
        />
        <Stat
          label="Estimated cost"
          value={money(usage?.cost)}
          detail={
            usage?.estimated
              ? "Includes estimated token usage"
              : "Based on recorded usage & configured prices"
          }
          icon="bolt"
        />
      </div>
      {pendingApprovals.length > 0 && (
        <div className="approval-list">
          <div className="section-line">
            <h3>
              <Icon name="shield" />
              Director approval required
            </h3>
            <Badge tone="amber">{pendingApprovals.length} pending</Badge>
          </div>
          {pendingApprovals.map((a) => (
            <div className="approval-row" key={a.edge_id}>
              <div>
                <strong>
                  {agentFor(a.source)?.name ?? a.source}{" "}
                  <span className="muted">to</span>{" "}
                  {agentFor(a.target)?.name ?? a.target}
                </strong>
                <small>
                  {a.mode === "manual"
                    ? "Select, redact or rewrite the information before forwarding."
                    : "Review the information before authorizing this transfer."}
                </small>
              </div>
              <div className="actions">
                <button
                  className="button secondary compact"
                  onClick={() => {
                    setApprovalId(a.edge_id);
                    setTransfer(
                      run.node_states?.[a.source]?.output ??
                        [...messages]
                          .reverse()
                          .find((m) => m.node_id === a.source)?.content ??
                        "",
                    );
                  }}
                >
                  Review transfer
                </button>
                <button
                  className="button danger-text compact"
                  onClick={() =>
                    mutate("approve", { edge_id: a.edge_id, reject: true })
                  }
                  disabled={busy}
                >
                  Reject
                </button>
              </div>
            </div>
          ))}
        </div>
      )}
      <div className="tabs-line">
        <div className="tabs">
          <button
            className={tab === "outputs" ? "active" : ""}
            onClick={() => setTab("outputs")}
          >
            Agent outputs <span>{messages.length}</span>
          </button>
          <button
            className={tab === "evaluation" ? "active" : ""}
            onClick={() => setTab("evaluation")}
          >
            Judge evaluation
          </button>
          <button
            className={tab === "history" ? "active" : ""}
            onClick={() => setTab("history")}
          >
            Execution details
          </button>
        </div>
        <div className="actions">
          <button
            className="button ghost compact"
            onClick={() => openAction("external")}
            disabled={isActive || !externalNodes.length}
          >
            <Icon name="upload" />
            Paste response
          </button>
          <button
            className="button ghost compact"
            onClick={() => openAction("revision")}
            disabled={isActive || !revisionNodes.length}
          >
            <Icon name="refresh" />
            Targeted revision
          </button>
        </div>
      </div>
      {tab === "outputs" && (
        <div className="outputs-list">
          {!messages.length ? (
            <Empty
              title={
                isActive
                  ? "Research is in progress"
                  : "No completed outputs yet"
              }
            >
              {isActive
                ? "Independent specialists are working. Outputs appear as each execution completes."
                : "Start or resume the run to collect findings."}
            </Empty>
          ) : (
            messages.map((m, i) => {
              const agent = agentFor(m.node_id ?? m.sender ?? "");
              return (
                <article className="output-card" key={m.id ?? i}>
                  <header>
                    <div
                      className={`avatar ${agent?.role === "judge" ? "purple" : ""}`}
                    >
                      <Icon
                        name={
                          agent?.role === "judge"
                            ? "shield"
                            : agent?.role === "reviewer"
                              ? "search"
                              : "flask"
                        }
                      />
                    </div>
                    <div>
                      <strong>
                        {agent?.name ??
                          m.sender_agent ??
                          m.sender ??
                          "External researcher"}
                      </strong>
                      <small>
                        {agent?.role ??
                          m.message_type ??
                          m.type ??
                          "Research finding"}{" "}
                        · {date(m.timestamp)}
                      </small>
                      {m.simulated && (
                        <Badge tone="amber">Simulated response</Badge>
                      )}
                      {m.external && (
                        <Badge tone="blue">Human-supplied response</Badge>
                      )}
                    </div>
                    <button
                      className="icon-button"
                      title="Save finding to knowledge vault"
                      aria-label="Save finding to knowledge vault"
                      onClick={() => onSaveFinding(m)}
                    >
                      <Icon name="book" />
                    </button>
                  </header>
                  <div className="research-content">{m.content}</div>
                  <details>
                    <summary>Evidence, caveats & provenance</summary>
                    <JsonView
                      value={{
                        message_id: m.id,
                        node_id: m.node_id,
                        evidence: m.evidence ?? [],
                        assumptions: m.assumptions ?? [],
                        uncertainties: m.uncertainties ?? [],
                        contradictions: m.contradictions ?? [],
                        artifact_refs: m.artifact_refs ?? [],
                        usage: m.usage,
                        raw_content: m.raw_content,
                      }}
                    />
                  </details>
                </article>
              );
            })
          )}
        </div>
      )}
      {tab === "evaluation" && (
        <div className="evaluation-view">
          {run.verdict ? (
            <div className="verdict-card">
              <div className="verdict-mark">
                <Icon name="shield" size={28} />
              </div>
              <div>
                <span className="eyebrow">INDEPENDENT JUDGE</span>
                <h3>
                  {String(
                    run.verdict.verdict ?? run.verdict.status ?? "Evaluation",
                  ).replaceAll("_", " ")}
                </h3>
                <p>
                  The verdict is a model assessment. The human director retains
                  final authority.
                </p>
              </div>
              <JsonView value={run.verdict} />
            </div>
          ) : (
            <Empty icon="shield" title="The Judge has not evaluated this run">
              The evaluation packet is created after authorized upstream
              findings are available.
            </Empty>
          )}
          {run.judge_packet && (
            <div className="panel packet">
              <div className="section-line">
                <h3>Compact evaluation packet</h3>
                <Badge>Originals retained</Badge>
              </div>
              <p className="muted small">
                The Judge receives bounded findings, caveats and evidence
                references. Original responses remain available in Agent outputs
                and the exported audit history.
              </p>
              <JsonView value={run.judge_packet} />
            </div>
          )}
        </div>
      )}
      {tab === "history" && (
        <div className="execution-details">
          <div className="panel">
            <h3>Node execution status</h3>
            {nodes.map((n) => (
              <div className="detail-row" key={n.id}>
                <span>{agentFor(n.id)?.name ?? n.id}</span>
                <div>
                  <Status
                    value={run.node_states?.[n.id]?.status ?? "pending"}
                  />
                  {run.node_states?.[n.id]?.error && (
                    <p className="error-text small">
                      {run.node_states[n.id].error}
                    </p>
                  )}
                </div>
              </div>
            ))}
          </div>
          <details>
            <summary>Immutable run configuration</summary>
            <JsonView
              value={{
                policy: run.policy,
                revision_round: run.revision_round,
                workflow: run.workflow,
                usage: run.usage,
              }}
            />
          </details>
        </div>
      )}
      {action && (
        <Modal
          title={
            action === "external"
              ? "Use an external model response"
              : "Request a targeted revision"
          }
          subtitle={
            action === "external"
              ? "Human-supplied content is recorded with its provenance. No model call is made for the injected node."
              : "Only the selected node and its downstream dependents will rerun. Earlier outputs remain in history."
          }
          onClose={() => setAction(null)}
          wide
        >
          <form onSubmit={submitAction}>
            <Field label="Target specialist">
              <select
                required
                value={selectedNode}
                onChange={(e) => setSelectedNode(e.target.value)}
              >
                <option value="" disabled>
                  Select a node
                </option>
                {(action === "revision" ? revisionNodes : externalNodes).map((n) => (
                    <option value={n.id} key={n.id}>
                      {agentFor(n.id)?.name ?? n.id}
                    </option>
                  ))}
              </select>
            </Field>
            <Field
              label={
                action === "external"
                  ? "Paste the response"
                  : "Specific correction instructions"
              }
            >
              <textarea
                required
                rows={10}
                value={content}
                onChange={(e) => setContent(e.target.value)}
              />
            </Field>
            <div className="form-footer">
              <button
                type="button"
                className="button ghost"
                onClick={() => setAction(null)}
              >
                Cancel
              </button>
              <button
                className="button primary"
                disabled={busy || !selectedNode}
              >
                {action === "external"
                  ? "Record external response"
                  : "Start targeted revision"}
              </button>
            </div>
          </form>
        </Modal>
      )}
      {approvalId && (
        <Modal
          title="Review information transfer"
          subtitle="Edit or redact the response before forwarding. Edited or manual transfers contain only this text and a source reference; include necessary caveats in the text."
          onClose={() => setApprovalId(null)}
          wide
        >
          <form
            onSubmit={async (e) => {
              e.preventDefault();
              const approval = run.approvals.find(
                (a) => a.edge_id === approvalId,
              );
              const original =
                run.node_states?.[approval?.source ?? ""]?.output ?? "";
              const payload =
                approval?.mode === "approval" && transfer === original
                  ? { edge_id: approvalId }
                  : { edge_id: approvalId, content: transfer };
              if (await mutate("approve", payload)) setApprovalId(null);
            }}
          >
            <Field label="Content to forward">
              <textarea
                required
                rows={14}
                value={transfer}
                onChange={(e) => setTransfer(e.target.value)}
              />
            </Field>
            <div className="form-footer">
              <button
                type="button"
                className="button ghost"
                onClick={() => setApprovalId(null)}
              >
                Keep waiting
              </button>
              <button className="button primary" disabled={busy}>
                <Icon name="check" />
                Approve & forward
              </button>
            </div>
          </form>
        </Modal>
      )}
    </section>
  );
}
