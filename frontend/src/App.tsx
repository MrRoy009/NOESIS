import { useCallback, useEffect, useState } from "react";
import { api, date, download, money, number } from "./api";
import {
  AgentForm,
  HypothesisForm,
  KnowledgeForm,
  ProviderForm,
  RoomForm,
} from "./forms";
import { WorkflowStudio } from "./WorkflowStudio";
import { RunLauncher, RunPanel } from "./RunPanel";
import {
  Badge,
  Empty,
  Field,
  Icon,
  JsonView,
  Modal,
  Stat,
  Status,
  type IconName,
} from "./ui";
import {
  defaultPolicy,
  emptyUsage,
  type Agent,
  type Hypothesis,
  type Knowledge,
  type Message,
  type Policy,
  type Provider,
  type Room,
  type Run,
  type State,
  type Workflow,
} from "./types";

type Page =
  | "overview"
  | "rooms"
  | "studio"
  | "agents"
  | "knowledge"
  | "hypotheses"
  | "usage"
  | "settings";
const navigation: { page: Page; label: string; icon: IconName }[] = [
  { page: "overview", label: "Overview", icon: "grid" },
  { page: "rooms", label: "Research rooms", icon: "rooms" },
  { page: "studio", label: "Workflow studio", icon: "flow" },
  { page: "agents", label: "Specialists", icon: "agents" },
  { page: "knowledge", label: "Knowledge vault", icon: "book" },
  { page: "hypotheses", label: "Hypotheses", icon: "flask" },
  { page: "usage", label: "Usage & costs", icon: "chart" },
  { page: "settings", label: "Settings", icon: "settings" },
];
type Edit =
  | { kind: "agent"; item?: Agent }
  | { kind: "provider"; item?: Provider }
  | { kind: "room"; item?: Room }
  | { kind: "knowledge"; item?: Knowledge }
  | { kind: "hypothesis"; item?: Hypothesis };
const emptyState: State = {
  rooms: [],
  agents: [],
  providers: [],
  workflows: [],
  runs: [],
  settings: defaultPolicy,
  knowledge: [],
  hypotheses: [],
  templates: [],
};

export default function App() {
  const [state, setState] = useState<State>(emptyState);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [toast, setToast] = useState("");
  const [page, setPage] = useState<Page>("overview");
  const [roomId, setRoomId] = useState("");
  const [workflowId, setWorkflowId] = useState("");
  const [runId, setRunId] = useState("");
  const [run, setRun] = useState<Run | null>(null);
  const [edit, setEdit] = useState<Edit | null>(null);
  const [launcher, setLauncher] = useState<Workflow | null>(null);
  const [deleting, setDeleting] = useState<{
    kind: string;
    id: string;
    name: string;
  } | null>(null);
  const [result, setResult] = useState<{
    title: string;
    value: unknown;
  } | null>(null);
  const [query, setQuery] = useState("");
  const [theme, setTheme] = useState(
    localStorage.getItem("noesis-theme") ?? "dark",
  );
  const [busy, setBusy] = useState("");
  const [workspaceTab, setWorkspaceTab] = useState<"graph" | "run">("graph");
  const refresh = useCallback(async () => {
    try {
      const value = await api<State>("/state");
      setState({
        ...emptyState,
        ...value,
        settings: { ...defaultPolicy, ...value.settings },
      });
      setRoomId((id) =>
        value.rooms.some((r) => r.id === id) ? id : (value.rooms[0]?.id ?? ""),
      );
      setLoading(false);
      setError("");
      return value;
    } catch (e) {
      setError((e as Error).message);
      setLoading(false);
    }
  }, []);
  useEffect(() => {
    void refresh();
  }, [refresh]);
  useEffect(() => {
    document.documentElement.dataset.theme = theme;
    localStorage.setItem("noesis-theme", theme);
  }, [theme]);
  useEffect(() => {
    if (!toast) return;
    const t = setTimeout(() => setToast(""), 5000);
    return () => clearTimeout(t);
  }, [toast]);
  useEffect(() => {
    const available = state.workflows.filter((w) => w.room_id === roomId);
    setWorkflowId((id) =>
      available.some((w) => w.id === id) ? id : (available[0]?.id ?? ""),
    );
    setQuery("");
  }, [roomId, state.workflows]);
  useEffect(() => {
    const handler = (event: KeyboardEvent) => {
      if (event.altKey && event.key === "1") {
        event.preventDefault();
        setPage("overview");
      }
      if (event.altKey && event.key === "2") {
        event.preventDefault();
        setPage("studio");
      }
      if ((event.ctrlKey || event.metaKey) && event.key === "k") {
        event.preventDefault();
        setPage("knowledge");
        setTimeout(() => document.getElementById("vault-search")?.focus(), 50);
      }
    };
    window.addEventListener("keydown", handler);
    return () => window.removeEventListener("keydown", handler);
  }, []);
  useEffect(() => {
    if (!runId) {
      setRun(null);
      return;
    }
    let alive = true;
    void api<Run>(`/runs/${runId}`)
      .then((r) => {
        if (alive) setRun(r);
      })
      .catch((e) => setError(e.message));
    if (run?.id === runId && run.status !== "running")
      return () => {
        alive = false;
      };
    const source = new EventSource(`/api/runs/${runId}/events`);
    const handler = (event: MessageEvent) => {
      try {
        const r = JSON.parse(event.data) as Run;
        if (alive && r.id) {
          setRun(r);
          if (r.status !== "running") source.close();
          setState((s) => ({
            ...s,
            runs: [r, ...s.runs.filter((x) => x.id !== r.id)],
          }));
        }
      } catch {
        /* a malformed transient event must not overwrite a valid snapshot */
      }
    };
    source.addEventListener("update", handler as EventListener);
    return () => {
      alive = false;
      source.close();
    };
  }, [runId, run?.status === "running"]);
  const currentRoom = state.rooms.find((r) => r.id === roomId);
  const workflows = state.workflows.filter((w) => w.room_id === roomId);
  const workflow = workflows.find((w) => w.id === workflowId);
  const roomRuns = state.runs
    .filter((r) => r.room_id === roomId)
    .sort((a, b) => (b.created_at ?? "").localeCompare(a.created_at ?? ""));
  const roomKnowledge = state.knowledge.filter((k) => k.room_id === roomId);
  const roomHypotheses = state.hypotheses.filter((h) => h.room_id === roomId);
  const totalUsage = state.runs.reduce(
    (acc, r) => ({
      input_tokens: acc.input_tokens + (r.usage?.input_tokens ?? 0),
      output_tokens: acc.output_tokens + (r.usage?.output_tokens ?? 0),
      judge_input_tokens:
        acc.judge_input_tokens + (r.usage?.judge_input_tokens ?? 0),
      judge_output_tokens:
        acc.judge_output_tokens + (r.usage?.judge_output_tokens ?? 0),
      cached_tokens: acc.cached_tokens + (r.usage?.cached_tokens ?? 0),
      cost: acc.cost + (r.usage?.cost ?? 0),
      estimated: acc.estimated || r.usage?.estimated,
    }),
    emptyUsage,
  );
  const activeRuns = state.runs.filter((r) => r.status === "running").length;
  const pending = state.runs.reduce(
    (sum, r) =>
      sum + (r.approvals ?? []).filter((a) => a.status === "pending").length,
    0,
  );
  function navigate(next: Page) {
    setPage(next);
    setQuery("");
  }
  function openRun(selected: Run) {
    setRoomId(selected.room_id);
    setWorkflowId(selected.workflow_id);
    setRunId(selected.id);
    setRun(selected);
    setWorkspaceTab("run");
    setPage("studio");
  }
  async function saved(id?: string) {
    await refresh();
    if (id) setWorkflowId(id);
    setToast("Changes saved locally.");
  }
  async function refreshRun() {
    if (runId) {
      try {
        setRun(await api<Run>(`/runs/${runId}`));
        await refresh();
      } catch (e) {
        setError((e as Error).message);
      }
    }
  }
  async function providerAction(provider: Provider, action: "test" | "models") {
    setBusy(`${provider.id}-${action}`);
    try {
      const value = await api(`/providers/${provider.id}/${action}`, "POST", {
        allow_external:
          state.settings.allow_external && !state.settings.local_only,
      });
      setResult({
        title:
          action === "test"
            ? `${provider.name} · model catalog connection`
            : `${provider.name} · available models`,
        value,
      });
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy("");
    }
  }
  async function saveFinding(message: Message) {
    try {
      await api("/knowledge", "POST", {
        room_id: run?.room_id ?? roomId,
        title: `Finding · ${message.sender_agent ?? message.node_id ?? message.id.slice(0, 8)}`,
        content: message.content,
        source_url: "",
        verification: "unverified",
        tags: ["agent-output", run?.id ?? ""].filter(Boolean),
      });
      await refresh();
      setToast("Finding saved to the knowledge vault as unverified.");
    } catch (e) {
      setError((e as Error).message);
    }
  }
  const pageInfo: Record<Page, { label: string; subtitle: string }> = {
    overview: {
      label: "Research overview",
      subtitle: "Your institute, at a glance.",
    },
    rooms: {
      label: "Research rooms",
      subtitle: "Dedicated spaces for questions worth pursuing.",
    },
    studio: {
      label: "Research workspace",
      subtitle: "Independent thinking. Structured collaboration.",
    },
    agents: {
      label: "Your specialists",
      subtitle: "Build a team with distinct roles, methods and perspectives.",
    },
    knowledge: {
      label: "Knowledge vault",
      subtitle: "Preserve the evidence, including what remains uncertain.",
    },
    hypotheses: {
      label: "Hypothesis registry",
      subtitle: "Turn promising ideas into falsifiable questions.",
    },
    usage: {
      label: "Usage & costs",
      subtitle: "Every model call is accountable.",
    },
    settings: {
      label: "Institute settings",
      subtitle: "Your providers, your policies, your control.",
    },
  };
  return (
    <div className="app-shell">
      <aside className="sidebar">
        <a
          href="#overview"
          className="brand"
          aria-label="NOESIS overview"
          onClick={(e) => {
            e.preventDefault();
            navigate("overview");
          }}
        >
          <span className="brand-mark">
            <i />
            <i />
            <i />
          </span>
          <span>
            NOESIS<small>RESEARCH INSTITUTE</small>
          </span>
        </a>
        <div className="workspace-label">
          <span className="tiny-label">PERSONAL WORKSPACE</span>
          <Badge tone="mint">LOCAL</Badge>
        </div>
        <nav aria-label="Main navigation">
          {navigation.map((item, i) => (
            <div key={item.page}>
              {i === 4 && <span className="nav-caption">RESEARCH LIBRARY</span>}
              {i === 6 && <span className="nav-caption">INSTITUTE</span>}
              <button
                className={`nav-item ${page === item.page ? "active" : ""}`}
                aria-label={item.label}
                onClick={() => navigate(item.page)}
              >
                <Icon name={item.icon} />
                <span>{item.label}</span>
                {item.page === "studio" && pending > 0 && (
                  <b className="nav-count">{pending}</b>
                )}
              </button>
            </div>
          ))}
        </nav>
        <div className="sidebar-bottom">
          <div className="privacy-card">
            <Icon name="shield" size={20} />
            <strong>
              {state.settings.local_only
                ? "Local-first. Human-led."
                : "External access enabled"}
            </strong>
            <p>
              {state.settings.local_only
                ? "Your research stays on this machine unless you authorize external access."
                : "Authorized workflows can share selected research with cloud providers."}
            </p>
          </div>
          <button className="profile" onClick={() => navigate("settings")}>
            <span className="profile-avatar">D</span>
            <span>
              Research director<small>Personal institute</small>
            </span>
            <Icon name="settings" size={16} />
          </button>
        </div>
      </aside>
      <div className="app-body">
        <header className="topbar">
          <div className="breadcrumbs">
            <span>Institute</span>
            <Icon name="chevron" size={13} />
            <strong>{pageInfo[page].label}</strong>
          </div>
          <div className="topbar-actions">
            <span className="local-indicator">
              <i className={error ? "offline" : ""} />
              {error ? "Connection needs attention" : "Local server"}
            </span>
            <button
              className="icon-button"
              onClick={() => setTheme(theme === "dark" ? "light" : "dark")}
              aria-label={
                theme === "dark"
                  ? "Switch to light theme"
                  : "Switch to dark theme"
              }
            >
              <Icon name={theme === "dark" ? "sun" : "moon"} />
            </button>
            <button
              className="icon-button"
              onClick={() => void refresh()}
              aria-label="Refresh institute"
            >
              <Icon name="refresh" />
            </button>
            <span className="director-avatar">D</span>
          </div>
        </header>
        <main>
          {loading ? (
            <div className="loading-screen">
              <div className="loading-orbit" />
              <h2>Opening your institute</h2>
              <p>Loading local research records…</p>
            </div>
          ) : (
            <>
              {error && (
                <div className="notice error global-notice" role="alert">
                  <Icon name="info" />
                  <span>{error}</span>
                  <button
                    className="icon-button"
                    onClick={() => setError("")}
                    aria-label="Dismiss error"
                  >
                    <Icon name="close" />
                  </button>
                </div>
              )}
              <div className="page-heading">
                <div>
                  <span className="eyebrow">
                    {page === "overview"
                      ? "INTELLIGENCE, WITH INTENTION"
                      : "NOESIS / " + page.replaceAll("_", " ").toUpperCase()}
                  </span>
                  <h1>{pageInfo[page].label}</h1>
                  <p>{pageInfo[page].subtitle}</p>
                </div>
                <div className="actions">
                  {!["settings", "agents", "usage"].includes(page) && (
                    <select
                      className="room-select"
                      aria-label="Active research room"
                      value={roomId}
                      onChange={(e) => {
                        setRoomId(e.target.value);
                        setRunId("");
                        setWorkspaceTab("graph");
                      }}
                    >
                      {state.rooms.map((r) => (
                        <option key={r.id} value={r.id}>
                          {r.name}
                        </option>
                      ))}
                    </select>
                  )}
                  {page === "overview" && (
                    <button
                      className="button primary"
                      onClick={() =>
                        workflow ? setLauncher(workflow) : navigate("studio")
                      }
                    >
                      <Icon name="plus" />
                      New research run
                    </button>
                  )}
                  {page === "rooms" && (
                    <button
                      className="button primary"
                      onClick={() => setEdit({ kind: "room" })}
                    >
                      <Icon name="plus" />
                      New room
                    </button>
                  )}
                  {page === "agents" && (
                    <button
                      className="button primary"
                      onClick={() => setEdit({ kind: "agent" })}
                    >
                      <Icon name="plus" />
                      Create specialist
                    </button>
                  )}
                  {page === "knowledge" && (
                    <button
                      className="button primary"
                      onClick={() => setEdit({ kind: "knowledge" })}
                      disabled={!roomId}
                    >
                      <Icon name="plus" />
                      Add knowledge
                    </button>
                  )}
                  {page === "hypotheses" && (
                    <button
                      className="button primary"
                      onClick={() => setEdit({ kind: "hypothesis" })}
                      disabled={!roomId}
                    >
                      <Icon name="plus" />
                      New hypothesis
                    </button>
                  )}
                </div>
              </div>

              {page === "overview" && (
                <>
                  <div className="overview-hero">
                    <div className="hero-copy">
                      <Badge tone="mint">
                        <Icon name="flask" size={13} /> YOUR LOCAL RESEARCH
                        INSTITUTE
                      </Badge>
                      <h2>
                        Give complex questions
                        <br />a better place to unfold.
                      </h2>
                      <p>
                        Bring independent specialists together. Challenge
                        assumptions.
                        <br className="desktop-break" />
                        Keep evidence, decisions and the final word in your
                        hands.
                      </p>
                      <button
                        className="button hero-button"
                        onClick={() => {
                          setPage("studio");
                          setWorkspaceTab("graph");
                        }}
                      >
                        <Icon name="flow" />
                        Open workflow studio
                      </button>
                    </div>
                    <div className="orbital-graphic" aria-hidden="true">
                      <div className="orbit orbit-one" />
                      <div className="orbit orbit-two" />
                      <div className="orbit orbit-three" />
                      <div className="orbit-core">
                        <Icon name="flask" size={34} />
                      </div>
                      <span className="orbit-point p1" />
                      <span className="orbit-point p2" />
                      <span className="orbit-point p3" />
                      <span className="orbit-label">
                        RESEARCH · REVIEW · REFINE
                      </span>
                    </div>
                  </div>
                  <div className="stats-grid">
                    <Stat
                      label="Research rooms"
                      value={state.rooms.length}
                      detail="Isolated research spaces"
                      icon="rooms"
                    />
                    <Stat
                      label="Configured specialists"
                      value={state.agents.length}
                      detail={`${state.providers.length} provider configurations`}
                      icon="agents"
                    />
                    <Stat
                      label="Research runs"
                      value={state.runs.length}
                      detail={`${activeRuns} currently executing`}
                      icon="flow"
                    />
                    <Stat
                      label="Total tokens"
                      value={number(
                        totalUsage.input_tokens + totalUsage.output_tokens,
                      )}
                      detail={`${money(totalUsage.cost)} estimated API cost`}
                      icon="chart"
                    />
                  </div>
                  <div className="overview-columns">
                    <section className="panel active-room">
                      <div className="section-line">
                        <h3>Continue your research</h3>
                        <button
                          className="text-button"
                          onClick={() => navigate("rooms")}
                        >
                          View rooms <Icon name="rooms" size={15} />
                        </button>
                      </div>
                      {currentRoom ? (
                        <>
                          <div className="room-summary">
                            <span className="room-icon">
                              <Icon name="flask" size={25} />
                            </span>
                            <div>
                              <Badge>{currentRoom.template}</Badge>
                              <h2>{currentRoom.name}</h2>
                              <p>
                                {currentRoom.objective ||
                                  "Set a question for this room and assemble a workflow."}
                              </p>
                            </div>
                          </div>
                          <div className="room-meta">
                            <span>
                              <Icon name="flow" size={15} />
                              {workflows.length} workflows
                            </span>
                            <span>
                              <Icon name="book" size={15} />
                              {roomKnowledge.length} records
                            </span>
                            <span>
                              <Icon name="flask" size={15} />
                              {roomHypotheses.length} hypotheses
                            </span>
                          </div>
                          <div className="mini-team">
                            {state.agents.slice(0, 4).map((a) => (
                              <span
                                className={`mini-specialist ${a.role}`}
                                key={a.id}
                              >
                                <Icon
                                  name={a.role === "judge" ? "shield" : "flask"}
                                  size={16}
                                />
                                {a.name}
                              </span>
                            ))}
                          </div>
                          <button
                            className="button secondary"
                            onClick={() => navigate("studio")}
                          >
                            <Icon name="flow" />
                            Enter workspace
                          </button>
                        </>
                      ) : (
                        <Empty
                          title="Create your first research room"
                          action={
                            <button
                              className="button primary"
                              onClick={() => setEdit({ kind: "room" })}
                            >
                              Create room
                            </button>
                          }
                        >
                          A room holds your objective, workflows and evidence.
                        </Empty>
                      )}
                    </section>
                    <section className="panel recent-runs">
                      <div className="section-line">
                        <h3>Recent executions</h3>
                        <Badge>{state.runs.length} total</Badge>
                      </div>
                      {state.runs.length ? (
                        state.runs
                          .slice()
                          .sort((a, b) =>
                            (b.created_at ?? "").localeCompare(
                              a.created_at ?? "",
                            ),
                          )
                          .slice(0, 5)
                          .map((r) => (
                            <button
                              className="run-list-item"
                              key={r.id}
                              onClick={() => openRun(r)}
                            >
                              <span className="run-list-icon">
                                <Icon
                                  name={
                                    r.status === "completed" ? "check" : "flow"
                                  }
                                />
                              </span>
                              <span>
                                <strong>{r.objective.slice(0, 80)}</strong>
                                <small>{date(r.created_at)}</small>
                              </span>
                              <Status value={r.status} />
                            </button>
                          ))
                      ) : (
                        <Empty
                          icon="flow"
                          title="Your first discovery starts here"
                        >
                          Run the demonstration workflow to see specialists
                          research, review and submit a compact packet to the
                          Judge.
                        </Empty>
                      )}
                    </section>
                  </div>
                  <div className="onboarding-note">
                    <Icon name="info" />
                    <span>
                      <strong>Ready to explore without an API key.</strong> The
                      demonstration provider uses visibly simulated responses.
                      Configure a real provider when you are ready to begin
                      research.
                    </span>
                    <button
                      className="text-button"
                      onClick={() => navigate("settings")}
                    >
                      Manage providers
                    </button>
                  </div>
                </>
              )}

              {page === "rooms" && (
                <div className="cards-grid">
                  {state.rooms.map((r) => (
                    <article
                      className={`room-card panel ${r.id === roomId ? "current" : ""}`}
                      key={r.id}
                    >
                      <div className="section-line">
                        <span className="room-icon">
                          <Icon name="flask" size={24} />
                        </span>
                        <Badge tone={r.id === roomId ? "mint" : "neutral"}>
                          {r.id === roomId ? "Active room" : r.template}
                        </Badge>
                      </div>
                      <h2>{r.name}</h2>
                      <p>
                        {r.objective ||
                          r.description ||
                          "A dedicated space for your next research question."}
                      </p>
                      <div className="room-meta">
                        <span>
                          {
                            state.workflows.filter((w) => w.room_id === r.id)
                              .length
                          }{" "}
                          workflows
                        </span>
                        <span>
                          {
                            state.runs.filter((run) => run.room_id === r.id)
                              .length
                          }{" "}
                          runs
                        </span>
                      </div>
                      <div className="card-footer">
                        <button
                          className="button secondary compact"
                          onClick={() => {
                            setRoomId(r.id);
                            setRunId("");
                            setWorkspaceTab("graph");
                            setPage("studio");
                          }}
                        >
                          Open workspace
                        </button>
                        <div className="actions">
                          <button
                            className="icon-button"
                            aria-label={`Edit ${r.name}`}
                            onClick={() => setEdit({ kind: "room", item: r })}
                          >
                            <Icon name="edit" />
                          </button>
                          <button
                            className="icon-button"
                            aria-label={`Delete ${r.name}`}
                            onClick={() =>
                              setDeleting({
                                kind: "rooms",
                                id: r.id,
                                name: r.name,
                              })
                            }
                          >
                            <Icon name="trash" />
                          </button>
                        </div>
                      </div>
                    </article>
                  ))}
                </div>
              )}

              {page === "studio" && (
                <>
                  {!currentRoom ? (
                    <Empty
                      icon="rooms"
                      title="Start with a research room"
                      action={
                        <button
                          className="button primary"
                          onClick={() => setEdit({ kind: "room" })}
                        >
                          Create room
                        </button>
                      }
                    >
                      Workflows are scoped to a room to keep research isolated.
                    </Empty>
                  ) : (
                    <>
                      <div className="workspace-controls">
                        <div className="tabs">
                          <button
                            className={workspaceTab === "graph" ? "active" : ""}
                            onClick={() => setWorkspaceTab("graph")}
                          >
                            <Icon name="flow" size={16} />
                            Graph workspace
                          </button>
                          <button
                            className={workspaceTab === "run" ? "active" : ""}
                            onClick={() => setWorkspaceTab("run")}
                          >
                            <Icon name="terminal" size={16} />
                            Research outputs{" "}
                            {roomRuns.length > 0 && (
                              <span>{roomRuns.length}</span>
                            )}
                          </button>
                        </div>
                        <div className="actions">
                          {workspaceTab === "graph" ? (
                            <>
                              <select
                                aria-label="Select workflow"
                                value={workflowId}
                                onChange={(e) => setWorkflowId(e.target.value)}
                              >
                                <option value="">New workflow</option>
                                {workflows.map((w) => (
                                  <option value={w.id} key={w.id}>
                                    {w.name}
                                  </option>
                                ))}
                              </select>
                              <button
                                className="button secondary compact"
                                onClick={() => setWorkflowId("")}
                              >
                                <Icon name="plus" />
                                New graph
                              </button>
                            </>
                          ) : (
                            <select
                              aria-label="Select research run"
                              value={runId}
                              onChange={(e) => {
                                const selected = roomRuns.find(
                                  (r) => r.id === e.target.value,
                                );
                                if (selected) openRun(selected);
                              }}
                            >
                              <option value="">Select a run</option>
                              {roomRuns.map((r) => (
                                <option key={r.id} value={r.id}>
                                  {date(r.created_at)} · {r.status} ·{" "}
                                  {r.objective.slice(0, 35)}
                                </option>
                              ))}
                            </select>
                          )}
                        </div>
                      </div>
                      {workspaceTab === "graph" ? (
                        <WorkflowStudio
                          key={workflowId || "new"}
                          workflow={workflow}
                          agents={state.agents}
                          room={currentRoom}
                          run={run?.workflow_id === workflowId ? run : null}
                          onSaved={(id) => void saved(id)}
                          onRun={setLauncher}
                          onEditAgent={(a) =>
                            setEdit({ kind: "agent", item: a })
                          }
                          onError={setError}
                        />
                      ) : run && run.room_id === roomId ? (
                        <RunPanel
                          run={run}
                          agents={state.agents}
                          onRefresh={() => void refreshRun()}
                          onError={setError}
                          onSaveFinding={(m) => void saveFinding(m)}
                        />
                      ) : (
                        <div className="panel">
                          {roomRuns.length ? (
                            <>
                              <h3>Research history</h3>
                              {roomRuns.map((r) => (
                                <button
                                  className="run-list-item"
                                  key={r.id}
                                  onClick={() => openRun(r)}
                                >
                                  <Icon name="flow" />
                                  <span>
                                    <strong>{r.objective}</strong>
                                    <small>{date(r.created_at)}</small>
                                  </span>
                                  <Status value={r.status} />
                                </button>
                              ))}
                            </>
                          ) : (
                            <Empty
                              icon="terminal"
                              title="No executions in this room yet"
                              action={
                                <button
                                  className="button primary"
                                  onClick={() =>
                                    workflow
                                      ? setLauncher(workflow)
                                      : setWorkspaceTab("graph")
                                  }
                                >
                                  Start a research run
                                </button>
                              }
                            >
                              Once you execute a workflow, inspect original
                              outputs, approvals and Judge assessments here.
                            </Empty>
                          )}
                        </div>
                      )}
                      <div className="workspace-note">
                        <Icon name="shield" size={16} />
                        <span>
                          Current policy: <b>{state.settings.mode} mode</b> ·{" "}
                          {state.settings.local_only
                            ? "Local providers only"
                            : "External calls require authorization"}{" "}
                          · Research roles are simulated specialties.
                        </span>
                      </div>
                    </>
                  )}
                </>
              )}

              {page === "agents" && (
                <>
                  <div className="section-line page-section-line">
                    <span className="muted">
                      {state.agents.length} independently configured specialists
                    </span>
                    <Badge>Unlimited configurations · resource bounded</Badge>
                  </div>
                  <div className="cards-grid agents-grid">
                    {state.agents.map((a) => {
                      const provider = state.providers.find(
                        (p) => p.id === a.provider_id,
                      );
                      return (
                        <article
                          className={`agent-card panel role-${a.role}`}
                          key={a.id}
                        >
                          <div className="section-line">
                            <span
                              className={`avatar large ${a.role === "judge" ? "purple" : ""}`}
                            >
                              <Icon
                                name={
                                  a.role === "judge"
                                    ? "shield"
                                    : a.role === "reviewer"
                                      ? "search"
                                      : a.role === "synthesis"
                                        ? "book"
                                        : "flask"
                                }
                                size={25}
                              />
                            </span>
                            <Badge
                              tone={a.role === "judge" ? "purple" : "neutral"}
                            >
                              LEVEL {a.level}
                            </Badge>
                          </div>
                          <h2>{a.name}</h2>
                          <span className="agent-role-label">
                            {a.department} / {a.role}
                          </span>
                          <p>{a.specialization || a.instructions}</p>
                          <div className="agent-model">
                            <Icon name="bolt" size={14} />
                            <span>{provider?.name ?? "Provider missing"}</span>
                            {provider?.protocol === "demo" && (
                              <Badge tone="amber">Simulated</Badge>
                            )}
                          </div>
                          <div className="agent-limits">
                            <span>
                              Input <b>{number(a.input_token_budget)}</b>
                            </span>
                            <span>
                              Output <b>{number(a.output_token_budget)}</b>
                            </span>
                            <span>
                              Budget <b>{money(a.spending_limit)}</b>
                            </span>
                          </div>
                          <div className="card-footer">
                            <button
                              className="button secondary compact"
                              onClick={() =>
                                setEdit({ kind: "agent", item: a })
                              }
                            >
                              <Icon name="edit" />
                              Configure
                            </button>
                            <button
                              className="icon-button"
                              aria-label={`Delete ${a.name}`}
                              onClick={() =>
                                setDeleting({
                                  kind: "agents",
                                  id: a.id,
                                  name: a.name,
                                })
                              }
                            >
                              <Icon name="trash" />
                            </button>
                          </div>
                        </article>
                      );
                    })}
                  </div>
                  <div className="notice">
                    <Icon name="info" />
                    <span>
                      Agents can share a model while keeping separate roles and
                      execution contexts. Free Mode requires verified free or
                      local providers for every node.
                    </span>
                  </div>
                </>
              )}

              {page === "knowledge" && (
                <>
                  <div className="library-toolbar">
                    <div className="search-box">
                      <Icon name="search" />
                      <input
                        id="vault-search"
                        value={query}
                        onChange={(e) => setQuery(e.target.value)}
                        placeholder="Search titles, content and tags…"
                        aria-label="Search knowledge vault"
                      />
                      <kbd>Ctrl K</kbd>
                    </div>
                    <Badge>{roomKnowledge.length} records in this room</Badge>
                    <button
                      className="button secondary compact"
                      onClick={() =>
                        download(
                          `${currentRoom?.name ?? "noesis"}-knowledge.json`,
                          roomKnowledge,
                        )
                      }
                    >
                      <Icon name="download" />
                      Export
                    </button>
                  </div>
                  {roomKnowledge.length ? (
                    <div className="knowledge-list">
                      {roomKnowledge
                        .filter((k) =>
                          `${k.title} ${k.content} ${k.tags.join(" ")}`
                            .toLowerCase()
                            .includes(query.toLowerCase()),
                        )
                        .map((k) => (
                          <article className="panel knowledge-card" key={k.id}>
                            <div className="section-line">
                              <div className="knowledge-title">
                                <Icon name="book" size={22} />
                                <h3>{k.title}</h3>
                              </div>
                              <Status value={k.verification} />
                            </div>
                            <div className="research-content preview">
                              {k.content}
                            </div>
                            {/^https?:\/\//i.test(k.source_url) && (
                              <a
                                href={k.source_url}
                                target="_blank"
                                rel="noopener noreferrer"
                                className="source-link"
                              >
                                <Icon name="external" size={14} />
                                {k.source_url}
                              </a>
                            )}
                            <div className="card-footer">
                              <div className="tags">
                                {k.tags.map((t) => (
                                  <Badge key={t}>{t}</Badge>
                                ))}
                                <small className="muted">
                                  {date(k.updated_at)}
                                </small>
                              </div>
                              <div className="actions">
                                <button
                                  className="button ghost compact"
                                  onClick={() =>
                                    setEdit({ kind: "knowledge", item: k })
                                  }
                                >
                                  Open record
                                </button>
                                <button
                                  className="icon-button"
                                  aria-label={`Delete ${k.title}`}
                                  onClick={() =>
                                    setDeleting({
                                      kind: "knowledge",
                                      id: k.id,
                                      name: k.title,
                                    })
                                  }
                                >
                                  <Icon name="trash" />
                                </button>
                              </div>
                            </div>
                          </article>
                        ))}
                    </div>
                  ) : (
                    <div className="panel">
                      <Empty
                        icon="book"
                        title="Give your research a memory"
                        action={
                          <button
                            className="button primary"
                            onClick={() => setEdit({ kind: "knowledge" })}
                          >
                            <Icon name="plus" />
                            Add your first record
                          </button>
                        }
                      >
                        Paste source passages and notes, or save an agent output
                        from a completed run. Evidence status stays visible.
                      </Empty>
                    </div>
                  )}
                </>
              )}

              {page === "hypotheses" && (
                <>
                  {roomHypotheses.length ? (
                    <div className="cards-grid">
                      {roomHypotheses.map((h) => (
                        <article className="panel hypothesis-card" key={h.id}>
                          <div className="section-line">
                            <Icon name="flask" size={24} />
                            <Status value={h.status} />
                          </div>
                          <h2>{h.title}</h2>
                          <p>{h.mechanism || "No mechanism recorded yet."}</p>
                          <div className="hypothesis-detail">
                            <span className="eyebrow">
                              FALSIFICATION CRITERIA
                            </span>
                            <p>
                              {h.falsification ||
                                "Define what observation would reject this hypothesis."}
                            </p>
                          </div>
                          <div className="card-footer">
                            <button
                              className="button secondary compact"
                              onClick={() =>
                                setEdit({ kind: "hypothesis", item: h })
                              }
                            >
                              Review hypothesis
                            </button>
                            <button
                              className="icon-button"
                              aria-label={`Delete ${h.title}`}
                              onClick={() =>
                                setDeleting({
                                  kind: "hypotheses",
                                  id: h.id,
                                  name: h.title,
                                })
                              }
                            >
                              <Icon name="trash" />
                            </button>
                          </div>
                        </article>
                      ))}
                    </div>
                  ) : (
                    <div className="panel">
                      <Empty
                        icon="flask"
                        title="A good question is a beginning"
                        action={
                          <button
                            className="button primary"
                            onClick={() => setEdit({ kind: "hypothesis" })}
                          >
                            Register a hypothesis
                          </button>
                        }
                      >
                        Record the proposed mechanism, predictions and
                        falsification criteria. Agreement between models alone
                        is not scientific evidence.
                      </Empty>
                    </div>
                  )}
                  <div className="notice">
                    <Icon name="info" />
                    <span>
                      This registry records your research assessments. Automated
                      scientific experiments and backtesting are not included in
                      this release.
                    </span>
                  </div>
                </>
              )}

              {page === "usage" && (
                <>
                  <div className="stats-grid">
                    <Stat
                      label="Total input tokens"
                      value={number(totalUsage.input_tokens)}
                      detail="All research runs"
                      icon="chart"
                    />
                    <Stat
                      label="Total output tokens"
                      value={number(totalUsage.output_tokens)}
                      detail="All agent responses"
                      icon="agents"
                    />
                    <Stat
                      label="Judge tokens"
                      value={number(
                        totalUsage.judge_input_tokens +
                          totalUsage.judge_output_tokens,
                      )}
                      detail={`${number(totalUsage.judge_input_tokens)} in / ${number(totalUsage.judge_output_tokens)} out`}
                      icon="shield"
                    />
                    <Stat
                      label="Estimated API cost"
                      value={money(totalUsage.cost)}
                      detail="Configured prices × recorded usage"
                      icon="bolt"
                    />
                  </div>
                  <div className="panel">
                    <div className="section-line">
                      <h3>Execution ledger</h3>
                      <Badge>
                        {number(totalUsage.cached_tokens)} cached tokens
                        reported
                      </Badge>
                    </div>
                    {!state.runs.length ? (
                      <Empty
                        icon="chart"
                        title="An empty ledger, ready for research"
                      >
                        Actual execution records will appear here. No usage or
                        performance metrics are simulated in this dashboard.
                      </Empty>
                    ) : (
                      <div className="table-wrap">
                        <table>
                          <thead>
                            <tr>
                              <th>Research objective</th>
                              <th>Status</th>
                              <th>Total tokens</th>
                              <th>Judge tokens</th>
                              <th>Cost</th>
                              <th>Usage source</th>
                            </tr>
                          </thead>
                          <tbody>
                            {state.runs.map((r) => (
                              <tr
                                key={r.id}
                                onClick={() => openRun(r)}
                                tabIndex={0}
                                onKeyDown={(e) =>
                                  e.key === "Enter" && openRun(r)
                                }
                              >
                                <td>
                                  <strong>{r.objective.slice(0, 80)}</strong>
                                  <small>{date(r.created_at)}</small>
                                </td>
                                <td>
                                  <Status value={r.status} />
                                </td>
                                <td className="mono">
                                  {number(
                                    (r.usage?.input_tokens ?? 0) +
                                      (r.usage?.output_tokens ?? 0),
                                  )}
                                </td>
                                <td className="mono">
                                  {number(
                                    (r.usage?.judge_input_tokens ?? 0) +
                                      (r.usage?.judge_output_tokens ?? 0),
                                  )}
                                </td>
                                <td className="mono">{money(r.usage?.cost)}</td>
                                <td>
                                  {r.usage?.estimated
                                    ? "Includes estimates"
                                    : "Provider reported"}
                                </td>
                              </tr>
                            ))}
                          </tbody>
                        </table>
                      </div>
                    )}
                  </div>
                  <div className="notice">
                    <Icon name="info" />
                    <span>
                      Costs are estimates based on your configured prices, not
                      billing statements. Unknown or estimated usage is retained
                      conservatively after failures and interruptions. The
                      application blocks further calls at configured limits.
                    </span>
                  </div>
                </>
              )}

              {page === "settings" && (
                <>
                  <section className="panel provider-section">
                    <div className="section-line">
                      <div>
                        <h3>Model providers</h3>
                        <p className="muted small">
                          Use local models, a free provider or your own API
                          account.
                        </p>
                      </div>
                      <button
                        className="button primary compact"
                        onClick={() => setEdit({ kind: "provider" })}
                      >
                        <Icon name="plus" />
                        Add provider
                      </button>
                    </div>
                    <div className="provider-list">
                      {state.providers.map((p) => (
                        <div className="provider-row" key={p.id}>
                          <span
                            className={`provider-symbol ${p.protocol === "demo" ? "demo" : ""}`}
                          >
                            <Icon
                              name={p.protocol === "demo" ? "flask" : "bolt"}
                              size={23}
                            />
                          </span>
                          <div className="provider-detail">
                            <div className="provider-title">
                              <strong>{p.name}</strong>
                              <Badge
                                tone={
                                  p.protocol === "demo"
                                    ? "amber"
                                    : p.free_eligible
                                      ? "mint"
                                      : "neutral"
                                }
                              >
                                {p.protocol === "demo"
                                  ? "Simulated"
                                  : p.free_eligible
                                    ? "Free / local"
                                    : "Custom pricing"}
                              </Badge>
                            </div>
                            <p className="mono">
                              {p.model || "No model selected"}
                            </p>
                            <small>
                              {p.base_url || "Offline demonstration"}{" "}
                              {p.has_api_key ? "· Key saved" : ""}
                            </small>
                          </div>
                          <div className="actions">
                            <button
                              className="button secondary compact"
                              onClick={() => void providerAction(p, "test")}
                              disabled={busy !== ""}
                            >
                              {busy === `${p.id}-test` ? "Testing…" : "Test"}
                            </button>
                            <button
                              className="button ghost compact"
                              onClick={() => void providerAction(p, "models")}
                              disabled={busy !== ""}
                            >
                              Models
                            </button>
                            <button
                              className="icon-button"
                              aria-label={`Edit ${p.name}`}
                              onClick={() =>
                                setEdit({ kind: "provider", item: p })
                              }
                            >
                              <Icon name="edit" />
                            </button>
                            <button
                              className="icon-button"
                              aria-label={`Delete ${p.name}`}
                              onClick={() =>
                                setDeleting({
                                  kind: "providers",
                                  id: p.id,
                                  name: p.name,
                                })
                              }
                            >
                              <Icon name="trash" />
                            </button>
                          </div>
                        </div>
                      ))}
                    </div>
                    <p className="muted small">
                      Only implemented protocols are offered: OpenAI compatible,
                      Gemini, Anthropic and demonstration. Configure exact
                      endpoint compatibility and model capabilities;
                      availability and prices are not assumed.
                    </p>
                  </section>
                  <PolicySettings
                    initial={state.settings}
                    onSaved={async () => {
                      await saved();
                    }}
                    onError={setError}
                  />
                  <section className="panel data-settings">
                    <div>
                      <h3>Local data & portability</h3>
                      <p className="muted">
                        Export your research and create a consistent SQLite
                        backup. API secrets are excluded from exports.
                      </p>
                    </div>
                    <div className="actions">
                      <button
                        className="button secondary"
                        onClick={async () => {
                          try {
                            download(
                              "noesis-project-export.json",
                              await api("/export"),
                            );
                          } catch (e) {
                            setError((e as Error).message);
                          }
                        }}
                      >
                        <Icon name="download" />
                        Export research
                      </button>
                      <button
                        className="button secondary"
                        onClick={async () => {
                          try {
                            setResult({
                              title: "Database backup created",
                              value: await api("/backup", "POST", {}),
                            });
                          } catch (e) {
                            setError((e as Error).message);
                          }
                        }}
                      >
                        <Icon name="copy" />
                        Create backup
                      </button>
                    </div>
                  </section>
                  <div className="settings-footnote">
                    <p>NOESIS 0.1 · Local research workbench</p>
                    <p>
                      Keyboard shortcuts: <kbd>Alt 1</kbd> overview{" "}
                      <kbd>Alt 2</kbd> workflow studio <kbd>Ctrl K</kbd> search
                      knowledge
                    </p>
                  </div>
                </>
              )}
            </>
          )}
        </main>
        <footer className="statusbar">
          <span>
            <i className={error ? "status-dot amber" : "status-dot"} />
            NOESIS LOCAL
          </span>
          <span>{activeRuns} running workflows</span>
          <span>
            {number(totalUsage.input_tokens + totalUsage.output_tokens)} tokens
          </span>
          <span>{money(totalUsage.cost)} estimated</span>
          <span className="status-mode">
            <Icon name="shield" size={12} />
            {state.settings.mode.toUpperCase()} MODE
          </span>
        </footer>
      </div>
      {toast && (
        <div className="toast" role="status">
          <Icon name="check" />
          {toast}
        </div>
      )}
      {edit?.kind === "provider" && (
        <ProviderForm
          item={edit.item}
          providers={state.providers}
          onClose={() => setEdit(null)}
          onSaved={() => void saved()}
        />
      )}
      {edit?.kind === "agent" && (
        <AgentForm
          item={edit.item}
          providers={state.providers}
          onClose={() => setEdit(null)}
          onSaved={() => void saved()}
        />
      )}
      {edit?.kind === "room" && (
        <RoomForm
          item={edit.item}
          onClose={() => setEdit(null)}
          onSaved={() => void saved()}
        />
      )}
      {edit?.kind === "knowledge" && (
        <KnowledgeForm
          item={edit.item}
          rooms={state.rooms}
          roomId={roomId}
          onClose={() => setEdit(null)}
          onSaved={() => void saved()}
        />
      )}
      {edit?.kind === "hypothesis" && (
        <HypothesisForm
          item={edit.item}
          roomId={roomId}
          onClose={() => setEdit(null)}
          onSaved={() => void saved()}
        />
      )}
      {launcher && (
        <RunLauncher
          workflow={launcher}
          room={state.rooms.find((r) => r.id === launcher.room_id)}
          policy={state.settings}
          onClose={() => setLauncher(null)}
          onStarted={(r) => {
            openRun(r);
            void refresh();
          }}
        />
      )}
      {deleting && (
        <Modal
          title={`Delete ${deleting.name}?`}
          onClose={() => setDeleting(null)}
        >
          <p>
            The configuration or record will be removed. Existing run snapshots
            and execution history remain preserved. Referenced configurations
            may be protected from deletion.
          </p>
          <div className="form-footer">
            <button className="button ghost" onClick={() => setDeleting(null)}>
              Keep it
            </button>
            <button
              className="button danger"
              onClick={async () => {
                try {
                  await api(`/${deleting.kind}/${deleting.id}`, "DELETE");
                  setDeleting(null);
                  await saved();
                } catch (e) {
                  setError((e as Error).message);
                  setDeleting(null);
                }
              }}
            >
              Delete record
            </button>
          </div>
        </Modal>
      )}
      {result && (
        <Modal title={result.title} onClose={() => setResult(null)} wide>
          <JsonView value={result.value} />
        </Modal>
      )}
    </div>
  );
}

function PolicySettings({
  initial,
  onSaved,
  onError,
}: {
  initial: Policy;
  onSaved: () => void;
  onError: (message: string) => void;
}) {
  const [policy, setPolicy] = useState(initial);
  const [busy, setBusy] = useState(false);
  useEffect(() => {
    setPolicy(initial);
  }, [initial]);
  return (
    <section className="panel policy-settings">
      <div className="section-line">
        <div>
          <h3>Default execution policy</h3>
          <p className="muted small">
            Runs retain their spending and model policies. Local-only privacy is
            checked again before each new call.
          </p>
        </div>
        <Icon name="shield" size={24} />
      </div>
      <form
        onSubmit={async (e) => {
          e.preventDefault();
          setBusy(true);
          try {
            await api("/settings", "PUT", policy);
            onSaved();
          } catch (e) {
            onError((e as Error).message);
          } finally {
            setBusy(false);
          }
        }}
      >
        <div className="form-grid">
          <Field label="Execution profile">
            <select
              value={policy.mode}
              onChange={(e) =>
                setPolicy({ ...policy, mode: e.target.value as Policy["mode"] })
              }
            >
              <option value="free">Free</option>
              <option value="economy">Economy</option>
              <option value="hybrid">Hybrid</option>
              <option value="quality">Maximum quality</option>
            </select>
          </Field>
          <Field label="Run token limit">
            <input
              type="number"
              min="256"
              value={policy.max_tokens}
              onChange={(e) =>
                setPolicy({ ...policy, max_tokens: Number(e.target.value) })
              }
            />
          </Field>
          <Field label="Run spending limit · USD">
            <input
              type="number"
              min="0"
              step="any"
              value={policy.spending_limit}
              onChange={(e) =>
                setPolicy({ ...policy, spending_limit: Number(e.target.value) })
              }
            />
          </Field>
          <Field label="Revision limit">
            <input
              type="number"
              min="0"
              max="20"
              value={policy.max_revision_rounds}
              onChange={(e) =>
                setPolicy({
                  ...policy,
                  max_revision_rounds: Number(e.target.value),
                })
              }
            />
          </Field>
        </div>
        <label className="check-field">
          <input
            type="checkbox"
            checked={policy.local_only}
            onChange={(e) =>
              setPolicy({
                ...policy,
                local_only: e.target.checked,
                allow_external: e.target.checked
                  ? false
                  : policy.allow_external,
              })
            }
          />
          <span>
            <strong>Local-only privacy mode</strong>
            <small>
              Block external provider calls, including connectivity tests and
              model discovery.
            </small>
          </span>
        </label>
        {!policy.local_only && (
          <label className="check-field">
            <input
              type="checkbox"
              checked={policy.allow_external}
              onChange={(e) =>
                setPolicy({ ...policy, allow_external: e.target.checked })
              }
            />
            <span>
              Authorize research transmission and provider test requests to
              configured cloud endpoints.
            </span>
          </label>
        )}
        <div className="form-footer">
          <button className="button primary" disabled={busy}>
            {busy ? "Saving…" : "Save execution policy"}
          </button>
        </div>
      </form>
    </section>
  );
}
