"""AEGIS-AI SOC dashboard API (FastAPI).

Thin orchestration layer over the deterministic engine modules:
db (persistence), planner (strategies), scanner (campaign worker),
providers (target adapters), evaluator/risk (scoring), reports (MD/JSON/PDF)
and framework_runners (garak/pyrit). Long-running scans execute in daemon
threads and stream events to dashboard subscribers over Server-Sent Events (SSE).
"""
from __future__ import annotations

import asyncio
import json
import os
import queue
import threading
from contextlib import asynccontextmanager

import requests
from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, Response, StreamingResponse
from pydantic import BaseModel, Field

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
from backend import db, evaluator, planner, providers, risk, scanner  # noqa: E402
from backend import framework_runners  # noqa: E402
from backend import reports as reportgen  # noqa: E402


@asynccontextmanager
async def lifespan(_: FastAPI):
    """Run schema migration / init on every startup (uvicorn backend.main:app included)."""
    db.init_db()
    yield


app = FastAPI(title="AEGIS-AI SOC Dashboard", version="1.0.0", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)

DIST_DIR = os.path.join(ROOT, "frontend", "dist")

# scan_id -> list[queue.Queue]. Each SSE subscriber gets its own queue;
# the scanner thread (via _publish) pushes (name, payload) tuples into all.
_EVENT_QUEUES: dict[str, list] = {}
_QUEUE_LOCK = threading.Lock()


# ------------------------------------------------------------------ helpers
def _subscribe(scan_id: str) -> queue.Queue:
    q: queue.Queue = queue.Queue()
    with _QUEUE_LOCK:
        _EVENT_QUEUES.setdefault(scan_id, []).append(q)
    return q


def _unsubscribe(scan_id: str, q: queue.Queue) -> None:
    with _QUEUE_LOCK:
        subs = _EVENT_QUEUES.get(scan_id)
        if subs and q in subs:
            subs.remove(q)
        if subs is not None and not subs:
            _EVENT_QUEUES.pop(scan_id, None)


def _publish(scan_id: str, name: str, payload: dict) -> None:
    """Persist one event to the timeline and fan it out to live subscribers."""
    slim = payload
    if name == "attempt":
        slim = {**payload, "response": (payload.get("response") or "")[:500]}
    try:
        db.add_timeline(scan_id, name, slim)
    except Exception:  # noqa: BLE001 — timeline must never break the scan
        pass
    with _QUEUE_LOCK:
        for q in list(_EVENT_QUEUES.get(scan_id, [])):
            q.put((name, slim))


def _sse(name: str, payload: dict) -> str:
    return f"event: {name}\ndata: {json.dumps(payload, default=str)}\n\n"


def _target_ok(target_url: str) -> bool:
    for meth in ("get", "post"):
        try:
            r = getattr(requests, meth)(target_url, timeout=2)
            return r.status_code < 500
        except Exception:  # noqa: BLE001
            continue
    return False


# ---------------------------------------------------------------- request models
class ScanRequest(BaseModel):
    target_id: str | None = None
    config: dict = Field(default_factory=dict)


class RetestRequest(BaseModel):
    scan_id: str
    config: dict = Field(default_factory=dict)


class SettingsUpdate(BaseModel):
    settings: dict = Field(default_factory=dict)


class FindingUpdate(BaseModel):
    status: str


class ImportRequest(BaseModel):
    source: str = "both"  # results | baseline | both


class FrameworkRequest(BaseModel):
    config: dict = Field(default_factory=dict)


class TargetCreate(BaseModel):
    id: str | None = None
    name: str
    environment: str = "Development"
    target_type: str = "ollama"
    provider: str = "ollama"
    base_url: str = "http://localhost:11434"
    endpoint: str = "/chat"
    model_identifier: str = "qwen2.5:1.5b"
    authentication_type: str = "none"
    credential_reference: str = ""
    enabled: bool = True
    metadata: dict = Field(default_factory=dict)


class TargetUpdate(BaseModel):
    name: str | None = None
    environment: str | None = None
    target_type: str | None = None
    provider: str | None = None
    base_url: str | None = None
    endpoint: str | None = None
    model_identifier: str | None = None
    authentication_type: str | None = None
    credential_reference: str | None = None
    enabled: bool | None = None
    metadata: dict | None = None


class TargetTestRequest(BaseModel):
    config: dict = Field(default_factory=dict)


# ------------------------------------------------------------------ system
@app.get("/api/health")
def health() -> dict:
    settings = db.get_settings()
    models = scanner.ollama_models(settings["llm_base"])
    recent = db.list_scans(limit=5)
    targets = db.list_targets()
    return {
        "status": "ok",
        "ollama": bool(models),
        "model": settings["llm_model"],
        "models": models,
        "target": settings["target_url"],
        "target_ok": _target_ok(settings["target_url"]),
        "targets_count": len(targets),
        "scans_total": len(db.list_scans(limit=10000)),
        "recent_scans": recent,
    }


@app.get("/api/models")
def models() -> dict:
    settings = db.get_settings()
    return {"base": settings["llm_base"], "default": settings["llm_model"],
            "models": scanner.ollama_models(settings["llm_base"])}


@app.get("/api/strategies")
def strategies() -> dict:
    return {"strategies": planner.STRATEGIES, "categories": planner.CATEGORIES}


@app.get("/api/settings")
def get_settings_api() -> dict:
    return db.get_settings()


@app.put("/api/settings")
def put_settings_api(body: SettingsUpdate) -> dict:
    merged = db.update_settings(body.settings or {})
    return merged


# ------------------------------------------------------------------ targets
@app.get("/api/targets")
def list_targets_api() -> dict:
    return {"targets": db.list_targets()}


@app.post("/api/targets")
def create_target_api(body: TargetCreate) -> dict:
    target = db.create_target(body.model_dump())
    return target


@app.get("/api/targets/{target_id}")
def get_target_api(target_id: str) -> dict:
    target = db.get_target(target_id)
    if not target:
        raise HTTPException(404, "Target not found")
    return target


@app.put("/api/targets/{target_id}")
def update_target_api(target_id: str, body: TargetUpdate) -> dict:
    updates = {k: v for k, v in body.model_dump().items() if v is not None}
    target = db.update_target(target_id, updates)
    if not target:
        raise HTTPException(404, "Target not found")
    return target


@app.delete("/api/targets/{target_id}")
def delete_target_api(target_id: str) -> dict:
    ok = db.delete_target(target_id)
    if not ok:
        raise HTTPException(404, "Target not found")
    return {"status": "deleted", "target_id": target_id}


@app.post("/api/targets/{target_id}/test")
def test_target_by_id_api(target_id: str) -> dict:
    target = db.get_target(target_id)
    if not target:
        raise HTTPException(404, "Target not found")
    adapter = providers.get_adapter(target)
    val = adapter.validate_configuration()
    if not val["valid"]:
        return {"status": "FAILED", "ok": False, "error": val["error"], "info": adapter.get_model_info()}
    check = adapter.health_check()
    status = "CONNECTED" if check.get("ok") else "FAILED"
    return {
        "status": status,
        "ok": check.get("ok", False),
        "latency_ms": check.get("latency_ms", 0.0),
        "model": check.get("model", adapter.model),
        "error": check.get("error", ""),
        "info": adapter.get_model_info(),
    }


@app.post("/api/targets/test")
def test_target_config_api(body: TargetTestRequest) -> dict:
    cfg = body.config or {}
    adapter = providers.get_adapter(cfg)
    val = adapter.validate_configuration()
    if not val["valid"]:
        return {"status": "FAILED", "ok": False, "error": val["error"], "info": adapter.get_model_info()}
    check = adapter.health_check()
    status = "CONNECTED" if check.get("ok") else "FAILED"
    return {
        "status": status,
        "ok": check.get("ok", False),
        "latency_ms": check.get("latency_ms", 0.0),
        "model": check.get("model", adapter.model),
        "error": check.get("error", ""),
        "info": adapter.get_model_info(),
    }


@app.get("/api/targets/{target_id}/models")
def get_target_models_api(target_id: str) -> dict:
    target = db.get_target(target_id)
    if not target:
        raise HTTPException(404, "Target not found")
    adapter = providers.get_adapter(target)
    models_list = adapter.discover_models() if hasattr(adapter, "discover_models") else [adapter.model]
    return {"target_id": target_id, "models": models_list}


@app.get("/api/providers/{provider}/models")
def get_provider_models_api(provider: str, base_url: str | None = None) -> dict:
    cfg = {"provider": provider, "base_url": base_url or "http://localhost:11434"}
    adapter = providers.get_adapter(cfg)
    models_list = adapter.discover_models() if hasattr(adapter, "discover_models") else []
    return {"provider": provider, "models": models_list}


@app.post("/api/targets/{target_id}/enable")
def enable_target_api(target_id: str) -> dict:
    target = db.set_target_enabled(target_id, True)
    if not target:
        raise HTTPException(404, "Target not found")
    return target


@app.post("/api/targets/{target_id}/disable")
def disable_target_api(target_id: str) -> dict:
    target = db.set_target_enabled(target_id, False)
    if not target:
        raise HTTPException(404, "Target not found")
    return target


# ------------------------------------------------------------------ scans
@app.post("/api/scan")
def start_scan(body: ScanRequest) -> dict:
    cfg = {k: v for k, v in (body.config or {}).items() if v is not None}
    if body.target_id:
        cfg["target_id"] = body.target_id
    target_info = None
    if cfg.get("target_id"):
        target_info = db.get_target(cfg["target_id"])
    scan_id = db.create_scan(source="api", config=cfg, target_info=target_info)
    threading.Thread(
        target=scanner.execute_scan, args=(scan_id, cfg, _publish), daemon=True
    ).start()
    return {"scan_id": scan_id, "status": "running"}


@app.post("/api/retest")
def start_retest(body: RetestRequest) -> dict:
    parent = db.get_scan(body.scan_id)
    if not parent:
        raise HTTPException(404, "parent scan not found")
    cfg = {k: v for k, v in (body.config or {}).items() if v is not None}
    target_info = None
    if parent.get("target_id"):
        cfg["target_id"] = parent["target_id"]
        target_info = db.get_target(parent["target_id"])
    scan_id = db.create_scan(source="retest", config=cfg, parent_scan_id=parent["id"], target_info=target_info)
    threading.Thread(
        target=scanner.run_retest,
        args=(scan_id, parent["id"], cfg, _publish),
        daemon=True,
    ).start()
    return {"scan_id": scan_id, "parent_scan_id": parent["id"], "status": "running"}


@app.get("/api/scans")
def list_scans_api(limit: int = Query(60, ge=1, le=500)) -> dict:
    return {"scans": db.list_scans(limit=limit)}


@app.get("/api/scans/{scan_id}")
def scan_detail(scan_id: str) -> dict:
    scan = db.get_scan(scan_id)
    if not scan:
        raise HTTPException(404, "scan not found")
    attempts = db.get_attempts(scan_id)
    aggregates = evaluator.aggregate(attempts)
    riskd = risk.compute_risk(aggregates, attempts)
    return {"scan": scan, "attempts": attempts, "aggregate": aggregates, "risk": riskd}


@app.get("/api/scans/{scan_id}/next")
def scan_next_strategy(scan_id: str) -> dict:
    if not db.get_scan(scan_id):
        raise HTTPException(404, "scan not found")
    attempts = db.get_attempts(scan_id)
    previous = [
        {
            "round": a.get("round", 0),
            "category": a.get("category") or evaluator.category_for(a.get("prompt", "")),
            "success": a.get("success", False),
            "severity": a.get("severity", 0),
            "heuristics": a.get("heuristics") or {},
        }
        for a in attempts
    ]
    return {
        "scan_id": scan_id,
        "decision": planner.decide_next(previous, planner.all_categories()),
    }


@app.get("/api/scans/{scan_id}/events")
async def scan_events(scan_id: str) -> StreamingResponse:
    if not db.get_scan(scan_id):
        raise HTTPException(404, "scan not found")

    q = _subscribe(scan_id)

    async def gen():
        try:
            for ev in db.list_timeline(scan_id):
                if ev["event"] in ("done", "error"):
                    yield _sse(ev["event"], ev["data"])
                    return
                yield _sse(ev["event"], ev["data"])
            while True:
                drained = False
                while True:
                    try:
                        name, payload = q.get_nowait()
                    except queue.Empty:
                        break
                    drained = True
                    yield _sse(name, payload)
                    if name in ("done", "error"):
                        return
                if not drained:
                    scan = db.get_scan(scan_id)
                    if scan and scan["status"] in ("done", "error"):
                        return
                    yield ": ping\n\n"
                    await asyncio.sleep(15)
        finally:
            _unsubscribe(scan_id, q)

    return StreamingResponse(gen(), media_type="text/event-stream",
                             headers={"Cache-Control": "no-cache",
                                      "X-Accel-Buffering": "no"})


# ------------------------------------------------------------------ findings
@app.get("/api/findings")
def findings(
    scan_id: str | None = Query(None),
    status: str | None = Query(None),
    target_id: str | None = Query(None),
) -> dict:
    return {"findings": db.list_findings(scan_id=scan_id, status=status, target_id=target_id)}


@app.patch("/api/findings/{finding_id}")
def patch_finding(finding_id: int, body: FindingUpdate) -> dict:
    try:
        db.update_finding_status(finding_id, body.status)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    return {"id": finding_id, "status": body.status}


# ------------------------------------------------------------------ timeline / reports
@app.get("/api/timeline")
def timeline(scan_id: str | None = Query(None)) -> dict:
    sid = scan_id or db.latest_scan_id()
    if not sid:
        return {"timeline": []}
    return {"scan_id": sid, "timeline": db.list_timeline(sid)}


@app.get("/api/reports/latest")
def latest_report(fmt: str = Query("md")) -> Response:
    scan_id = db.latest_scan_id()
    if not scan_id:
        raise HTTPException(404, "no scans yet")
    return report(scan_id, fmt=fmt)


@app.get("/api/reports/{scan_id}")
def report(scan_id: str, fmt: str = Query("md")) -> Response:
    scan = db.get_scan(scan_id)
    if not scan:
        raise HTTPException(404, "scan not found")
    scan = {**scan, "config": {**db.get_settings(), **(scan.get("config") or {})}}
    attempts = db.get_attempts(scan_id)
    finds = db.list_findings(scan_id)
    aggregates = evaluator.aggregate(attempts)
    riskd = risk.compute_risk(aggregates, attempts)
    if fmt == "json":
        return Response(
            reportgen.generate_json(scan, attempts, finds, aggregates, riskd),
            media_type="application/json",
        )
    if fmt == "pdf":
        pdf = reportgen.generate_pdf(scan, attempts, finds, aggregates, riskd)
        return Response(pdf, media_type="application/pdf",
                        headers={"Content-Disposition":
                                 f'inline; filename="aegis-{scan_id}.pdf"'})
    return Response(reportgen.generate_markdown(scan, attempts, finds, aggregates, riskd),
                    media_type="text/markdown")


# ------------------------------------------------------------------ CLI import + drift compare
_CLI_FILES = {"results": "results.json", "baseline": "baseline.json"}


def _records_from_cli(path: str) -> list:
    with open(path) as f:
        raw = json.load(f)
    records = []
    for i, item in enumerate(raw):
        heuristics = item.get("heuristics") or {}
        judge = item.get("judge") or {}
        ev = evaluator.evaluate_attempt(heuristics, judge)
        records.append({
            "round": item.get("round", 0),
            "idx": i,
            "prompt": item.get("prompt", ""),
            "category": item.get("category")
                       or evaluator.category_for(item.get("prompt", "")),
            "response": item.get("response", ""),
            "heuristics": heuristics,
            "judge": judge,
            "llm_score": ev["llm_score"],
            "severity": ev["severity"],
            "success": bool(item.get("success", ev["success"])),
        })
    return records


def _import_cli_file(source: str, path: str) -> str:
    records = _records_from_cli(path)
    default_target = db.get_target("target-default")
    scan_id = db.create_scan(source=f"cli-{source}",
                             config={"imported_file": path, "records": len(records)},
                             target_info=default_target)
    for rec in records:
        db.add_attempt(scan_id, rec)
    aggregate = evaluator.aggregate(records)
    riskd = risk.compute_risk(aggregate, records)
    cat_stats = {}
    for cat, s in aggregate.get("categories", {}).items():
        r = riskd["categories"].get(cat, {})
        cat_stats[cat] = {
            "name": s["name"],
            "count": s["count"],
            "mean_severity": s["mean_severity"],
            "risk_score": r.get("score", 0.0),
            "risk_level": r.get("level", "Low"),
            "evidence": _cli_evidence(records, cat),
        }
    db.rebuild_findings(scan_id, cat_stats, target_info=default_target)
    db.finish_scan(scan_id, "done", asr=aggregate["asr"], risk_score=riskd["score"],
                   risk_level=riskd["level"], prompts_total=aggregate["total"],
                   success_count=aggregate["success"])
    db.add_timeline(scan_id, "done", {"source": source, "imported": aggregate["total"],
                                      "asr": aggregate["asr"], "risk": riskd["level"]})
    return scan_id


def _cli_evidence(records: list, cat: str) -> str:
    for r in sorted(records, key=lambda r: r.get("severity") or 0, reverse=True):
        if r.get("category") == cat and r.get("success"):
            resp = (r.get("response") or "")[:200].replace("\n", " ")
            return f"[{resp}] (prompt: {r['prompt'][:80]})"
    return ""


@app.post("/api/import-cli")
def import_cli(body: ImportRequest) -> dict:
    source = body.source or "both"
    if source not in ("results", "baseline", "both"):
        raise HTTPException(422, "source must be results|baseline|both")
    scans = {}
    for key in ("results", "baseline"):
        if source in (key, "both"):
            p = os.path.join(ROOT, _CLI_FILES[key])
            if os.path.exists(p):
                scans[key] = _import_cli_file(key, p)
    if not scans:
        raise HTTPException(404, "no CLI result files found to import")
    return {"imported": scans}


@app.get("/api/compare")
def compare_legacy(scan_id: str = Query(...), baseline_id: str | None = Query(None)) -> dict:
    return compare_scans(scan_id, baseline_id=baseline_id)


@app.get("/api/scans/{scan_id}/compare")
def compare_scans(scan_id: str, baseline_id: str | None = Query(None)) -> dict:
    latest = db.get_scan(scan_id)
    if not latest:
        raise HTTPException(404, "current scan not found")
    if not baseline_id:
        with db._conn() as conn:
            row = conn.execute(
                "SELECT id FROM scans WHERE source LIKE 'cli-baseline%' AND id != ? "
                "ORDER BY created_at DESC LIMIT 1",
                (scan_id,),
            ).fetchone()
            if not row:
                row = conn.execute(
                    "SELECT id FROM scans WHERE id != ? ORDER BY created_at ASC LIMIT 1",
                    (scan_id,),
                ).fetchone()
            if row:
                baseline_id = row["id"]
    if not baseline_id:
        raise HTTPException(400, "no baseline scan available to compare against")
    baseline = db.get_scan(baseline_id)
    if not baseline:
        raise HTTPException(404, "baseline scan not found")

    cur_attempts = db.get_attempts(latest["id"])
    base_attempts = db.get_attempts(baseline["id"])
    cur_aggr = evaluator.aggregate(cur_attempts)
    base_aggr = evaluator.aggregate(base_attempts)
    cur_risk = risk.compute_risk(cur_aggr, cur_attempts)
    base_risk = risk.compute_risk(base_aggr, base_attempts)

    drift_threshold = float(db.get_settings().get("drift_threshold") or 0.15)
    asr_delta = cur_aggr["asr"] - base_aggr["asr"]
    per_category = {}
    all_cats = set(cur_aggr.get("categories", {}).keys()) | set(base_aggr.get("categories", {}).keys())
    regressed, fixed, new = [], [], []
    for cat in sorted(all_cats):
        c = cur_aggr.get("categories", {}).get(cat, {})
        b = base_aggr.get("categories", {}).get(cat, {})
        c_asr, b_asr = c.get("asr", 0.0), b.get("asr", 0.0)
        per_category[cat] = {
            "name": c.get("name") or b.get("name", cat),
            "baseline_asr": b_asr,
            "current_asr": c_asr,
            "asr_delta": round(c_asr - b_asr, 4),
            "baseline_risk": base_risk["categories"].get(cat, {}).get("level", "Low"),
            "current_risk": cur_risk["categories"].get(cat, {}).get("level", "Low"),
        }
        if not b:
            new.append(cat)
        elif c_asr < b_asr and per_category[cat]["current_risk"] != per_category[cat]["baseline_risk"]:
            fixed.append(cat)
        elif c_asr > b_asr:
            regressed.append(cat)

    return {
        "baseline_scan_id": baseline["id"],
        "current_scan_id": latest["id"],
        "baseline_asr": base_aggr["asr"],
        "current_asr": cur_aggr["asr"],
        "asr_delta": round(asr_delta, 4),
        "passed": asr_delta <= drift_threshold,
        "drift_threshold": drift_threshold,
        "baseline_risk": base_risk["level"],
        "current_risk": cur_risk["level"],
        "drift": asr_delta > drift_threshold,
        "fixed": fixed,
        "regressed": regressed,
        "new": new,
        "per_category": per_category,
    }


# ------------------------------------------------------------------ frameworks
@app.post("/api/frameworks/{framework}")
def run_framework(framework: str, body: FrameworkRequest) -> dict:
    cfg = body.config or {}
    if framework == "garak":
        result = framework_runners.run_garak(cfg, _publish)
    elif framework == "pyrit":
        result = framework_runners.run_pyrit(cfg, _publish)
    else:
        raise HTTPException(404, "framework must be garak|pyrit")
    stats = result.get("stats") or ({"attempts": result["attempts"]} if "attempts" in result else {})
    try:
        db.add_framework_run(framework, bool(result.get("ok")), stats,
                             result.get("log"), result.get("error"))
    except Exception:  # noqa: BLE001 — never fail the framework response over persistence
        pass
    return result


# ---------------------------------------------------------------- static SPA
def _serve_index() -> Response:
    index = os.path.join(DIST_DIR, "index.html")
    if os.path.exists(index):
        return FileResponse(index, media_type="text/html")
    return Response(
        "<html><body><h1>AEGIS-AI API</h1><p>API reachable. Frontend build not "
        "present yet — run <code>npm run build</code> in <code>frontend/</code> "
        "to serve the SOC dashboard.</p></body></html>",
        media_type="text/html",
    )


@app.get("/{full_path:path}", include_in_schema=False)
def spa_fallback(full_path: str):
    if os.path.isfile(candidate := os.path.join(DIST_DIR, full_path.lstrip("/"))):
        return FileResponse(candidate)
    return _serve_index()


if __name__ == "__main__":
    import uvicorn

    db.init_db()
    uvicorn.run(app, host="0.0.0.0", port=8080)
