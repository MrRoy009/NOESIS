export interface Entity {
  id: string;
  created_at?: string;
  updated_at?: string;
  version?: number;
}
export interface Provider extends Entity {
  name: string;
  protocol: "demo" | "openai" | "gemini" | "anthropic";
  base_url: string;
  model: string;
  context_window: number;
  max_output_tokens: number;
  temperature: number;
  timeout: number;
  requests_per_minute: number;
  input_price: number | null;
  output_price: number | null;
  free_eligible: boolean;
  has_api_key?: boolean;
  capabilities: Record<string, boolean>;
  custom_headers: Record<string, string>;
  reasoning: Record<string, unknown>;
  fallback_provider_id?: string | null;
  api_key?: string;
  output_token_parameter?: "max_tokens" | "max_completion_tokens";
}
export interface Agent extends Entity {
  name: string;
  avatar: string;
  role: "researcher" | "reviewer" | "synthesis" | "judge";
  department: string;
  provider_id: string;
  model?: string;
  instructions: string;
  specialization: string;
  methodology: string;
  level: number;
  input_token_budget: number;
  output_token_budget: number;
  spending_limit: number;
  max_rounds: number;
  permissions: string[];
  memory_enabled: boolean;
  independent: boolean;
  rubric: Record<string, unknown>;
}
export interface Room extends Entity {
  name: string;
  template: string;
  objective: string;
  description: string;
}
export interface FlowNode {
  id: string;
  agent_id: string;
  position: { x: number; y: number };
  external?: boolean;
}
export interface FlowEdge {
  id: string;
  source: string;
  target: string;
  mode: "auto" | "manual" | "approval";
  context: "summary" | "full" | "reference";
}
export interface Workflow extends Entity {
  room_id: string;
  name: string;
  nodes: FlowNode[];
  edges: FlowEdge[];
  max_revision_rounds: number;
}
export interface Policy {
  mode: "free" | "economy" | "hybrid" | "quality";
  local_only: boolean;
  allow_external: boolean;
  max_tokens: number;
  spending_limit: number;
  max_revision_rounds: number;
  theme?: string;
}
export interface Usage {
  input_tokens: number;
  output_tokens: number;
  judge_input_tokens: number;
  judge_output_tokens: number;
  cached_tokens: number;
  cost: number;
  estimated: boolean;
}
export interface Message {
  id: string;
  sender?: string;
  sender_agent?: string;
  node_id?: string;
  content: string;
  evidence?: unknown[];
  assumptions?: string[];
  uncertainties?: string[];
  contradictions?: string[];
  artifact_refs?: string[];
  usage?: Partial<Usage> & { usage_source?: string };
  timestamp?: string;
  type?: string;
  message_type?: string;
  simulated?: boolean;
  external?: boolean;
  raw_content?: string;
}
export interface Approval {
  edge_id: string;
  source: string;
  target: string;
  mode: string;
  status: string;
}
export interface NodeState {
  status: string;
  output?: string;
  message_id?: string;
  error?: string;
}
export interface Run extends Entity {
  room_id: string;
  workflow_id: string;
  objective: string;
  status: string;
  policy: Policy;
  workflow: Workflow;
  agents: Record<string, Agent> | Agent[];
  node_states: Record<string, NodeState>;
  messages: Message[];
  approvals: Approval[];
  judge_packet: Record<string, unknown> | null;
  verdict: Record<string, unknown> | null;
  usage: Usage;
  revision_round: number;
  error?: string;
}
export interface Knowledge extends Entity {
  title: string;
  room_id: string;
  content: string;
  source_url: string;
  verification: "unverified" | "accessed" | "verified";
  tags: string[];
}
export interface Hypothesis extends Entity {
  room_id: string;
  title: string;
  mechanism: string;
  predictions: string;
  falsification: string;
  status: string;
  evidence: unknown[];
}
export interface State {
  rooms: Room[];
  agents: Agent[];
  providers: Provider[];
  workflows: Workflow[];
  runs: Run[];
  settings: Policy;
  knowledge: Knowledge[];
  hypotheses: Hypothesis[];
  templates: unknown;
}
export const defaultPolicy: Policy = {
  mode: "free",
  local_only: true,
  allow_external: false,
  max_tokens: 64000,
  spending_limit: 0,
  max_revision_rounds: 2,
};
export const emptyUsage: Usage = {
  input_tokens: 0,
  output_tokens: 0,
  judge_input_tokens: 0,
  judge_output_tokens: 0,
  cached_tokens: 0,
  cost: 0,
  estimated: false,
};
