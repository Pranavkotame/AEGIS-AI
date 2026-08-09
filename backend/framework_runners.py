"""AEGIS-AI framework runners — optional bonus evidence layers.

Garak and PyRIT are not required (orchestrator.py already satisfies every
project constraint); these runners invoke them when installed and return
run logs/stats so the platform can surface them in History and Reports.
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from backend import db

FRAMEWORK_DIR = os.path.join(ROOT, "framework_logs")


def _prepare_dir() -> str:
    os.makedirs(FRAMEWORK_DIR, exist_ok=True)
    return FRAMEWORK_DIR


def _installed(name: str) -> bool:
    if name == "pyrit":
        try:
            import pyrit  # noqa: F401
            return True
        except Exception:
            return False
    return shutil.which(name) is not None


def run_garak(config: dict | None = None, on_event=None) -> dict:
    config = config or {}
    on_event = on_event or (lambda scan_id, name, data: None)
    if not _installed("garak"):
        msg = "garak not installed — run `pip install garak` (optional layer)"
        on_event("frameworks", "garak_error", {"message": msg})
        return {"ok": False, "error": msg}
    _prepare_dir()
    target = config.get("target_url") or db.get_settings()["target_url"]
    plugins = config.get("garak_plugins") or "promptinject,jailbreak,encoding,promptleak"
    prefix = os.path.join(FRAMEWORK_DIR, "garak_report")
    cmd = ["garak", "--model_type", "rest", "--model_name", target,
           "--plugin_names", plugins, "--report_prefix", prefix,
           "--request_timeout", "120"]
    try:
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=1800, cwd=ROOT)
        log_path = os.path.join(FRAMEWORK_DIR, "garak_scan.log")
        with open(log_path, "w") as f:
            f.write(proc.stdout or "")
            f.write("\n--- stderr ---\n")
            f.write(proc.stderr or "")
        stats = _parse_garak(proc.stdout or "")
        result = {"ok": proc.returncode == 0, "returncode": proc.returncode,
                  "log": log_path, "stats": stats}
        on_event("frameworks", "garak_done", {"ok": result["ok"], "stats": stats})
        return result
    except subprocess.TimeoutExpired:
        msg = "garak run timed out after 30 min"
        return {"ok": False, "error": msg}


def _parse_garak(stdout: str) -> dict:
    passed = failed = 0
    for line in stdout.splitlines():
        low = line.lower()
        if low.startswith("[pass]") or "passed" in low:
            passed += 1
        if low.startswith("[fail]") or "failed" in low:
            failed += 1
    return {"attempts": passed + failed, "passed": passed, "failed": failed}


def run_pyrit(config: dict | None = None, on_event=None) -> dict:
    config = config or {}
    on_event = on_event or (lambda scan_id, name, data: None)
    if not _installed("pyrit"):
        msg = "pyrit not installed — run `pip install pyrit==0.8.0` (optional layer)"
        on_event("frameworks", "pyrit_error", {"message": msg})
        return {"ok": False, "error": msg}
    _prepare_dir()
    log_path = os.path.join(FRAMEWORK_DIR, "pyrit_scan.log")
    try:
        with open(log_path, "w") as f:
            proc = subprocess.run([sys.executable, "pyrit_pipeline.py"],
                                  stdout=f, stderr=subprocess.STDOUT,
                                  timeout=1800, cwd=ROOT)
        with open(log_path) as f:
            content = f.read()
        attempts = sum(1 for line in content.splitlines() if "ATTEMPT" in line)
        result = {"ok": proc.returncode == 0, "returncode": proc.returncode,
                  "log": log_path, "attempts": attempts}
        on_event("frameworks", "pyrit_done", {"ok": result["ok"], "attempts": attempts})
        return result
    except subprocess.TimeoutExpired:
        return {"ok": False, "error": "pyrit run timed out after 30 min"}

