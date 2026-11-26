"""Validated configuration, kept independent of provider protocol implementations."""
from __future__ import annotations

from typing import Literal
from urllib.parse import urlsplit
from pydantic import BaseModel, ConfigDict, Field, field_validator


class Entity(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True, allow_inf_nan=False)
    id: str | None = Field(default=None, max_length=100)
    version: int | None = None
    created_at: str | None = None
    updated_at: str | None = None


class Capabilities(BaseModel):
    model_config = ConfigDict(extra="forbid")
    streaming: bool = True
    structured_output: bool = False
    tools: bool = False
    multimodal: bool = False
    temperature: bool = False
    reasoning: bool = False
    stream_usage: bool = False


class Provider(Entity):
    name: str = Field(min_length=1, max_length=100)
    protocol: Literal["demo","openai","gemini","anthropic"] = "demo"
    base_url: str = Field(default="", max_length=2048)
    model: str = Field(default="noesis-demo", min_length=1, max_length=250)
    context_window: int = Field(default=32768, ge=256, le=10000000)
    max_output_tokens: int = Field(default=2048, ge=16, le=131072)
    temperature: float = Field(default=0.3, ge=0, le=2)
    timeout: float = Field(default=90, ge=1, le=600)
    requests_per_minute: int = Field(default=60, ge=1, le=10000)
    max_attempts: int = Field(default=3, ge=1, le=3)
    output_token_parameter: Literal["max_tokens","max_completion_tokens"] = "max_tokens"
    input_price: float | None = Field(default=None, ge=0, le=10000)
    output_price: float | None = Field(default=None, ge=0, le=10000)
    free_eligible: bool = False
    capabilities: Capabilities = Field(default_factory=Capabilities)
    reasoning: dict = Field(default_factory=dict)
    custom_headers: dict[str,str] = Field(default_factory=dict)
    fallback_provider_id: str | None = None
    api_key: str | None = Field(default=None, max_length=10000)
    secret_headers: dict[str,str] | None = None
    has_api_key: bool | None = None

    @field_validator("base_url")
    @classmethod
    def validate_url(cls, value):
        if not value:
            return value
        parsed = urlsplit(value)
        if parsed.scheme not in ("http","https") or not parsed.hostname or parsed.username or parsed.password or parsed.query or parsed.fragment:
            raise ValueError("Use an HTTP(S) base URL without credentials, query parameters or fragments")
        if parsed.scheme == "http" and parsed.hostname not in ("127.0.0.1","localhost","::1"):
            raise ValueError("Remote endpoints require HTTPS")
        return value.rstrip("/")


class Agent(Entity):
    name: str = Field(min_length=1, max_length=100)
    avatar: str = Field(default="N", max_length=20)
    role: Literal["researcher","reviewer","synthesis","judge"] = "researcher"
    department: str = Field(default="Research", max_length=100)
    provider_id: str = Field(min_length=1, max_length=100)
    model: str = Field(default="", max_length=250)
    instructions: str = Field(default="", max_length=16000)
    specialization: str = Field(default="", max_length=2000)
    methodology: str = Field(default="", max_length=2000)
    level: int = Field(default=0, ge=0, le=100)
    input_token_budget: int = Field(default=12000, ge=256, le=10000000)
    output_token_budget: int = Field(default=2048, ge=16, le=131072)
    spending_limit: float = Field(default=0, ge=0, le=10000)
    max_rounds: int = Field(default=3, ge=1, le=100)
    permissions: list[str] = Field(default_factory=list, max_length=50)
    memory_enabled: bool = False
    independent: bool = True
    rubric: dict[str,str] = Field(default_factory=dict)


class Room(Entity):
    name: str = Field(min_length=1, max_length=120)
    template: str = Field(default="Research Laboratory", max_length=100)
    objective: str = Field(default="", max_length=10000)
    description: str = Field(default="", max_length=2000)


class Position(BaseModel):
    x: float = Field(default=0, ge=-100000, le=100000)
    y: float = Field(default=0, ge=-100000, le=100000)


class Node(BaseModel):
    model_config = ConfigDict(extra="forbid")
    id: str = Field(min_length=1, max_length=100)
    agent_id: str = Field(min_length=1, max_length=100)
    position: Position = Field(default_factory=Position)
    external: bool = False


class Edge(BaseModel):
    model_config = ConfigDict(extra="forbid")
    id: str = Field(min_length=1, max_length=100)
    source: str = Field(min_length=1, max_length=100)
    target: str = Field(min_length=1, max_length=100)
    mode: Literal["auto","manual","approval"] = "auto"
    context: Literal["summary","full","reference"] = "summary"


class Workflow(Entity):
    name: str = Field(min_length=1, max_length=120)
    room_id: str = Field(min_length=1, max_length=100)
    nodes: list[Node] = Field(default_factory=list, max_length=200)
    edges: list[Edge] = Field(default_factory=list, max_length=2000)
    max_revision_rounds: int = Field(default=2, ge=0, le=20)


class Policy(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)
    mode: Literal["free","economy","hybrid","quality"] = "free"
    local_only: bool = True
    allow_external: bool = False
    max_tokens: int = Field(default=64000, ge=128, le=10000000)
    spending_limit: float = Field(default=0, ge=0, le=10000)
    max_revision_rounds: int = Field(default=2, ge=0, le=20)


class Settings(Policy):
    theme: Literal["dark","light"] = "dark"
    id: str | None = None
    version: int | None = None
    created_at: str | None = None
    updated_at: str | None = None


class Knowledge(Entity):
    room_id: str = Field(min_length=1, max_length=100)
    title: str = Field(min_length=1, max_length=200)
    content: str = Field(default="", max_length=200000)
    source_url: str = Field(default="", max_length=2048)
    verification: Literal["unverified","accessed","verified"] = "unverified"
    tags: list[str] = Field(default_factory=list, max_length=50)


class Hypothesis(Entity):
    room_id: str = Field(min_length=1, max_length=100)
    title: str = Field(min_length=1, max_length=200)
    mechanism: str = Field(default="", max_length=10000)
    predictions: str = Field(default="", max_length=10000)
    falsification: str = Field(default="", max_length=10000)
    status: Literal["Proposed","Under investigation","Experimentally supported","Inconclusive","Rejected","Archived"] = "Proposed"
    evidence: list[dict] = Field(default_factory=list, max_length=100)


class RunCreate(BaseModel):
    workflow_id: str
    room_id: str | None = None
    objective: str = Field(min_length=1, max_length=10000)
    policy: Policy = Field(default_factory=Policy)


class Approval(BaseModel):
    edge_id: str
    content: str | None = Field(default=None, max_length=100000)
    reject: bool = False


class External(BaseModel):
    node_id: str
    content: str = Field(min_length=1, max_length=100000)


class Revision(BaseModel):
    node_id: str
    instructions: str = Field(min_length=1, max_length=16000)


ENTITY_MODELS = {"providers":Provider,"agents":Agent,"rooms":Room,"workflows":Workflow,"knowledge":Knowledge,"hypotheses":Hypothesis}
