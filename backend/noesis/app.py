"""Same-origin local API and frontend host. No unrestricted tool execution."""
from __future__ import annotations

import asyncio
import json
import os
from contextlib import asynccontextmanager
from pathlib import Path
from urllib.parse import urlsplit

from fastapi import FastAPI, Request, HTTPException, Body
from fastapi.responses import JSONResponse, StreamingResponse, FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import ValidationError

from . import __version__
from .credentials import SecretStore, CredentialError
from .engine import Engine
from .models import ENTITY_MODELS, Settings, Policy, RunCreate, Approval, External, Revision
from .providers import ProviderClient, validate_policy, is_local, provider_presets, validate_config
from .seed import seed, templates
from .store import Store

ROOT = Path(__file__).resolve().parents[2]


def create_app(data_dir: str | Path | None = None, *, testing: bool = False, provider_client=None, secrets=None):
    folder = Path(data_dir or os.environ.get("NOESIS_DATA_DIR",ROOT / "data")).resolve()
    store = Store(folder / "noesis.sqlite3")
    seed(store)
    store.recover()
    secret_store = secrets or SecretStore()
    providers = provider_client or ProviderClient(secret_store)
    engine = Engine(store, providers)

    @asynccontextmanager
    async def lifespan(app):
        yield
        pending = [task for task in engine.tasks.values() if not task.done()]
        for task in pending:
            task.cancel()
        if pending:
            await asyncio.gather(*pending, return_exceptions=True)
        store.recover()
        if hasattr(providers,"aclose"):
            await providers.aclose()
        store.close()

    app = FastAPI(title="NOESIS",version=__version__,lifespan=lifespan,docs_url="/api/docs",openapi_url="/api/openapi.json")
    app.state.store, app.state.engine, app.state.secrets = store, engine, secret_store

    @app.middleware("http")
    async def local_guard(request, call_next):
        host = request.headers.get("host","")
        hostname = urlsplit("//"+host).hostname
        allowed = {"localhost","127.0.0.1","::1"}
        if testing:
            allowed.add("testserver")
        if hostname not in allowed:
            return JSONResponse({"detail":"Only local hosts are permitted"},status_code=403)
        origin = request.headers.get("origin")
        if origin and (urlsplit(origin).scheme not in ("http","https") or urlsplit(origin).netloc != host):
            return JSONResponse({"detail":"Cross-origin access is blocked"},status_code=403)
        if request.headers.get("sec-fetch-site") == "cross-site":
            return JSONResponse({"detail":"Cross-site access is blocked"},status_code=403)
        if request.url.path.startswith("/api/") and request.method in ("POST","PUT","PATCH"):
            if request.headers.get("content-length","0").isdigit() and int(request.headers.get("content-length","0")) > 2_000_000:
                return JSONResponse({"detail":"Request exceeds 2 MB limit"},status_code=413)
            bounded_body = bytearray()
            async for chunk in request.stream():
                bounded_body.extend(chunk)
                if len(bounded_body) > 2_000_000:
                    return JSONResponse({"detail":"Request exceeds 2 MB limit"},status_code=413)
            request._body = bytes(bounded_body)
            if request.headers.get("content-length","0") != "0" and "application/json" not in request.headers.get("content-type",""):
                return JSONResponse({"detail":"JSON content type required"},status_code=415)
        response = await call_next(request)
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Referrer-Policy"] = "no-referrer"
        response.headers["Content-Security-Policy"] = "default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; connect-src 'self'; font-src 'self'; object-src 'none'; base-uri 'none'; frame-ancestors 'none'"
        if request.url.path.startswith("/api/"):
            response.headers["Cache-Control"] = "no-store"
        return response

    @app.exception_handler(KeyError)
    async def missing(request, exc):
        return JSONResponse({"detail":"Requested record was not found"},status_code=404)

    @app.exception_handler(ValueError)
    async def invalid(request, exc):
        return JSONResponse({"detail":str(exc)},status_code=400)

    @app.exception_handler(CredentialError)
    async def credential_error(request, exc):
        return JSONResponse({"detail":"OS credential store unavailable. Check Windows Credential Manager before saving or using secrets."},status_code=400)

    def public_provider(item):
        value = {k:v for k,v in item.items() if k not in ("api_key","secret_headers")}
        try:
            value["has_api_key"] = secret_store.has(item["id"]) if item.get("protocol") != "demo" else False
        except CredentialError:
            value["has_api_key"] = False
            value["credential_store_error"] = True
        return value

    def settings():
        return store.get("settings","global")

    def effective_policy(policy):
        config = policy.model_dump() if hasattr(policy,"model_dump") else dict(policy)
        if settings().get("local_only",True):
            config["local_only"] = True
        return config

    def check_references(kind, data):
        if kind == "agents":
            store.get("providers",data["provider_id"])
        if kind in ("workflows","knowledge","hypotheses"):
            store.get("rooms",data["room_id"])
        if kind == "providers" and data.get("fallback_provider_id"):
            if data["fallback_provider_id"] == data.get("id"):
                raise ValueError("A provider cannot fall back to itself")
            store.get("providers",data["fallback_provider_id"])
        if kind == "workflows":
            for node in data["nodes"]:
                store.get("agents",node["agent_id"])

    @app.get("/api/health")
    async def health():
        return {"status":"ok","version":__version__,"database":"ready","local_only":settings()["local_only"],"demo":True}

    @app.get("/api/state")
    async def state():
        return {**{kind:store.list(kind) for kind in ("rooms","agents","workflows","runs","knowledge","hypotheses")},"providers":[public_provider(x) for x in store.list("providers")],"settings":settings(),"templates":{**templates(),"providers":provider_presets()}}

    @app.get("/api/settings")
    async def get_settings():
        return settings()

    @app.put("/api/settings")
    async def update_settings(data: Settings):
        value = store.save("settings",{**data.model_dump(exclude_none=True),"id":"global"})
        store.event("system","settings_changed",{"local_only":value["local_only"],"mode":value["mode"]})
        return value

    @app.post("/api/backup")
    async def backup():
        return {"path":str(store.backup())}

    @app.get("/api/export")
    async def export():
        return {"format":"noesis-project-v1","version":__version__,**{kind:store.list(kind) for kind in ENTITY_MODELS},"runs":store.list("runs"),"settings":settings()}

    @app.get("/api/knowledge/search")
    async def search(q: str = "", room_id: str | None = None):
        if not room_id:
            raise HTTPException(400,"Select a room to search its isolated knowledge")
        store.get("rooms",room_id)
        terms = q.casefold().split()
        return [item for item in store.list("knowledge") if item["room_id"] == room_id and all(term in (item["title"]+" "+item["content"]).casefold() for term in terms)]

    @app.post("/api/providers/{id}/test")
    async def test_provider(id: str, data: dict = Body(default={})):
        config = store.get("providers",id)
        validate_policy(config,settings()["mode"],settings()["local_only"])
        if not is_local(config) and not data.get("allow_external",False):
            raise ValueError("Testing this provider queries its model catalog externally. Explicit consent is required.")
        return await providers.test(config)

    @app.post("/api/providers/{id}/models")
    async def models(id: str, data: dict = Body(default={})):
        config = store.get("providers",id)
        if settings()["local_only"] and not is_local(config):
            raise ValueError("Local-only privacy mode blocks remote model discovery")
        if not is_local(config) and not data.get("allow_external",False):
            raise ValueError("External model discovery requires explicit consent")
        return {"models":await providers.discover(config)}

    @app.delete("/api/providers/{id}/key")
    async def clear_key(id: str):
        store.get("providers",id)
        secret_store.delete(id)
        return {"ok":True}

    @app.post("/api/workflows/{id}/validate")
    async def validate(id: str):
        errors = engine.validate(store.get("workflows",id))
        return {"valid":not errors,"errors":errors}

    @app.post("/api/workflows/{id}/estimate")
    async def estimate(id: str, data: dict = Body(default={})):
        policy = Policy.model_validate(data.get("policy",{}))
        return engine.estimate(store.get("workflows",id),str(data.get("objective","")),effective_policy(policy))

    @app.post("/api/runs",status_code=202)
    async def start_run(data: RunCreate):
        workflow = store.get("workflows",data.workflow_id)
        if data.room_id and data.room_id != workflow["room_id"]:
            raise ValueError("Run room must match workflow room; cross-room transfer is not implicit")
        return await engine.start(data.workflow_id,data.objective,effective_policy(data.policy),data.room_id)

    @app.get("/api/runs/{id}")
    async def get_run(id: str):
        return store.get("runs",id)

    @app.post("/api/runs/{id}/cancel")
    async def cancel(id: str):
        return await engine.cancel(id)

    @app.post("/api/runs/{id}/resume")
    async def resume(id: str):
        return await engine.resume(id)

    @app.post("/api/runs/{id}/approve")
    async def approve(id: str, data: Approval):
        return await engine.approve(id,data.edge_id,data.content,data.reject)

    @app.post("/api/runs/{id}/external")
    async def external(id: str, data: External):
        return await engine.inject(id,data.node_id,data.content)

    @app.post("/api/runs/{id}/revise")
    async def revise(id: str, data: Revision):
        return await engine.revise(id,data.node_id,data.instructions)

    @app.get("/api/runs/{id}/events")
    async def events(id: str, request: Request, after: int = 0):
        store.get("runs",id)
        async def stream():
            cursor = max(after,0)
            previous = ""
            while not await request.is_disconnected():
                for item in store.events(id,cursor):
                    cursor = item["id"]
                    yield f"id: {cursor}\nevent: log\ndata: {json.dumps(item)}\n\n"
                run = store.get("runs",id)
                serialized = json.dumps(run)
                if serialized != previous:
                    yield f"event: update\ndata: {serialized}\n\n"
                    previous = serialized
                if run["status"] in ("completed","failed","cancelled","interrupted","waiting"):
                    return
                await asyncio.sleep(0.25)
        return StreamingResponse(stream(),media_type="text/event-stream",headers={"X-Accel-Buffering":"no","Cache-Control":"no-cache"})

    @app.get("/api/runs/{id}/export")
    async def export_run(id: str):
        run = store.get("runs",id)
        history = []
        cursor = 0
        while True:
            batch = store.events(id,cursor)
            history.extend(batch)
            if len(batch) < 5000:
                break
            cursor = batch[-1]["id"]
        return {"run":run,"events":history}

    @app.get("/api/{kind}/{id}/versions")
    async def versions(kind: str, id: str):
        if kind not in ENTITY_MODELS:
            raise HTTPException(404,"Unknown collection")
        return store.versions(kind,id)

    @app.get("/api/{kind}")
    async def list_entities(kind: str):
        if kind not in ENTITY_MODELS:
            raise HTTPException(404,"Unknown collection")
        values = store.list(kind)
        return [public_provider(x) for x in values] if kind=="providers" else values

    async def save_entity(kind: str, data: dict, id: str | None = None):
        if kind not in ENTITY_MODELS:
            raise HTTPException(404,"Unknown collection")
        if id:
            store.get(kind,id)
            data["id"] = id
        elif data.get("id"):
            if any(x["id"] == data["id"] for x in store.list(kind)):
                raise HTTPException(409,"This identifier already exists; use update instead")
        try:
            value = ENTITY_MODELS[kind].model_validate(data).model_dump(exclude_none=True)
        except ValidationError as exc:
            # Do not echo submitted secret values in validation errors.
            issues = [".".join(map(str,e["loc"]))+": "+e["msg"] for e in exc.errors()]
            raise HTTPException(422,"; ".join(issues))
        if kind == "providers":
            import uuid
            value["id"] = value.get("id") or uuid.uuid4().hex
            api_key = value.pop("api_key",None)
            headers = value.pop("secret_headers",None)
            value.pop("has_api_key",None)
            validate_config(value)
            for name in value.get("custom_headers",{}):
                if any(part in name.lower() for part in ("authorization","cookie","token","key","secret")):
                    raise ValueError("Sensitive headers must use secret_headers and OS credential storage")
            check_references(kind,value)
            if api_key or headers is not None:
                secret_store.set(value["id"],api_key=api_key or None,secret_headers=headers)
        else:
            check_references(kind,value)
        saved = store.save(kind,value)
        store.event("system","configuration_saved",{"kind":kind,"id":saved["id"],"version":saved["version"]})
        return public_provider(saved) if kind=="providers" else saved

    @app.post("/api/{kind}",status_code=201)
    async def create_entity(kind: str, data: dict):
        return await save_entity(kind,data)

    @app.put("/api/{kind}/{id}")
    async def update_entity(kind: str, id: str, data: dict):
        return await save_entity(kind,data,id)

    @app.delete("/api/{kind}/{id}")
    async def delete_entity(kind: str, id: str):
        if kind not in ENTITY_MODELS:
            raise HTTPException(404,"Unknown collection")
        if kind == "providers" and any(x["provider_id"]==id for x in store.list("agents")):
            raise HTTPException(409,"Reassign agents before deleting their provider")
        if kind == "providers" and any(x.get("fallback_provider_id")==id for x in store.list("providers")):
            raise HTTPException(409,"Remove fallback references before deleting this provider")
        if kind == "agents" and any(n["agent_id"]==id for w in store.list("workflows") for n in w["nodes"]):
            raise HTTPException(409,"Remove this agent from saved workflows first")
        if kind == "rooms" and any(x.get("room_id")==id for k in ("workflows","runs","knowledge","hypotheses") for x in store.list(k)):
            raise HTTPException(409,"This room has research records; export and remove its dependent records first")
        if kind == "providers":
            secret_store.delete(id)
        store.delete(kind,id)
        store.event("system","configuration_deleted",{"kind":kind,"id":id})
        return {"ok":True}

    dist = ROOT / "frontend" / "dist"
    if (dist / "assets").is_dir():
        app.mount("/assets",StaticFiles(directory=dist / "assets"),name="assets")

    @app.get("/{path:path}")
    async def frontend(path: str):
        if path.startswith("api/"):
            raise HTTPException(404,"Unknown API route")
        if (dist / "index.html").is_file():
            return FileResponse(dist / "index.html")
        return JSONResponse({"detail":"Frontend build missing. Run npm ci and npm run build in frontend, or use a complete NOESIS distribution."},status_code=503)

    return app
