import { useState, type FormEvent } from "react";
import { api } from "./api";
import { Field, Modal } from "./ui";
import type { Agent, Provider, Room, Knowledge, Hypothesis } from "./types";

type CloseSave = { onClose: () => void; onSaved: () => void };
function FormError({ error }: { error: string }) {
  return error ? (
    <div className="notice error" role="alert">
      {error}
    </div>
  ) : null;
}
function Footer({
  busy,
  onClose,
  label = "Save changes",
}: {
  busy: boolean;
  onClose: () => void;
  label?: string;
}) {
  return (
    <div className="form-footer">
      <button type="button" className="button ghost" onClick={onClose}>
        Cancel
      </button>
      <button className="button primary" disabled={busy}>
        {busy ? "Saving…" : label}
      </button>
    </div>
  );
}

const providerDefaults: Omit<Provider, "id"> = {
  name: "",
  protocol: "openai",
  base_url: "http://127.0.0.1:11434/v1",
  model: "",
  context_window: 8192,
  max_output_tokens: 1024,
  temperature: 0.4,
  timeout: 90,
  requests_per_minute: 30,
  input_price: null,
  output_price: null,
  free_eligible: false,
  capabilities: {
    streaming: true,
    stream_usage: false,
    structured_output: false,
    tools: false,
    multimodal: false,
    temperature: false,
    reasoning: false,
  },
  custom_headers: {},
  reasoning: {},
  fallback_provider_id: null,
  output_token_parameter: "max_tokens",
};
export function ProviderForm({
  item,
  providers,
  onClose,
  onSaved,
}: CloseSave & { item?: Provider; providers: Provider[] }) {
  const [form, setForm] = useState({
    ...providerDefaults,
    ...item,
    api_key: "",
  });
  const [headers, setHeaders] = useState(
    JSON.stringify(item?.custom_headers ?? {}, null, 2),
  );
  const [reasoning, setReasoning] = useState(
    JSON.stringify(item?.reasoning ?? {}, null, 2),
  );
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  function field<K extends keyof typeof form>(key: K, value: (typeof form)[K]) {
    setForm((f) => ({ ...f, [key]: value }));
  }
  async function submit(e: FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError("");
    try {
      // This diagnostic is returned when the OS keyring is unavailable; it is
      // read-only and must not enter the validated provider configuration.
      const provider = { ...form } as Record<string, unknown>;
      delete provider.credential_store_error;
      await api(
        `/providers${item ? `/${item.id}` : ""}`,
        item ? "PUT" : "POST",
        {
          ...provider,
          custom_headers: JSON.parse(headers),
          reasoning: JSON.parse(reasoning),
        },
      );
      onSaved();
      onClose();
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  }
  function preset(value: string) {
    const presets: Record<string, Partial<typeof form>> = {
      ollama: {
        name: "Ollama",
        protocol: "openai",
        base_url: "http://127.0.0.1:11434/v1",
        input_price: 0,
        output_price: 0,
        free_eligible: true,
      },
      lmstudio: {
        name: "LM Studio",
        protocol: "openai",
        base_url: "http://127.0.0.1:1234/v1",
        input_price: 0,
        output_price: 0,
        free_eligible: true,
      },
      openrouter: {
        name: "OpenRouter",
        protocol: "openai",
        base_url: "https://openrouter.ai/api/v1",
        input_price: null,
        output_price: null,
        free_eligible: false,
      },
      gemini: {
        name: "Google Gemini",
        protocol: "gemini",
        base_url: "https://generativelanguage.googleapis.com/v1beta",
        input_price: null,
        output_price: null,
        free_eligible: false,
      },
      anthropic: {
        name: "Anthropic",
        protocol: "anthropic",
        base_url: "https://api.anthropic.com/v1",
        input_price: null,
        output_price: null,
        free_eligible: false,
      },
      openai: {
        name: "OpenAI",
        protocol: "openai",
        base_url: "https://api.openai.com/v1",
        input_price: null,
        output_price: null,
        free_eligible: false,
      },
      custom: {
        name: "Custom provider",
        protocol: "openai",
        base_url: "https://",
        input_price: null,
        output_price: null,
        free_eligible: false,
      },
    };
    setForm((f) => ({ ...f, ...presets[value] }));
  }
  return (
    <Modal
      title={item ? "Configure provider" : "Connect a provider"}
      subtitle="Credentials stay in your operating system credential store."
      onClose={onClose}
      wide
    >
      <form onSubmit={submit}>
        {!item && (
          <Field label="Start from an endpoint">
            <select defaultValue="" onChange={(e) => preset(e.target.value)}>
              <option value="" disabled>
                Choose a provider preset
              </option>
              <option value="ollama">Ollama · local</option>
              <option value="lmstudio">LM Studio · local</option>
              <option value="openrouter">OpenRouter</option>
              <option value="gemini">Google Gemini</option>
              <option value="anthropic">Anthropic</option>
              <option value="openai">OpenAI</option>
              <option value="custom">Custom compatible endpoint</option>
            </select>
          </Field>
        )}
        <div className="form-grid">
          <Field label="Display name">
            <input
              required
              value={form.name}
              onChange={(e) => field("name", e.target.value)}
            />
          </Field>
          <Field label="API protocol">
            <select
              value={form.protocol}
              onChange={(e) => {
                const protocol = e.target.value as Provider["protocol"];
                setForm((f) => ({ ...f, protocol, ...(protocol === "demo" ? {
                  model: "noesis-demo", base_url: "", input_price: 0,
                  output_price: 0, free_eligible: true,
                } : {}) }));
              }}
            >
              <option value="openai">OpenAI compatible</option>
              <option value="gemini">Google Gemini</option>
              <option value="anthropic">Anthropic Messages</option>
              <option value="demo">Demonstration</option>
            </select>
          </Field>
          <Field label="Base URL" wide>
            <input
              required={form.protocol !== "demo"}
              value={form.base_url}
              onChange={(e) => field("base_url", e.target.value)}
            />
          </Field>
          <Field
            label="Model ID"
            hint="Use the exact model identifier from your provider."
          >
            <input
              required={form.protocol !== "demo"}
              value={form.model}
              onChange={(e) => field("model", e.target.value)}
            />
          </Field>
          <Field
            label={
              item?.has_api_key
                ? "API key · saved; leave blank to keep"
                : "API key"
            }
          >
            <input
              type="password"
              autoComplete="off"
              value={form.api_key}
              onChange={(e) => field("api_key", e.target.value)}
            />
          </Field>
          <Field label="Context window">
            <input
              type="number"
              min="256"
              value={form.context_window}
              onChange={(e) => field("context_window", Number(e.target.value))}
            />
          </Field>
          <Field label="Maximum output tokens">
            <input
              type="number"
              min="16"
              value={form.max_output_tokens}
              onChange={(e) =>
                field("max_output_tokens", Number(e.target.value))
              }
            />
          </Field>
          <Field label="Input price · USD / million tokens">
            <input
              type="number"
              min="0"
              step="any"
              placeholder="Unknown"
              value={form.input_price ?? ""}
              onChange={(e) =>
                field(
                  "input_price",
                  e.target.value === "" ? null : Number(e.target.value),
                )
              }
            />
          </Field>
          <Field label="Output price · USD / million tokens">
            <input
              type="number"
              min="0"
              step="any"
              placeholder="Unknown"
              value={form.output_price ?? ""}
              onChange={(e) =>
                field(
                  "output_price",
                  e.target.value === "" ? null : Number(e.target.value),
                )
              }
            />
          </Field>
        </div>
        <label className="check-field">
          <input
            type="checkbox"
            checked={form.free_eligible}
            onChange={(e) => field("free_eligible", e.target.checked)}
          />
          <span>
            I have verified this model is free or local. No paid fallback is
            allowed in Free Mode.
          </span>
        </label>
        <details>
          <summary>Capabilities and request controls</summary>
          <div className="form-grid">
            <Field label="Temperature">
              <input
                type="number"
                step="0.1"
                min="0"
                max="2"
                value={form.temperature}
                onChange={(e) => field("temperature", Number(e.target.value))}
              />
            </Field>
            <Field label="Request timeout · seconds">
              <input
                type="number"
                min="1"
                value={form.timeout}
                onChange={(e) => field("timeout", Number(e.target.value))}
              />
            </Field>
            <Field label="Requests per minute">
              <input
                type="number"
                min="1"
                value={form.requests_per_minute}
                onChange={(e) =>
                  field("requests_per_minute", Number(e.target.value))
                }
              />
            </Field>
            <Field label="Explicit fallback provider">
              <select
                value={form.fallback_provider_id ?? ""}
                onChange={(e) =>
                  field("fallback_provider_id", e.target.value || null)
                }
              >
                <option value="">No fallback</option>
                {providers
                  .filter((p) => p.id !== item?.id)
                  .map((p) => (
                    <option key={p.id} value={p.id}>
                      {p.name}
                    </option>
                  ))}
              </select>
            </Field>
          </div>
          <Field label="OpenAI output limit parameter">
            <select
              value={form.output_token_parameter ?? "max_tokens"}
              onChange={(e) =>
                field(
                  "output_token_parameter",
                  e.target.value as Provider["output_token_parameter"],
                )
              }
            >
              <option value="max_tokens">
                max_tokens · compatible endpoints
              </option>
              <option value="max_completion_tokens">
                max_completion_tokens · supported OpenAI models
              </option>
            </select>
          </Field>
          <div className="checks">
            {Object.entries(form.capabilities).map(([key, value]) => (
              <label key={key} className="check-field">
                <input
                  type="checkbox"
                  checked={value}
                  onChange={(e) =>
                    field("capabilities", {
                      ...form.capabilities,
                      [key]: e.target.checked,
                    })
                  }
                />
                {key.replaceAll("_", " ")}
              </label>
            ))}
          </div>
          <Field
            label="Public custom headers · JSON"
            hint="Do not put secrets here. Use the API key field for credentials."
          >
            <textarea
              className="mono"
              rows={3}
              value={headers}
              onChange={(e) => setHeaders(e.target.value)}
            />
          </Field>
          <Field
            label="Reasoning settings · JSON"
            hint="Only parameters supported by this model should be enabled."
          >
            <textarea
              className="mono"
              rows={3}
              value={reasoning}
              onChange={(e) => setReasoning(e.target.value)}
            />
          </Field>
        </details>
        {item?.has_api_key && (
          <button
            type="button"
            className="button danger-text compact"
            disabled={busy}
            onClick={async () => {
              setBusy(true);
              try {
                await api(`/providers/${item.id}/key`, "DELETE");
                onSaved();
                onClose();
              } catch (e) {
                setError((e as Error).message);
              } finally {
                setBusy(false);
              }
            }}
          >
            Remove saved API key
          </button>
        )}
        <FormError error={error} />
        <Footer
          busy={busy}
          onClose={onClose}
          label={item ? "Save provider" : "Add provider"}
        />
      </form>
    </Modal>
  );
}

export function AgentForm({
  item,
  providers,
  onClose,
  onSaved,
}: CloseSave & { item?: Agent; providers: Provider[] }) {
  const [form, setForm] = useState<Omit<Agent, "id">>({
    name: "",
    avatar: "",
    role: "researcher",
    department: "Research",
    provider_id: providers[0]?.id ?? "",
    model: "",
    instructions:
      "Investigate the objective independently. Separate observations from assumptions. Identify uncertainties, falsification criteria and evidence needed. Never invent citations or results.",
    specialization: "",
    methodology: "Independent analysis and evidence review",
    level: 0,
    input_token_budget: 6000,
    output_token_budget: 1000,
    spending_limit: 0,
    max_rounds: 3,
    permissions: [],
    memory_enabled: false,
    independent: true,
    rubric: {},
    ...item,
  });
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [rubric, setRubric] = useState(
    JSON.stringify(item?.rubric ?? {}, null, 2),
  );
  function field<K extends keyof typeof form>(key: K, value: (typeof form)[K]) {
    setForm((f) => ({ ...f, [key]: value }));
  }
  async function submit(e: FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError("");
    try {
      await api(`/agents${item ? `/${item.id}` : ""}`, item ? "PUT" : "POST", {
        ...form,
        rubric: JSON.parse(rubric),
      });
      onSaved();
      onClose();
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  }
  return (
    <Modal
      title={item ? "Configure specialist" : "Create a specialist"}
      subtitle="Independent instructions, execution context and budgets for every agent."
      onClose={onClose}
      wide
    >
      <form onSubmit={submit}>
        <div className="form-grid">
          <Field label="Name">
            <input
              required
              value={form.name}
              onChange={(e) => field("name", e.target.value)}
            />
          </Field>
          <Field label="Evaluation role">
            <select
              value={form.role}
              onChange={(e) => field("role", e.target.value as Agent["role"])}
            >
              <option value="researcher">Researcher</option>
              <option value="reviewer">Critical reviewer</option>
              <option value="synthesis">Synthesis</option>
              <option value="judge">Main Judge</option>
            </select>
          </Field>
          <Field label="Department">
            <input
              value={form.department}
              onChange={(e) => field("department", e.target.value)}
            />
          </Field>
          <Field label="Hierarchy level">
            <input
              type="number"
              min="0"
              value={form.level}
              onChange={(e) => field("level", Number(e.target.value))}
            />
          </Field>
          <Field label="Provider">
            <select
              required
              value={form.provider_id}
              onChange={(e) => field("provider_id", e.target.value)}
            >
              {providers.map((p) => (
                <option key={p.id} value={p.id}>
                  {p.name}
                </option>
              ))}
            </select>
          </Field>
          <Field
            label="Model override"
            hint="Leave blank to use the provider's model."
          >
            <input
              value={form.model ?? ""}
              onChange={(e) => field("model", e.target.value)}
            />
          </Field>
          <Field label="Specialization" wide>
            <input
              value={form.specialization}
              onChange={(e) => field("specialization", e.target.value)}
              placeholder="e.g. Applied mathematics, market microstructure"
            />
          </Field>
          <Field label="System instructions" wide>
            <textarea
              required
              rows={5}
              value={form.instructions}
              onChange={(e) => field("instructions", e.target.value)}
            />
          </Field>
          <Field label="Research methodology" wide>
            <input
              value={form.methodology}
              onChange={(e) => field("methodology", e.target.value)}
            />
          </Field>
          <Field label="Input token limit">
            <input
              type="number"
              min="256"
              value={form.input_token_budget}
              onChange={(e) =>
                field("input_token_budget", Number(e.target.value))
              }
            />
          </Field>
          <Field label="Output token limit">
            <input
              type="number"
              min="16"
              value={form.output_token_budget}
              onChange={(e) =>
                field("output_token_budget", Number(e.target.value))
              }
            />
          </Field>
          <Field label="Spending limit · USD">
            <input
              type="number"
              min="0"
              step="any"
              value={form.spending_limit}
              onChange={(e) => field("spending_limit", Number(e.target.value))}
            />
          </Field>
          <Field label="Maximum executions">
            <input
              type="number"
              min="1"
              value={form.max_rounds}
              onChange={(e) => field("max_rounds", Number(e.target.value))}
            />
          </Field>
        </div>
        <label className="check-field">
          <input
            type="checkbox"
            checked={form.independent}
            onChange={(e) => field("independent", e.target.checked)}
          />
          Require independent evaluation context
        </label>
        <details>
          <summary>Evaluation rubric</summary>
          <Field label="Criteria · JSON object">
            <textarea
              className="mono"
              rows={4}
              value={rubric}
              onChange={(e) => setRubric(e.target.value)}
            />
          </Field>
        </details>
        <p className="muted small">
          Agent roles simulate specialties and do not confer professional
          credentials. No shell or trading permissions are granted.
        </p>
        <FormError error={error} />
        <Footer
          busy={busy}
          onClose={onClose}
          label={item ? "Save specialist" : "Create specialist"}
        />
      </form>
    </Modal>
  );
}

export const roomTemplates = [
  "Research Laboratory",
  "Mathematics Laboratory",
  "Physics Laboratory",
  "Quantitative Research Laboratory",
  "Strategy Development Room",
  "Engineering Laboratory",
  "Conference Room",
  "Debate Chamber",
  "Peer Review Chamber",
  "Intelligence Room",
  "Knowledge Vault",
  "Custom",
];
export function RoomForm({
  item,
  onClose,
  onSaved,
}: CloseSave & { item?: Room }) {
  const [form, setForm] = useState({
    name: "",
    template: "Research Laboratory",
    objective: "",
    description: "",
    ...item,
  });
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  async function submit(e: FormEvent) {
    e.preventDefault();
    setBusy(true);
    try {
      await api(
        `/rooms${item ? `/${item.id}` : ""}`,
        item ? "PUT" : "POST",
        form,
      );
      onSaved();
      onClose();
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  }
  return (
    <Modal
      title={item ? "Edit research room" : "Open a research room"}
      onClose={onClose}
    >
      <form onSubmit={submit}>
        <Field label="Room name">
          <input
            required
            value={form.name}
            onChange={(e) => setForm({ ...form, name: e.target.value })}
          />
        </Field>
        <Field label="Department template">
          <select
            value={form.template}
            onChange={(e) => setForm({ ...form, template: e.target.value })}
          >
            {roomTemplates.map((t) => (
              <option key={t}>{t}</option>
            ))}
          </select>
        </Field>
        <Field label="Research objective">
          <textarea
            rows={4}
            value={form.objective}
            onChange={(e) => setForm({ ...form, objective: e.target.value })}
          />
        </Field>
        <Field label="Description">
          <textarea
            rows={2}
            value={form.description}
            onChange={(e) => setForm({ ...form, description: e.target.value })}
          />
        </Field>
        <FormError error={error} />
        <Footer
          busy={busy}
          onClose={onClose}
          label={item ? "Save room" : "Create room"}
        />
      </form>
    </Modal>
  );
}

export function KnowledgeForm({
  item,
  rooms,
  roomId,
  onClose,
  onSaved,
}: CloseSave & { item?: Knowledge; rooms: Room[]; roomId: string }) {
  const [form, setForm] = useState({
    title: "",
    room_id: roomId,
    content: "",
    source_url: "",
    verification: "unverified",
    ...item,
  });
  const [tags, setTags] = useState(item?.tags.join(", ") ?? "");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  async function submit(e: FormEvent) {
    e.preventDefault();
    setBusy(true);
    try {
      await api(
        `/knowledge${item ? `/${item.id}` : ""}`,
        item ? "PUT" : "POST",
        {
          ...form,
          tags: tags
            .split(",")
            .map((t) => t.trim())
            .filter(Boolean),
        },
      );
      onSaved();
      onClose();
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  }
  return (
    <Modal
      title={item ? "Edit knowledge record" : "Add to the knowledge vault"}
      subtitle="Retain source provenance and record the actual verification state."
      onClose={onClose}
      wide
    >
      <form onSubmit={submit}>
        <div className="form-grid">
          <Field label="Title">
            <input
              required
              value={form.title}
              onChange={(e) => setForm({ ...form, title: e.target.value })}
            />
          </Field>
          <Field label="Research room">
            <select
              value={form.room_id}
              onChange={(e) => setForm({ ...form, room_id: e.target.value })}
            >
              {rooms.map((r) => (
                <option key={r.id} value={r.id}>
                  {r.name}
                </option>
              ))}
            </select>
          </Field>
          <Field label="Source URL" wide>
            <input
              type="url"
              value={form.source_url}
              onChange={(e) => setForm({ ...form, source_url: e.target.value })}
            />
          </Field>
          <Field label="Content or source passage" wide>
            <textarea
              required
              rows={9}
              value={form.content}
              onChange={(e) => setForm({ ...form, content: e.target.value })}
            />
          </Field>
          <Field label="Verification status">
            <select
              value={form.verification}
              onChange={(e) =>
                setForm({ ...form, verification: e.target.value })
              }
            >
              <option value="unverified">Unverified</option>
              <option value="accessed">Source accessed</option>
              <option value="verified">Verified by you</option>
            </select>
          </Field>
          <Field label="Tags · comma separated">
            <input value={tags} onChange={(e) => setTags(e.target.value)} />
          </Field>
        </div>
        <p className="muted small">
          Changing this status records your assessment; it does not perform
          automated fact checking.
        </p>
        <FormError error={error} />
        <Footer busy={busy} onClose={onClose} />
      </form>
    </Modal>
  );
}

export function HypothesisForm({
  item,
  roomId,
  onClose,
  onSaved,
}: CloseSave & { item?: Hypothesis; roomId: string }) {
  const [form, setForm] = useState({
    room_id: roomId,
    title: "",
    mechanism: "",
    predictions: "",
    falsification: "",
    status: "Proposed",
    evidence: [],
    ...item,
  });
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  async function submit(e: FormEvent) {
    e.preventDefault();
    setBusy(true);
    try {
      await api(
        `/hypotheses${item ? `/${item.id}` : ""}`,
        item ? "PUT" : "POST",
        form,
      );
      onSaved();
      onClose();
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  }
  return (
    <Modal
      title={item ? "Review hypothesis" : "Register a hypothesis"}
      subtitle="A model proposal remains a hypothesis until tested against evidence."
      onClose={onClose}
      wide
    >
      <form onSubmit={submit}>
        <Field label="Research question or hypothesis">
          <input
            required
            value={form.title}
            onChange={(e) => setForm({ ...form, title: e.target.value })}
          />
        </Field>
        <Field label="Proposed mechanism">
          <textarea
            rows={3}
            value={form.mechanism}
            onChange={(e) => setForm({ ...form, mechanism: e.target.value })}
          />
        </Field>
        <Field label="Testable predictions">
          <textarea
            rows={3}
            value={form.predictions}
            onChange={(e) => setForm({ ...form, predictions: e.target.value })}
          />
        </Field>
        <Field label="Falsification criteria">
          <textarea
            rows={3}
            value={form.falsification}
            onChange={(e) =>
              setForm({ ...form, falsification: e.target.value })
            }
          />
        </Field>
        <Field label="Status">
          <select
            value={form.status}
            onChange={(e) => setForm({ ...form, status: e.target.value })}
          >
            {[
              "Proposed",
              "Under investigation",
              "Experimentally supported",
              "Inconclusive",
              "Rejected",
              "Archived",
            ].map((s) => (
              <option key={s} value={s}>
                {s.replaceAll("_", " ")}
              </option>
            ))}
          </select>
        </Field>
        <FormError error={error} />
        <Footer busy={busy} onClose={onClose} />
      </form>
    </Modal>
  );
}
