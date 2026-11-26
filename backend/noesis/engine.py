"""Deterministic DAG orchestration, persisted checkpoints and conservative budgets."""
from __future__ import annotations

import asyncio
from copy import deepcopy
from datetime import datetime, timezone
import json
import math
import uuid

from .context import judge_packet, parse_response, parse_verdict, prompt, token_upper_bound, transfer
from .providers import is_local, validate_policy


DEFAULT_POLICY = {"mode": "free", "local_only": True, "allow_external": False, "max_tokens": 64000, "spending_limit": 0.0, "max_revision_rounds": 2}


def now() -> str:
    return datetime.now(timezone.utc).isoformat()


def usage() -> dict:
    return {"input_tokens": 0, "output_tokens": 0, "judge_input_tokens": 0, "judge_output_tokens": 0, "cached_tokens": 0, "cost": 0.0, "estimated": False}


class Engine:
    def __init__(self, store, providers):
        self.store = store
        self.providers = providers
        self.tasks: dict[str, asyncio.Task] = {}
        self._cancel: dict[str, asyncio.Event] = {}
        self._locks: dict[str, asyncio.Lock] = {}
        self._live: dict[str, dict] = {}

    def get(self, run_id: str) -> dict:
        return self.store.get("runs", run_id)

    def validate(self, workflow: dict) -> list[str]:
        errors: list[str] = []
        nodes = workflow.get("nodes", [])
        edges = workflow.get("edges", [])
        if not nodes:
            return ["Add at least one agent node."]
        if not isinstance(nodes, list) or not isinstance(edges, list):
            return ["Nodes and edges must be lists."]
        ids = [n.get("id") for n in nodes if isinstance(n, dict)]
        if len(ids) != len(nodes) or any(not i for i in ids) or len(ids) != len(set(ids)):
            return ["Every node must have a unique nonempty ID."]
        adjacency = {i: [] for i in ids}
        indegree = {i: 0 for i in ids}
        edge_ids = set()
        pairs = set()
        for edge in edges:
            if not isinstance(edge, dict):
                errors.append("Every edge must be an object.")
                continue
            key = edge.get("id")
            if not key or key in edge_ids:
                errors.append("Every connection must have a unique nonempty ID.")
            edge_ids.add(key)
            source, target = edge.get("source"), edge.get("target")
            if source not in adjacency or target not in adjacency:
                errors.append("A connection refers to a missing node.")
                continue
            if (source, target) in pairs:
                errors.append("Duplicate connections between the same nodes are not supported.")
            pairs.add((source, target))
            adjacency[source].append(target)
            indegree[target] += 1
            if edge.get("mode", "auto") not in {"auto", "manual", "approval"}:
                errors.append("Connection mode must be auto, manual or approval.")
            if edge.get("context", "summary") not in {"summary", "full", "reference"}:
                errors.append("Connection context must be summary, full or reference.")
        queue = [n for n in ids if indegree[n] == 0]
        count = 0
        while queue:
            current = queue.pop(0)
            count += 1
            for target in adjacency[current]:
                indegree[target] -= 1
                if indegree[target] == 0:
                    queue.append(target)
        if count != len(ids):
            errors.append("Cycles are not allowed. Use bounded targeted revisions after a run.")
        for node in nodes:
            try:
                agent = self.store.get("agents", node.get("agent_id", ""))
                self.store.get("providers", agent.get("provider_id", ""))
            except KeyError:
                errors.append(f"Node {node['id']} needs an existing agent and provider.")
        return list(dict.fromkeys(errors))

    @staticmethod
    def _policy(policy: dict | None) -> dict:
        result = {**DEFAULT_POLICY, **(policy or {})}
        if result["mode"] not in {"free", "economy", "hybrid", "quality"}:
            raise ValueError("Unknown execution profile.")
        for field in ("max_tokens", "max_revision_rounds"):
            value = result[field]
            if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value) or int(value) != value or value < (1 if field == "max_tokens" else 0):
                raise ValueError(f"{field} must be a valid nonnegative integer.")
            result[field] = int(value)
        limit = result["spending_limit"]
        if isinstance(limit, bool) or not isinstance(limit, (int, float)) or not math.isfinite(limit) or limit < 0:
            raise ValueError("Spending limit must be finite and nonnegative.")
        return result

    @staticmethod
    def _rates(config: dict) -> tuple[float, float]:
        if config.get("protocol") == "demo":
            return 0.0, 0.0
        rates = []
        for field in ("input_price", "output_price"):
            value = config.get(field)
            if value is None and is_local(config):
                value = 0.0
            if value is None or isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value) or value < 0:
                raise ValueError("External calls require known, nonnegative input and output prices for spending enforcement.")
            rates.append(float(value) / 1_000_000)
        return rates[0], rates[1]

    def estimate(self, workflow: dict, objective: str, policy: dict) -> dict:
        policy = self._policy(policy)
        errors = self.validate(workflow)
        if errors:
            raise ValueError(" ".join(errors))
        minimum = maximum = 0.0
        max_tokens = 0
        unknown = []
        details = []
        for node in workflow["nodes"]:
            agent = self.store.get("agents", node["agent_id"])
            config = self.store.get("providers", agent["provider_id"])
            if node.get("external", False):
                details.append({"node_id": node["id"], "provider_id": config["id"], "input_upper_estimate": 0, "max_output_tokens": 0, "min_cost": 0.0, "max_cost": 0.0, "external": False, "external_response": True})
                continue
            incoming = sum(e["target"] == node["id"] for e in workflow.get("edges", []))
            input_bound = min(int(config.get("context_window", 8192)), token_upper_bound(prompt(agent, objective, [])) + incoming * 2200)
            output_bound = min(int(config.get("max_output_tokens", 1024)), int(agent.get("output_token_budget", 4096)))
            max_tokens += input_bound + output_bound
            low = high = None
            try:
                ip, op = self._rates(config)
                low = input_bound / 4 * ip + min(128, output_bound) * op
                high = input_bound * ip + output_bound * op
                minimum += low
                maximum += high
            except ValueError:
                unknown.append(config["id"])
            details.append({"node_id": node["id"], "provider_id": config["id"], "input_upper_estimate": input_bound, "max_output_tokens": output_bound, "min_cost": low, "max_cost": high, "external": not is_local(config)})
        return {"min_cost": minimum if not unknown else None, "max_cost": maximum if not unknown else None, "max_tokens_estimate": max_tokens, "unknown_pricing": list(dict.fromkeys(unknown)), "nodes": details, "policy": policy, "note": "Planning estimate only. Every actual request reserves a byte-based input bound and its maximum output; revisions and fallback attempts may add usage."}

    async def start(self, workflow_id: str, objective: str, policy: dict, room_id: str | None = None) -> dict:
        workflow = self.store.get("workflows", workflow_id)
        errors = self.validate(workflow)
        if errors:
            raise ValueError(" ".join(errors))
        if not isinstance(objective, str) or not objective.strip():
            raise ValueError("A research objective is required.")
        if room_id and workflow.get("room_id") and room_id != workflow["room_id"]:
            raise ValueError("The workflow belongs to another room. Duplicate it into the target room first.")
        agents, providers = {}, {}
        for node in workflow["nodes"]:
            agent = self.store.get("agents", node["agent_id"])
            agents[agent["id"]] = agent
            config = self.store.get("providers", agent["provider_id"])
            providers[config["id"]] = config
            fallback_id = config.get("fallback_provider_id")
            if fallback_id:
                providers[fallback_id] = self.store.get("providers", fallback_id)
        run = {
            "id": str(uuid.uuid4()), "room_id": room_id or workflow.get("room_id"), "workflow_id": workflow_id,
            "objective": objective.strip(), "status": "running", "policy": self._policy(policy),
            "workflow": workflow, "agents": agents, "providers": providers,
            "node_states": {n["id"]: {"status": "pending", "output": "", "message_id": None, "attempts": 0} for n in workflow["nodes"]},
            "messages": [], "approvals": [], "judge_packet": None, "verdict": None,
            "usage": usage(), "agent_usage": {}, "reservations": {}, "revision_round": 0, "revision_instructions": {},
        }
        run = self.store.save("runs", run)
        self.store.event(run["id"], "run_started", {"workflow_id": workflow_id, "policy": run["policy"]})
        self._schedule(run)
        return deepcopy(run)

    def _save(self, run: dict) -> None:
        saved = self.store.save("runs", run)
        run["updated_at"] = saved["updated_at"]
        run["version"] = saved["version"]

    def _schedule(self, run: dict) -> None:
        run_id = run["id"]
        if run_id in self.tasks and not self.tasks[run_id].done():
            raise ValueError("This run is already executing.")
        self._cancel[run_id] = asyncio.Event()
        self._locks.setdefault(run_id, asyncio.Lock())
        self._live[run_id] = run
        self.tasks[run_id] = asyncio.create_task(self._execute(run), name=f"noesis-{run_id}")

    def _active(self, run_id: str) -> bool:
        return run_id in self.tasks and not self.tasks[run_id].done()

    def _require_idle(self, run_id: str) -> dict:
        if self._active(run_id):
            raise ValueError("Wait for the current calls to finish or cancel the run first.")
        return self.store.get("runs", run_id)

    def _approval(self, run: dict, edge: dict) -> dict:
        for item in run["approvals"]:
            if item["edge_id"] == edge["id"]:
                return item
        item = {"edge_id": edge["id"], "source": edge["source"], "target": edge["target"], "mode": edge.get("mode", "auto"), "status": "pending"}
        run["approvals"].append(item)
        self.store.event(run["id"], "approval_requested", item)
        return item

    async def _execute(self, run: dict) -> None:
        try:
            while True:
                if self._cancel[run["id"]].is_set():
                    raise asyncio.CancelledError
                ready = []
                nodes = run["workflow"]["nodes"]
                states = run["node_states"]
                for node in nodes:
                    state = states[node["id"]]
                    if state["status"] not in {"pending", "waiting"}:
                        continue
                    incoming = [e for e in run["workflow"].get("edges", []) if e["target"] == node["id"]]
                    if any(states[e["source"]]["status"] in {"failed", "skipped", "cancelled"} for e in incoming):
                        state.update(status="skipped", error="An upstream node failed, was cancelled or its transfer was rejected.")
                        continue
                    if not all(states[e["source"]]["status"] == "completed" for e in incoming):
                        continue
                    decisions = [self._approval(run, e) for e in incoming if e.get("mode", "auto") != "auto"]
                    if any(d["status"] == "rejected" for d in decisions):
                        state.update(status="skipped", error="The director rejected an incoming transfer.")
                    elif any(d["status"] == "pending" for d in decisions) or node.get("external", False):
                        state["status"] = "waiting"
                    else:
                        ready.append(node)
                if not ready:
                    statuses = {s["status"] for s in states.values()}
                    if run.get("budget_anomaly"):
                        run["status"] = "failed"
                        run["error"] = run["budget_anomaly"]
                    elif "failed" in statuses:
                        run["status"] = "failed"
                    elif statuses <= {"completed", "skipped"}:
                        run["status"] = "completed"
                    else:
                        run["status"] = "waiting"
                    self._save(run)
                    self.store.event(run["id"], "run_" + run["status"], {"usage": run["usage"]})
                    return
                for node in ready:
                    states[node["id"]]["status"] = "running"
                self._save(run)
                await asyncio.gather(*(self._execute_node(run, node) for node in ready))
        except asyncio.CancelledError:
            explicit = self._cancel[run["id"]].is_set()
            run["status"] = "cancelled" if explicit else "interrupted"
            for state in run["node_states"].values():
                if state["status"] in {"pending", "waiting", "running"}:
                    state["status"] = "cancelled" if explicit else "interrupted"
            self._save(run)
            self.store.event(run["id"], "run_" + run["status"], {"usage": run["usage"], "note": "An in-flight remote request may still be billed; its reservation is retained as estimated usage."})
        except Exception:
            run["status"] = "failed"
            run["error"] = "Execution stopped unexpectedly. Completed outputs and checkpoints have been retained."
            self._save(run)
            self.store.event(run["id"], "run_failed", {"error": run["error"]})
        finally:
            self._live.pop(run["id"], None)

    def _contexts(self, run: dict, node: dict) -> list[dict]:
        messages = {m["id"]: m for m in run["messages"]}
        contexts = []
        for edge in run["workflow"].get("edges", []):
            if edge["target"] != node["id"]:
                continue
            message_id = run["node_states"][edge["source"]].get("message_id")
            if message_id not in messages:
                continue
            decision = next((a for a in run["approvals"] if a["edge_id"] == edge["id"]), {})
            contexts.append(transfer(messages[message_id], edge.get("context", "summary"), decision.get("content")))
        return contexts

    def _knowledge(self, run: dict) -> list[dict]:
        return [k for k in self.store.list("knowledge") if k.get("room_id") == run.get("room_id") and run.get("room_id")]

    def _memories(self, run: dict, agent: dict) -> list[dict]:
        if not agent.get("memory_enabled", False):
            return []
        words = {w.lower() for w in run["objective"].split() if len(w) > 3}
        ranked = []
        for entry in self._knowledge(run):
            haystack = (entry.get("title", "") + " " + entry.get("content", "")).lower()
            score = sum(word in haystack for word in words)
            if score:
                ranked.append((score, entry))
        ranked.sort(key=lambda item: (-item[0], item[1]["id"]))
        return [{"id": k["id"], "title": k.get("title", ""), "content": k.get("content", "")[:1000], "source_url": k.get("source_url"), "verification": k.get("verification", "unverified")} for _, k in ranked[:3]]

    def _check_provider(self, run: dict, config: dict, agent: dict) -> dict:
        effective = {**config, "model": agent.get("model") or config.get("model")}
        try:
            global_local_only = bool(self.store.get("settings", "global").get("local_only", True))
        except KeyError:
            global_local_only = False
        validate_policy(effective, run["policy"]["mode"], run["policy"]["local_only"] or global_local_only)
        if not is_local(effective) and not run["policy"].get("allow_external", False):
            raise ValueError("External data transmission requires explicit consent in the run policy.")
        if run["policy"]["mode"] == "free" and not is_local(effective) and agent.get("model") and agent["model"] != config.get("model"):
            # Free eligibility is registered for the configured model, not any
            # arbitrary model override that shares its endpoint or API key.
            raise ValueError("Free Mode requires a provider configuration registered for the agent's exact model.")
        self._rates(effective)
        return effective

    async def _reserve(self, run: dict, node: dict, agent: dict, config: dict, messages: list[dict]) -> tuple[int, dict]:
        async with self._locks[run["id"]]:
            agent_id = agent["id"]
            used = run["agent_usage"].setdefault(agent_id, usage())
            pending = list(run["reservations"].values())
            agent_pending = [v for v in pending if v["agent_id"] == agent_id]
            inp = token_upper_bound(messages)
            output_cap = min(int(config.get("max_output_tokens", 1024)), int(agent.get("output_token_budget", 4096)) - used["output_tokens"] - sum(v["output_tokens"] for v in agent_pending))
            remaining_tokens = run["policy"]["max_tokens"] - run["usage"]["input_tokens"] - run["usage"]["output_tokens"] - sum(v["input_tokens"] + v["output_tokens"] for v in pending)
            output_cap = min(output_cap, remaining_tokens - inp)
            if output_cap <= 0 or inp + used["input_tokens"] + sum(v["input_tokens"] for v in agent_pending) > int(agent.get("input_token_budget", 16000)):
                raise ValueError("Token budget cannot safely reserve this request. Increase the limit or shorten transferred context.")
            if inp + output_cap > int(config.get("context_window", 8192)):
                raise ValueError("The request exceeds the configured context window using the conservative byte estimate. Shorten the objective or transfer summaries.")
            ip, op = self._rates(config)
            cost = inp * ip + output_cap * op
            total_cost = run["usage"]["cost"] + sum(v["cost"] for v in pending) + cost
            agent_cost = used["cost"] + sum(v["cost"] for v in agent_pending) + cost
            if total_cost > run["policy"]["spending_limit"] + 1e-12:
                raise ValueError("The run spending limit cannot safely reserve this request.")
            if agent_cost > float(agent.get("spending_limit", 0.0)) + 1e-12:
                raise ValueError("The agent spending limit cannot safely reserve this request.")
            reservation = {"agent_id": agent_id, "node_id": node["id"], "input_tokens": inp, "output_tokens": output_cap, "cost": cost, "input_rate": ip, "output_rate": op, "judge": agent.get("role") == "judge", "provider_id": config["id"]}
            run["reservations"][node["id"]] = reservation
            self._save(run)
            return output_cap, reservation

    async def _settle(self, run: dict, node_id: str, result=None, *, uncertain: bool = False) -> dict:
        async with self._locks[run["id"]]:
            reservation = run["reservations"].pop(node_id, None)
            if reservation is None:
                return {"input_tokens": 0, "output_tokens": 0, "cost": 0.0, "usage_source": "external", "cached_tokens": 0}
            if result is None and not uncertain:
                self._save(run)
                return {}
            invalid_usage = False
            try:
                inp = result.input_tokens if result is not None else reservation["input_tokens"]
                out = result.output_tokens if result is not None else reservation["output_tokens"]
                cached = getattr(result, "cached_tokens", 0) if result is not None else 0
                if any(isinstance(value, bool) or not isinstance(value, int) or value < 0 for value in (inp, out, cached)) or cached > inp:
                    raise ValueError("invalid usage counts")
            except (ValueError, TypeError, OverflowError, AttributeError):
                inp, out, cached = reservation["input_tokens"], reservation["output_tokens"], 0
                invalid_usage = True
            source = getattr(result, "usage_source", "estimated") if result is not None else "estimated"
            if source not in {"provider", "estimated"}:
                invalid_usage = True
            if invalid_usage:
                source = "estimated"
                uncertain = True
            returned_input, returned_output = inp, out
            if result is not None and source != "provider" and not getattr(result, "simulated", False):
                # Estimates such as chars/4 must not release a hard reservation:
                # without reported usage the request might have used its cap.
                inp = max(inp, reservation["input_tokens"])
                out = max(out, reservation["output_tokens"])
            cost = inp * reservation["input_rate"] + out * reservation["output_rate"]
            latency = getattr(result, "latency_ms", 0) if result is not None else 0
            if not isinstance(latency, (int, float)) or not math.isfinite(latency) or latency < 0:
                latency = 0
            record = {"input_tokens": inp, "output_tokens": out, "cached_tokens": cached, "cost": cost, "usage_source": source, "provider_input_tokens": returned_input if source == "provider" else None, "provider_output_tokens": returned_output if source == "provider" else None, "conservative_reservation": result is not None and source != "provider" and not getattr(result, "simulated", False), "uncertain_billing": uncertain, "latency_ms": latency}
            for target in (run["usage"], run["agent_usage"][reservation["agent_id"]]):
                target["input_tokens"] += inp
                target["output_tokens"] += out
                target["cached_tokens"] += cached
                target["cost"] += cost
                target["estimated"] = target["estimated"] or source != "provider" or uncertain
                if reservation["judge"]:
                    target["judge_input_tokens"] += inp
                    target["judge_output_tokens"] += out
            if invalid_usage or inp > reservation["input_tokens"] or out > reservation["output_tokens"] or run["usage"]["input_tokens"] + run["usage"]["output_tokens"] > run["policy"]["max_tokens"] or run["usage"]["cost"] > run["policy"]["spending_limit"] + 1e-12:
                run["budget_anomaly"] = "Provider usage exceeded the reserved bound; further model calls are disabled. Inspect provider billing and model settings."
                self.store.event(run["id"], "budget_anomaly", {"node_id": node_id, "usage": record})
            self._save(run)
            return record

    async def _execute_node(self, run: dict, node: dict) -> None:
        state = run["node_states"][node["id"]]
        agent = run["agents"][node["agent_id"]]
        try:
            if run.get("budget_anomaly"):
                raise ValueError(run["budget_anomaly"])
            if state.get("attempts", 0) >= int(agent.get("max_rounds", 3)):
                raise ValueError("This agent's maximum execution rounds have been reached.")
            context = self._contexts(run, node)
            packet = judge_packet(run["objective"], context, self._knowledge(run)) if agent.get("role") == "judge" else None
            if packet is not None:
                run["judge_packet"] = packet
                self.store.event(run["id"], "judge_packet", {"node_id": node["id"], "packet": packet})
            messages = prompt(agent, run["objective"], context, packet=packet, revision=run.get("revision_instructions", {}).get(node["id"], ""), memories=self._memories(run, agent))
            config = run["providers"][agent["provider_id"]]
            candidates = [config]
            if config.get("fallback_provider_id"):
                candidates.append(run["providers"][config["fallback_provider_id"]])
            result = None
            record = {}
            for index, candidate in enumerate(candidates):
                # Overrides apply to the primary model. A configured fallback uses
                # its own explicit model and is still checked against run policy.
                effective = self._check_provider(run, candidate, agent if index == 0 else {**agent, "model": ""})
                if state.get("attempts", 0) >= int(agent.get("max_rounds", 3)):
                    raise ValueError("This agent's maximum execution rounds have been reached.")
                if index and self._rates(config) == (0.0, 0.0) and self._rates(candidate) != (0.0, 0.0):
                    raise ValueError("A free or local primary provider cannot silently fall back to a paid provider.")
                cap, _ = await self._reserve(run, node, agent, effective, messages)
                state["attempts"] = state.get("attempts", 0) + 1
                self.store.event(run["id"], "node_started" if index == 0 else "fallback_started", {"node_id": node["id"], "agent_id": agent["id"], "provider_id": effective["id"], "model": effective.get("model")})
                self._save(run)
                async def delta(value: str) -> None:
                    if self._cancel[run["id"]].is_set():
                        raise asyncio.CancelledError
                    state["stream"] = (state.get("stream", "") + value)[-64000:]
                    self.store.event(run["id"], "delta", {"node_id": node["id"], "text": value})
                try:
                    result = await self.providers.complete(effective, messages, model=effective.get("model"), max_output_tokens=cap, json_mode=bool(effective.get("capabilities", {}).get("structured_output", False)), on_delta=delta, cancel_event=self._cancel[run["id"]])
                    record = await self._settle(run, node["id"], result)
                    break
                except asyncio.CancelledError:
                    await self._settle(run, node["id"], uncertain=True)
                    raise
                except Exception as exc:
                    uncertain = bool(getattr(exc, "uncertain_billing", True))
                    await self._settle(run, node["id"], uncertain=uncertain)
                    if index + 1 == len(candidates) or uncertain or not getattr(exc, "retryable", False):
                        raise
            if result is None:
                raise ValueError("No provider result was produced.")
            response = parse_response(result.text)
            message = self._message(run, node, response, record, raw=result.text, external=False, simulated=bool(getattr(result, "simulated", False)))
            run["messages"].append(message)
            state.update(status="completed", output=response["content"], message_id=message["id"])
            state.pop("error", None)
            state.pop("stream", None)
            if agent.get("role") == "judge":
                run["verdict"] = {**parse_verdict(result.text), "simulated": bool(getattr(result, "simulated", False)), "message_id": message["id"]}
            self._save(run)
            self.store.event(run["id"], "node_completed", {"node_id": node["id"], "message_id": message["id"], "usage": record, "message": message})
        except asyncio.CancelledError:
            state["status"] = "cancelled" if self._cancel[run["id"]].is_set() else "interrupted"
            raise
        except Exception as exc:
            state["status"] = "failed"
            # ProviderError messages are sanitized by the provider boundary.
            # Never expose raw transport exceptions, request headers or bodies.
            state["error"] = str(exc) if isinstance(exc, ValueError) or getattr(exc, "safe", False) else "Provider request failed. Check connectivity, model configuration and credentials. No automatic repeat was made."
            state.pop("stream", None)
            self._save(run)
            self.store.event(run["id"], "node_failed", {"node_id": node["id"], "error": state["error"]})

    def _message(self, run: dict, node: dict, response: dict, record: dict, *, raw: str, external: bool, simulated: bool = False) -> dict:
        return {"id": str(uuid.uuid4()), "project_id": "local", "room_id": run.get("room_id"), "workflow_run_id": run["id"], "sender": node["agent_id"], "node_id": node["id"], "recipient": None, "message_type": "external_response" if external else "research_finding", "objective_ref": run["id"], "content": response["content"], "raw_content": raw, **{k: response.get(k, []) for k in ("evidence", "assumptions", "uncertainties", "contradictions", "artifact_refs")}, "requested_actions": [], "timestamp": now(), "version": 1, "revision_round": run["revision_round"], "usage": record, "external": external, "simulated": simulated}

    async def cancel(self, run_id: str) -> dict:
        if self._active(run_id):
            self._cancel[run_id].set()
            self.tasks[run_id].cancel()
            try:
                await self.tasks[run_id]
            except asyncio.CancelledError:
                pass
            run = self.store.get("runs", run_id)
            # A task cancelled before its first scheduled instruction never
            # enters its own exception handler.
            if run["status"] == "running":
                run["status"] = "cancelled"
                for state in run["node_states"].values():
                    if state["status"] in {"pending", "waiting", "running"}:
                        state["status"] = "cancelled"
                self._save(run)
            return run
        run = self.store.get("runs", run_id)
        if run["status"] not in {"completed", "cancelled"}:
            run["status"] = "cancelled"
            self._save(run)
            self.store.event(run_id, "run_cancelled", {})
        return run

    async def resume(self, run_id: str) -> dict:
        run = self._require_idle(run_id)
        if run["status"] == "completed":
            raise ValueError("This run has completed. Request a targeted revision to execute it again.")
        if run.get("budget_anomaly"):
            raise ValueError(run["budget_anomaly"])
        # Reservations surviving a process crash represent potentially billed
        # requests. Conservatively account for them before any explicit retry.
        self._locks.setdefault(run_id, asyncio.Lock())
        for node_id in list(run.get("reservations", {})):
            await self._settle(run, node_id, uncertain=True)
        for state in run["node_states"].values():
            if state["status"] in {"running", "interrupted", "failed", "cancelled", "skipped"}:
                state["status"] = "pending"
                state.pop("error", None)
                state.pop("stream", None)
        run["status"] = "running"
        self._save(run)
        self.store.event(run_id, "run_resumed", {"note": "Completed nodes are not repeated. Resuming an interrupted call may issue a new provider request."})
        self._schedule(run)
        return deepcopy(run)

    async def approve(self, run_id: str, edge_id: str, content: str | None = None, reject: bool = False) -> dict:
        run = self._require_idle(run_id)
        decision = next((a for a in run["approvals"] if a["edge_id"] == edge_id), None)
        if not decision or decision["status"] != "pending":
            raise ValueError("There is no pending approval for this connection.")
        if not reject and decision["mode"] == "manual" and content is None:
            raise ValueError("Manual forwarding requires explicit content. You may redact or replace the response.")
        if content is not None and (not isinstance(content, str) or len(content) > 100000):
            raise ValueError("Transferred content must be text of at most 100,000 characters.")
        decision.update(status="rejected" if reject else "approved", decided_at=now())
        if content is not None:
            decision["content"] = content
        self._save(run)
        self.store.event(run_id, "transfer_rejected" if reject else "transfer_approved", deepcopy(decision))
        return await self.resume(run_id)

    async def inject(self, run_id: str, node_id: str, content: str) -> dict:
        run = self._require_idle(run_id)
        node = next((n for n in run["workflow"]["nodes"] if n["id"] == node_id), None)
        if not node or run["node_states"][node_id]["status"] == "completed":
            raise ValueError("Choose a node without a completed response. Use a targeted revision for completed nodes.")
        if not isinstance(content, str) or not content.strip() or len(content) > 100000:
            raise ValueError("An external response must contain 1 to 100,000 characters.")
        response = parse_response(content)
        record = {"input_tokens": 0, "output_tokens": 0, "cached_tokens": 0, "cost": 0.0, "usage_source": "external", "note": "External model usage is not measured by NOESIS."}
        message = self._message(run, node, response, record, raw=content, external=True)
        run["messages"].append(message)
        run["node_states"][node_id].update(status="completed", output=response["content"], message_id=message["id"])
        run["node_states"][node_id].pop("error", None)
        if run["agents"][node["agent_id"]].get("role") == "judge":
            run["verdict"] = {**parse_verdict(content), "external": True, "message_id": message["id"]}
        run["status"] = "waiting"
        self._save(run)
        self.store.event(run_id, "external_response", {"node_id": node_id, "message_id": message["id"], "message": message})
        return await self.resume(run_id)

    async def revise(self, run_id: str, node_id: str, instructions: str) -> dict:
        run = self._require_idle(run_id)
        if node_id not in run["node_states"]:
            raise ValueError("Unknown revision target.")
        if not isinstance(instructions, str) or not instructions.strip() or len(instructions) > 10000:
            raise ValueError("Targeted revision instructions must contain 1 to 10,000 characters.")
        maximum = min(int(run["workflow"].get("max_revision_rounds", 2)), int(run["policy"]["max_revision_rounds"]))
        if run["revision_round"] >= maximum:
            raise ValueError("The maximum revision rounds have been reached.")
        reset = {node_id}
        while True:
            expanded = reset | {e["target"] for e in run["workflow"].get("edges", []) if e["source"] in reset}
            if expanded == reset:
                break
            reset = expanded
        for target in reset:
            state = run["node_states"][target]
            run["node_states"][target] = {"status": "pending", "output": "", "message_id": None, "attempts": state.get("attempts", 0)}
        run["approvals"] = [a for a in run["approvals"] if a["target"] not in reset and a["source"] not in reset]
        run["revision_round"] += 1
        run["revision_instructions"][node_id] = instructions.strip()
        run["verdict"] = None
        run["judge_packet"] = None
        run["status"] = "waiting"
        self._save(run)
        self.store.event(run_id, "revision_requested", {"node_id": node_id, "affected_nodes": sorted(reset), "instructions": instructions, "revision_round": run["revision_round"]})
        return await self.resume(run_id)
