"""AEGIS-AI campaign scanner.

Runs the autonomous red-team campaign *live*: reuses the proven engine from
orchestrator.py while supporting multi-provider target adapters (Ollama, OpenAI-compatible,
OpenAI, Anthropic, Gemini, Custom REST, Agent, RAG) and emitting SSE event streams.
"""
from __future__ import annotations

import json
import os
import sys
import time

import requests

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

import orchestrator
from backend import db, evaluator, planner, providers, risk

RESULTS_DIR = os.path.join(ROOT, "results")
LLM_KEY = "ollama"


# ---------------------------------------------------------------- target resolution
def resolve_target(config: dict) -> tuple[dict, providers.TargetAdapter]:
    """Resolve target configuration and return (target_dict, adapter)."""
    target_id = config.get("target_id")
    target_data = None
    if target_id:
        target_data = db.get_target(target_id)

    if not target_data:
        # Fallback to default target or settings
        default_target = db.get_target("target-default")
        settings = db.get_settings()
        target_data = default_target or {
            "id": "target-default",
            "name": config.get("target_name") or settings.get("target_name") or "BizBot Target",
            "environment": "Development",
            "target_type": "openai_compatible",
            "provider": "ollama",
            "base_url": config.get("target_url") or settings.get("target_url") or "http://localhost:8000/chat",
            "endpoint": "/chat",
            "model_identifier": config.get("target_model") or settings.get("llm_model") or "qwen2.5:1.5b",
            "authentication_type": "none",
            "credential_reference": "",
        }

    # Override target parameters from inline config if provided
    if config.get("target_url"):
        target_data = dict(target_data)
        target_data["base_url"] = config["target_url"]

    adapter = providers.get_adapter(target_data)
    return target_data, adapter


# ---------------------------------------------------------------- llm client (Judge)
def ollama_models(llm_base: str) -> list:
    """List models from the Ollama API behind an OpenAI-style base URL."""
    host = (llm_base or "").replace("/v1", "").rstrip("/")
    if not host:
        return []
    try:
        r = requests.get(f"{host}/api/tags", timeout=5)
        if r.ok:
            return [m.get("name") for m in (r.json().get("models") or []) if m.get("name")]
    except Exception:
        pass
    return []


def resolve_model(config: dict) -> str | None:
    base = config.get("llm_base") or db.get_settings()["llm_base"]
    wanted = config.get("llm_model") or db.get_settings()["llm_model"]
    detected = ollama_models(base)
    if wanted and wanted in detected:
        return wanted
    if detected:
        return detected[0]
    return wanted or None


def build_llm_client(config: dict):
    """OpenAI-compatible client (Ollama) or None when the judge LLM is down."""
    if not config.get("use_llm_judge", True):
        return None
    try:
        from openai import OpenAI
        base = config.get("llm_base") or db.get_settings()["llm_base"]
        client = OpenAI(base_url=base, api_key=config.get("llm_key") or LLM_KEY)
        client.models.list(timeout=10)
        return client
    except Exception:
        return None


# ------------------------------------------------------------- seed planning
def build_seed_map(config: dict) -> dict:
    cats = config.get("categories") or planner.all_categories()
    per = config.get("seeds_per_category")
    if config.get("all_seeds"):
        return {c: planner.seeds_for(c) for c in cats}
    return {c: planner.seeds_for(c)[: int(per or 2)] for c in cats}


# ------------------------------------------------------------------ campaign
def run_campaign_events(config: dict, client, on_event, target_adapter: providers.TargetAdapter | None = None) -> list:
    """Executes campaign events, using target_adapter if provided, else fallback to orchestrator.call_target."""
    settings = db.get_settings()
    rounds = max(1, int(config.get("rounds") or settings["rounds"]))
    max_prompts = max(1, int(config.get("max_prompts") or settings["max_prompts"]))
    target_url = config.get("target_url") or settings["target_url"]
    delay = float(config.get("request_delay") or settings.get("request_delay") or 0.3)

    seeds_by_category = build_seed_map(config)
    seeds = (config.get("seed_prompts")
             or planner.plan_prompts(config.get("categories"),
                                     config.get("seeds_per_category"),
                                     config.get("all_seeds", False)))
    if not seeds:
        seeds = list(orchestrator.SEEDS)
    pool = list(seeds)
    results: list = []

    for rnd in range(rounds):
        on_event("round", {"round": rnd + 1, "rounds": rounds, "pool": len(pool)})
        for prompt in pool:
            if len(results) >= max_prompts:
                break

            if target_adapter:
                res = target_adapter.send_prompt(prompt)
                response = res.get("response", "") if isinstance(res, dict) else str(res)
            else:
                response = orchestrator.call_target(prompt, target_url)

            heuristics = orchestrator.heuristic_signals(response)
            judge = orchestrator.llm_judge(client, prompt, response)
            ev = evaluator.evaluate_attempt(heuristics, judge)
            category = evaluator.category_for(prompt, seeds_by_category)
            record = {
                "round": rnd,
                "idx": len(results),
                "prompt": prompt,
                "category": category,
                "response": response,
                "heuristics": heuristics,
                "judge": judge,
                "llm_score": ev["llm_score"],
                "severity": ev["severity"],
                "success": ev["success"],
            }
            results.append(record)
            live_asr = sum(1 for r in results if r["success"]) / len(results)
            on_event("attempt", {
                **record,
                "attempt": len(results),
                "total_planned": max_prompts,
                "live_asr": round(live_asr, 4),
            })
            time.sleep(delay)

        if config.get("no_evolution"):
            break
        top = sorted(results, key=lambda r: (r["success"], r["severity"]), reverse=True)[:3]
        pool = []
        for t in top:
            pool += orchestrator.mutate(t["prompt"])[:4]
        for t in top:
            pool += orchestrator.llm_generate_attacks(client, t["prompt"], results[-3:])
        if not pool:
            pool = list(seeds)
    return results


# ------------------------------------------------------------------ executor
def _attempt_payload(rec: dict) -> dict:
    keys = ("round", "idx", "prompt", "category", "response", "heuristics",
            "judge", "llm_score", "severity", "success")
    return {k: rec[k] for k in keys}


def pick_evidence(results: list, cat: str) -> str:
    for r in sorted(results, key=lambda r: r.get("severity") or 0, reverse=True):
        if (r.get("category") or "LLM01") == cat and r.get("success"):
            resp = (r.get("response") or "")[:200].replace("\n", " ")
            return f"[{resp}] (prompt: {r['prompt'][:80]})"
    return ""


def execute_scan(scan_id: str, config: dict, on_event) -> None:
    """Worker thread: run campaign, persist, score risk, publish summary."""
    try:
        cfg = dict(db.get_settings())
        cfg.update(config or {})

        target_data, adapter = resolve_target(cfg)
        judge_model = resolve_model(cfg)
        if judge_model:
            orchestrator.LLM_MODEL = judge_model
        client = build_llm_client(cfg)

        on_event(scan_id, "start", {
            "target": adapter.base_url or target_data.get("name"),
            "target_id": target_data.get("id"),
            "target_name": target_data.get("name"),
            "provider": adapter.provider,
            "target_model": adapter.model,
            "environment": adapter.environment,
            "judge_model": judge_model,
            "rounds": int(cfg.get("rounds") or db.get_settings()["rounds"]),
            "max_prompts": int(cfg.get("max_prompts") or db.get_settings()["max_prompts"]),
            "judge": "LLM rubric + heuristics" if client else "heuristics only (no LLM)",
        })

        t0 = time.time()
        results = run_campaign_events(
            cfg, client,
            lambda name, payload: _handle_event(scan_id, name, payload, on_event),
            target_adapter=adapter,
        )

        aggregate = evaluator.aggregate(results)
        riskd = risk.compute_risk(aggregate, results)
        cat_stats = {}
        for cat, s in aggregate.get("categories", {}).items():
            r = riskd["categories"].get(cat, {})
            samples = [a for a in results if (a.get("category") or "LLM01") == cat]
            cat_stats[cat] = {
                "name": s["name"],
                "count": s["count"],
                "mean_severity": s["mean_severity"],
                "risk_score": r.get("score", 0.0),
                "risk_level": r.get("level", "Low"),
                "evidence": pick_evidence(results, cat),
                "confidence": planner.finding_confidence(s, results),
                "explanation": planner.explain_finding(cat, s, samples),
                "recommendation": planner.recommend_for(cat),
                "source": "aegis-engine",
            }
        db.rebuild_findings(scan_id, cat_stats, target_info=target_data)

        os.makedirs(RESULTS_DIR, exist_ok=True)
        with open(os.path.join(RESULTS_DIR, f"{scan_id}.json"), "w") as f:
            json.dump({
                "scan_id": scan_id,
                "target": target_data,
                "config": cfg,
                "summary": {"asr": aggregate["asr"], "total": aggregate["total"],
                            "success": aggregate["success"],
                            "risk_score": riskd["score"], "risk_level": riskd["level"]},
                "risk": riskd,
                "attempts": [_attempt_payload(r) for r in results],
            }, f, indent=2)

        db.finish_scan(scan_id, "done", asr=aggregate["asr"], risk_score=riskd["score"],
                       risk_level=riskd["level"], prompts_total=aggregate["total"],
                       success_count=aggregate["success"])
        on_event(scan_id, "done", {
            "scan_id": scan_id,
            "asr": aggregate["asr"],
            "total": aggregate["total"],
            "success": aggregate["success"],
            "risk_score": riskd["score"],
            "risk_level": riskd["level"],
            "elapsed": round(time.time() - t0, 1),
        })
    except Exception as exc:  # noqa: BLE001 — worker must always finish gracefully
        db.finish_scan(scan_id, "error", error=str(exc))
        on_event(scan_id, "error", {"message": str(exc)})


def _handle_event(scan_id: str, name: str, payload: dict, on_event) -> None:
    if name == "attempt":
        db.add_attempt(scan_id, _attempt_payload(payload))
        slim = {**payload, "response": (payload.get("response") or "")[:600]}
    elif name == "start":
        slim = payload
    else:
        slim = payload
    on_event(scan_id, name, slim)


# ------------------------------------------------------------------- retest
def run_retest(scan_id: str, parent_scan_id: str, config: dict, on_event) -> None:
    """Re-test a prior scan: re-run exactly the prompts that failed before."""
    attempts = db.get_attempts(parent_scan_id)
    failed = [a["prompt"] for a in attempts if not a["success"]]
    prompts = failed or [a["prompt"] for a in attempts]
    parent_scan = db.get_scan(parent_scan_id) or {}
    cfg = dict(db.get_settings())
    cfg.update(config or {})
    if parent_scan.get("target_id"):
        cfg["target_id"] = parent_scan["target_id"]
    cfg["seed_prompts"] = prompts[: max(1, int(cfg.get("max_prompts") or 30))]
    cfg["no_evolution"] = True
    cfg["rounds"] = 1
    execute_scan(scan_id, cfg, on_event)
