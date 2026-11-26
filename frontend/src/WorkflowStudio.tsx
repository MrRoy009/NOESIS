import { useEffect, useState, useCallback, useRef } from "react";
import {
  ReactFlow,
  Background,
  Controls,
  MiniMap,
  Handle,
  Position,
  MarkerType,
  useNodesState,
  useEdgesState,
  addEdge,
  type Node,
  type Edge,
  type NodeProps,
  type Connection,
} from "@xyflow/react";
import "@xyflow/react/dist/style.css";
import type { Agent, Workflow, FlowEdge, Run, Room } from "./types";
import { api, download } from "./api";
import { Badge, Icon, Field, Status } from "./ui";

type AgentNode = Node<
  {
    name: string;
    role: string;
    department: string;
    level: number;
    status: string;
    model: string;
    external?: boolean;
  },
  "specialist"
>;
function SpecialistNode({ data, selected }: NodeProps<AgentNode>) {
  return (
    <div
      className={`agent-node ${data.role} ${selected ? "selected" : ""} ${data.status === "running" ? "executing" : ""}`}
    >
      <Handle type="target" position={Position.Left} />
      <div className="node-top">
        <span className="node-avatar">
          <Icon
            name={
              data.role === "judge"
                ? "shield"
                : data.role === "reviewer"
                  ? "search"
                  : data.role === "synthesis"
                    ? "book"
                    : "flask"
            }
            size={20}
          />
        </span>
        <span className="node-level">L{data.level}</span>
      </div>
      <strong>{data.name}</strong>
      <span className="node-role">
        {data.department} / {data.role}
      </span>
      <div className="node-bottom">
        <span className="mono">{data.model || "Provider default"}</span>
        {data.status !== "idle" ? (
          <Status value={data.status} />
        ) : (
          <span className="node-ready">
            {data.external ? "External response" : "Ready"}
          </span>
        )}
      </div>
      <Handle type="source" position={Position.Right} />
    </div>
  );
}
const nodeTypes = { specialist: SpecialistNode };
const edgeStyle = { stroke: "#547669", strokeWidth: 1.5 };
const edgeMarker = {
  type: MarkerType.ArrowClosed,
  color: "#547669",
  width: 16,
  height: 16,
};
function makeNodes(
  workflow: Workflow | undefined,
  agents: Agent[],
  run?: Run | null,
): AgentNode[] {
  return (workflow?.nodes ?? []).map((n, i) => {
    const a = agents.find((a) => a.id === n.agent_id);
    return {
      id: n.id,
      type: "specialist",
      position: n.position ?? { x: i * 290, y: 100 },
      data: {
        name: a?.name ?? "Missing specialist",
        role: a?.role ?? "researcher",
        department: a?.department ?? "Unassigned",
        level: a?.level ?? 0,
        status: run?.node_states?.[n.id]?.status ?? "idle",
        model: a?.model || "Provider default",
        external: n.external ?? false,
      },
    };
  });
}
function makeEdges(workflow?: Workflow): Edge[] {
  return (workflow?.edges ?? []).map((e) => ({
    ...e,
    type: "smoothstep",
    style: edgeStyle,
    markerEnd: edgeMarker,
    label: e.mode === "auto" ? "" : e.mode,
    data: { mode: e.mode, context: e.context },
    labelStyle: { fill: "#cbd4df", fontSize: 12 },
    labelBgStyle: { fill: "#172029" },
  }));
}

export function WorkflowStudio({
  workflow,
  agents,
  room,
  run,
  onSaved,
  onRun,
  onEditAgent,
  onError,
}: {
  workflow?: Workflow;
  agents: Agent[];
  room?: Room;
  run?: Run | null;
  onSaved: (id?: string) => void;
  onRun: (workflow: Workflow) => void;
  onEditAgent: (agent: Agent) => void;
  onError: (message: string) => void;
}) {
  const [nodes, setNodes, onNodesChange] = useNodesState<AgentNode>(
    makeNodes(workflow, agents, run),
  );
  const [edges, setEdges, onEdgesChange] = useEdgesState(makeEdges(workflow));
  const [name, setName] = useState(workflow?.name ?? "Untitled workflow");
  const [revisionLimit, setRevisionLimit] = useState(
    workflow?.max_revision_rounds ?? 2,
  );
  const [selected, setSelected] = useState<{
    kind: "node" | "edge";
    id: string;
  } | null>(null);
  const [nodeAgents, setNodeAgents] = useState<Record<string, string>>(
    Object.fromEntries((workflow?.nodes ?? []).map((n) => [n.id, n.agent_id])),
  );
  const [addAgent, setAddAgent] = useState(agents[0]?.id ?? "");
  const [dirty, setDirty] = useState(false);
  const [busy, setBusy] = useState(false);
  const [validation, setValidation] = useState<string[] | null>(null);
  const fileRef = useRef<HTMLInputElement>(null);
  useEffect(() => {
    setNodes(makeNodes(workflow, agents, run));
    setEdges(makeEdges(workflow));
    setName(workflow?.name ?? "Untitled workflow");
    setRevisionLimit(workflow?.max_revision_rounds ?? 2);
    setNodeAgents(
      Object.fromEntries(
        (workflow?.nodes ?? []).map((n) => [n.id, n.agent_id]),
      ),
    );
    setDirty(false);
    setSelected(null);
    setValidation(null);
  }, [workflow?.id]); // switching graphs resets the draft, polling does not
  useEffect(() => {
    setNodes((nds) =>
      nds.map((n) => ({
        ...n,
        data: {
          ...n.data,
          status:
            run?.workflow_id === workflow?.id
              ? (run?.node_states?.[n.id]?.status ?? "idle")
              : "idle",
        },
      })),
    );
  }, [run, workflow?.id, setNodes]);
  useEffect(() => {
    if (!addAgent && agents[0]) setAddAgent(agents[0].id);
  }, [agents, addAgent]);
  const onConnect = useCallback(
    (c: Connection) => {
      if (c.source === c.target) return;
      setEdges((es) =>
        addEdge(
          {
            ...c,
            id: crypto.randomUUID(),
            type: "smoothstep",
            style: edgeStyle,
            markerEnd: edgeMarker,
            data: { mode: "auto", context: "summary" },
          },
          es,
        ),
      );
      setDirty(true);
    },
    [setEdges],
  );
  function snapshot(): Omit<Workflow, "id"> {
    return {
      name,
      room_id: room?.id ?? workflow?.room_id ?? "",
      max_revision_rounds: revisionLimit,
      nodes: nodes.map((n) => ({
        id: n.id,
        agent_id: nodeAgents[n.id],
        position: n.position,
        external: n.data.external ?? false,
      })),
      edges: edges.map((e) => ({
        id: e.id,
        source: e.source,
        target: e.target,
        mode: (e.data?.mode as FlowEdge["mode"]) ?? "auto",
        context: (e.data?.context as FlowEdge["context"]) ?? "summary",
      })),
    };
  }
  async function save() {
    setBusy(true);
    try {
      const saved = await api<Workflow>(
        workflow ? `/workflows/${workflow.id}` : "/workflows",
        workflow ? "PUT" : "POST",
        snapshot(),
      );
      setDirty(false);
      onSaved(saved.id);
      return saved;
    } catch (e) {
      onError((e as Error).message);
    } finally {
      setBusy(false);
    }
  }
  async function validate() {
    const saved = dirty || !workflow ? await save() : workflow;
    if (!saved) return;
    try {
      const r = await api<{ valid: boolean; errors: string[] }>(
        `/workflows/${saved.id}/validate`,
        "POST",
        {},
      );
      setValidation(r.errors ?? []);
    } catch (e) {
      onError((e as Error).message);
    }
  }
  async function runWorkflow() {
    const saved = dirty || !workflow ? await save() : workflow;
    if (saved) onRun(saved);
  }
  function addNode() {
    const a = agents.find((a) => a.id === addAgent);
    if (!a) return;
    const id = crypto.randomUUID();
    setNodes((ns) => [
      ...ns,
      {
        id,
        type: "specialist",
        position: {
          x: 100 + (ns.length % 3) * 290,
          y: 60 + Math.floor(ns.length / 3) * 210,
        },
        data: {
          name: a.name,
          role: a.role,
          department: a.department,
          level: a.level,
          status: "idle",
          model: a.model ?? "",
        },
      },
    ]);
    setNodeAgents((a) => ({ ...a, [id]: addAgent }));
    setDirty(true);
    setSelected({ kind: "node", id });
  }
  function removeSelection() {
    if (selected?.kind === "node") {
      setNodes((ns) => ns.filter((n) => n.id !== selected.id));
      setEdges((es) =>
        es.filter((e) => e.source !== selected.id && e.target !== selected.id),
      );
    } else if (selected?.kind === "edge")
      setEdges((es) => es.filter((e) => e.id !== selected.id));
    setSelected(null);
    setDirty(true);
  }
  function layout() {
    const depth: Record<string, number> = {};
    const visit = (id: string, seen = new Set<string>()): number => {
      if (seen.has(id)) return 0;
      seen.add(id);
      const incoming = edges.filter((e) => e.target === id);
      return incoming.length
        ? Math.min(
            10,
            1 +
              Math.max(...incoming.map((e) => visit(e.source, new Set(seen)))),
          )
        : 0;
    };
    nodes.forEach((n) => (depth[n.id] = visit(n.id)));
    const slots: Record<number, number> = {};
    setNodes((ns) =>
      ns.map((n) => {
        const col = depth[n.id],
          row = slots[col] ?? 0;
        slots[col] = row + 1;
        return { ...n, position: { x: 50 + col * 310, y: 60 + row * 220 } };
      }),
    );
    setDirty(true);
  }
  function template(kind: string) {
    const researchers = agents
      .filter((a) => a.role === "researcher")
      .slice(0, 2);
    const reviewer = agents.find((a) => a.role === "reviewer");
    const judge = agents.find((a) => a.role === "judge");
    const chosen =
      kind === "single"
        ? agents.slice(0, 1)
        : [
            ...researchers,
            ...(reviewer ? [reviewer] : []),
            ...(judge ? [judge] : []),
          ];
    if (!chosen.length) return;
    const ns = chosen.map((a, i) => ({
      id: crypto.randomUUID(),
      type: "specialist" as const,
      position: {
        x: kind === "parallel" && i < researchers.length ? 40 : 40 + i * 290,
        y: kind === "parallel" && i < researchers.length ? 40 + i * 210 : 100,
      },
      data: {
        name: a.name,
        role: a.role,
        department: a.department,
        level: a.level,
        status: "idle",
        model: a.model ?? "",
      },
    }));
    const es: Edge[] = [];
    const connect = (from: number, to: number) =>
      es.push({
        id: crypto.randomUUID(),
        source: ns[from].id,
        target: ns[to].id,
        type: "smoothstep",
        style: edgeStyle,
        markerEnd: edgeMarker,
        data: { mode: "auto", context: "summary" },
      });
    if (kind === "parallel" && ns.length > researchers.length) {
      researchers.forEach((_, i) => connect(i, researchers.length));
      for (let i = researchers.length; i < ns.length - 1; i++)
        connect(i, i + 1);
    } else {
      for (let i = 0; i < ns.length - 1; i++) connect(i, i + 1);
    }
    setNodes(ns);
    setEdges(es);
    setNodeAgents(Object.fromEntries(ns.map((n, i) => [n.id, chosen[i].id])));
    setName(
      kind === "single"
        ? "Single specialist"
        : kind === "parallel"
          ? "Independent research & review"
          : "Sequential research review",
    );
    setSelected(null);
    setDirty(true);
    setValidation(null);
  }
  async function importFile(file: File) {
    try {
      const data = JSON.parse(await file.text());
      if (!Array.isArray(data.nodes) || !Array.isArray(data.edges))
        throw new Error("Choose a workflow JSON with nodes and edges.");
      const saved = await api<Workflow>("/workflows", "POST", {
        ...data,
        id: undefined,
        room_id: room?.id,
        name: `${data.name ?? "Imported workflow"}`,
      });
      onSaved(saved.id);
    } catch (e) {
      onError((e as Error).message);
    }
  }
  const selectedNode = nodes.find(
    (n) => selected?.kind === "node" && n.id === selected.id,
  );
  const selectedEdge = edges.find(
    (e) => selected?.kind === "edge" && e.id === selected.id,
  );
  const specialist = agents.find(
    (a) => a.id === nodeAgents[selectedNode?.id ?? ""],
  );
  return (
    <section className="studio">
      <div className="studio-toolbar">
        <div className="studio-name">
          <span className="eyebrow">WORKFLOW STUDIO</span>
          <input
            aria-label="Workflow name"
            value={name}
            onChange={(e) => {
              setName(e.target.value);
              setDirty(true);
            }}
          />
        </div>
        <div className="actions">
          <button className="button ghost compact" onClick={validate}>
            <Icon name="check" />
            Validate
          </button>
          <button
            className="button secondary compact"
            onClick={save}
            disabled={busy}
          >
            {dirty ? "Save changes" : "Save workflow"}
          </button>
          <button
            className="button primary compact"
            onClick={runWorkflow}
            disabled={busy || !nodes.length}
          >
            <Icon name="play" />
            Run workflow
          </button>
        </div>
      </div>
      <div className="graph-tools">
        <div className="actions">
          <select
            aria-label="Agent to add"
            value={addAgent}
            onChange={(e) => setAddAgent(e.target.value)}
          >
            {agents.map((a) => (
              <option key={a.id} value={a.id}>
                {a.name}
              </option>
            ))}
          </select>
          <button className="button secondary compact" onClick={addNode}>
            <Icon name="plus" />
            Add node
          </button>
          <select
            aria-label="Apply workflow template"
            value=""
            onChange={(e) => template(e.target.value)}
          >
            <option value="" disabled>
              Apply template
            </option>
            <option value="single">Single agent</option>
            <option value="sequential">Sequential</option>
            <option value="parallel">Parallel + review</option>
          </select>
        </div>
        <div className="actions">
          <button
            className="icon-button"
            title="Arrange nodes"
            aria-label="Arrange nodes"
            onClick={layout}
          >
            <Icon name="grid" />
          </button>
          <button
            className="icon-button"
            title="Export graph"
            aria-label="Export graph"
            onClick={() => download(`${name || "workflow"}.json`, snapshot())}
          >
            <Icon name="download" />
          </button>
          <button
            className="icon-button"
            title="Import graph"
            aria-label="Import graph"
            onClick={() => fileRef.current?.click()}
          >
            <Icon name="upload" />
          </button>
          <button
            className="icon-button"
            title="Duplicate workflow"
            aria-label="Duplicate workflow"
            onClick={async () => {
              try {
                const copy = await api<Workflow>("/workflows", "POST", {
                  ...snapshot(),
                  name: `${name} · copy`,
                });
                onSaved(copy.id);
              } catch (e) {
                onError((e as Error).message);
              }
            }}
          >
            <Icon name="copy" />
          </button>
        </div>
        <input
          type="file"
          accept=".json,application/json"
          hidden
          ref={fileRef}
          onChange={(e) => {
            const f = e.target.files?.[0];
            if (f) void importFile(f);
            e.target.value = "";
          }}
        />
      </div>
      {validation !== null && (
        <div
          className={`validation ${validation.length ? "error" : "success"}`}
          role="status"
        >
          {validation.length
            ? validation.join(" · ")
            : "Workflow is valid. Independent branches can run concurrently."}
        </div>
      )}
      <div className="graph-area">
        <ReactFlow
          nodes={nodes}
          edges={edges}
          nodeTypes={nodeTypes}
          onNodesChange={(changes) => {
            onNodesChange(changes);
            if (
              changes.some((c) => c.type === "position" || c.type === "remove")
            )
              setDirty(true);
          }}
          onEdgesChange={(changes) => {
            onEdgesChange(changes);
            if (changes.some((c) => c.type === "remove")) setDirty(true);
          }}
          onConnect={onConnect}
          onNodeClick={(_, n) => setSelected({ kind: "node", id: n.id })}
          onEdgeClick={(_, e) => setSelected({ kind: "edge", id: e.id })}
          onPaneClick={() => setSelected(null)}
          fitView
          fitViewOptions={{ padding: 0.15, maxZoom: 0.85 }}
          minZoom={0.25}
          maxZoom={1.5}
          colorMode="dark"
          deleteKeyCode={["Backspace", "Delete"]}
        >
          <Background gap={22} size={1} color="#26313c" />
          <Controls showInteractive={false} />
          <MiniMap
            pannable
            zoomable
            nodeColor={(n) => (n.data.role === "judge" ? "#9b8cdb" : "#4a8f79")}
            maskColor="rgba(10,15,21,.65)"
          />
        </ReactFlow>
        {!nodes.length && (
          <div className="canvas-empty">
            <Icon name="flow" size={32} />
            <h3>Build your research team</h3>
            <p>
              Add specialists, then connect their handles to define information
              flow.
            </p>
          </div>
        )}
        {(selectedNode || selectedEdge) && (
          <aside className="graph-inspector">
            <div className="section-line">
              <span className="eyebrow">
                {selectedNode ? "SPECIALIST" : "CONNECTION"}
              </span>
              <button
                className="icon-button"
                aria-label="Close inspector"
                onClick={() => setSelected(null)}
              >
                <Icon name="close" size={15} />
              </button>
            </div>
            {selectedNode && (
              <>
                <h3>{specialist?.name ?? "Unassigned"}</h3>
                <p>
                  {specialist?.specialization ||
                    specialist?.instructions.slice(0, 160)}
                </p>
                <Badge tone={specialist?.role === "judge" ? "purple" : "mint"}>
                  {specialist?.role ?? "researcher"}
                </Badge>
                <div className="inspector-details">
                  <span>
                    Hierarchy level <b>{specialist?.level ?? 0}</b>
                  </span>
                  <span>
                    Input budget{" "}
                    <b>{specialist?.input_token_budget.toLocaleString()}</b>
                  </span>
                  <span>
                    Output budget{" "}
                    <b>{specialist?.output_token_budget.toLocaleString()}</b>
                  </span>
                </div>
                {run?.node_states?.[selectedNode.id] && (
                  <Status value={run.node_states[selectedNode.id].status} />
                )}
                <label className="check-field">
                  <input
                    type="checkbox"
                    checked={selectedNode.data.external ?? false}
                    onChange={(e) => {
                      setNodes((ns) =>
                        ns.map((n) =>
                          n.id === selectedNode.id
                            ? {
                                ...n,
                                data: { ...n.data, external: e.target.checked },
                              }
                            : n,
                        ),
                      );
                      setDirty(true);
                    }}
                  />
                  <span>Wait for a pasted external response</span>
                </label>
                <p className="small muted">
                  External nodes pause without an API call. Paste their response
                  from Research outputs.
                </p>
                <button
                  className="button secondary full"
                  onClick={() => specialist && onEditAgent(specialist)}
                >
                  <Icon name="edit" />
                  Configure specialist
                </button>
              </>
            )}
            {selectedEdge && (
              <>
                <h3>Information transfer</h3>
                <p>Only connected outputs are shared with the recipient.</p>
                <Field label="Communication mode">
                  <select
                    value={String(selectedEdge.data?.mode ?? "auto")}
                    onChange={(e) => {
                      setEdges((es) =>
                        es.map((edge) =>
                          edge.id === selectedEdge.id
                            ? {
                                ...edge,
                                label:
                                  e.target.value === "auto"
                                    ? ""
                                    : e.target.value,
                                data: { ...edge.data, mode: e.target.value },
                              }
                            : edge,
                        ),
                      );
                      setDirty(true);
                    }}
                  >
                    <option value="auto">Automatic</option>
                    <option value="manual">Manual · edit and forward</option>
                    <option value="approval">Human approval checkpoint</option>
                  </select>
                </Field>
                <Field label="Context transferred">
                  <select
                    value={String(selectedEdge.data?.context ?? "summary")}
                    onChange={(e) => {
                      setEdges((es) =>
                        es.map((edge) =>
                          edge.id === selectedEdge.id
                            ? {
                                ...edge,
                                data: { ...edge.data, context: e.target.value },
                              }
                            : edge,
                        ),
                      );
                      setDirty(true);
                    }}
                  >
                    <option value="summary">Compact summary</option>
                    <option value="full">Full response</option>
                    <option value="reference">Artifact reference only</option>
                  </select>
                </Field>
              </>
            )}
            <button
              className="button danger-text full"
              onClick={removeSelection}
            >
              <Icon name="trash" />
              Remove {selectedNode ? "node" : "connection"}
            </button>
          </aside>
        )}
        <div className="graph-caption">
          <span>
            <i className="key-line" />
            Automatic transfer
          </span>
          <span>
            Drag nodes · Connect handles · Select an edge to configure
          </span>
          <Badge>
            {nodes.length} nodes / {edges.length} links
          </Badge>
        </div>
      </div>
      <div className="studio-footer">
        <span>
          <Icon name="shield" size={15} />
          The director controls every execution. Model outputs cannot change the
          graph.
        </span>
        <label>
          Revision limit{" "}
          <input
            aria-label="Workflow maximum revision rounds"
            type="number"
            min="0"
            max="20"
            value={revisionLimit}
            onChange={(e) => {
              setRevisionLimit(Number(e.target.value));
              setDirty(true);
            }}
          />
        </label>
      </div>
    </section>
  );
}
