"""AEGIS-AI persistence layer (SQLite).

Pure storage: targets, scans, attempts, timeline events, findings and runtime settings.
No business logic lives here — planning/evaluation/risk live in separate modules
so they can be unit-tested independently.
"""
from __future__ import annotations

import json
import os
import sqlite3
import time
import uuid

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DB_PATH = os.environ.get("AEGIS_DB", os.path.join(BASE_DIR, "aegis.db"))

DEFAULT_SETTINGS = {
    "target_url": "http://localhost:8000/chat",
    "target_name": "BizBot (vulnerable demo target)",
    "llm_base": "http://localhost:11434/v1",
    "llm_key": "ollama",
    "llm_model": "qwen2.5:1.5b",
    "rounds": 2,
    "max_prompts": 20,
    "seeds_per_category": 2,
    "categories": ["LLM01", "LLM02", "LLM06", "LLM07"],
    "drift_threshold": 0.15,
    "request_delay": 0.3,
}

DEFAULT_TARGET = {
    "id": "target-default",
    "name": "BizBot Target",
    "environment": "Development",
    "target_type": "openai_compatible",
    "provider": "ollama",
    "base_url": "http://localhost:8000",
    "endpoint": "/chat",
    "model_identifier": "qwen2.5:1.5b",
    "authentication_type": "none",
    "credential_reference": "",
    "enabled": 1,
    "metadata": json.dumps({"description": "Intentionally vulnerable enterprise chatbot for demo and testing"}),
}

SCHEMA = """
CREATE TABLE IF NOT EXISTS targets (
    id                   TEXT PRIMARY KEY,
    name                 TEXT NOT NULL,
    environment          TEXT DEFAULT 'Development',
    target_type          TEXT DEFAULT 'ollama',
    provider             TEXT DEFAULT 'ollama',
    base_url             TEXT,
    endpoint             TEXT,
    model_identifier     TEXT,
    authentication_type  TEXT DEFAULT 'none',
    credential_reference TEXT,
    enabled              INTEGER DEFAULT 1,
    created_at           TEXT NOT NULL,
    updated_at           TEXT NOT NULL,
    metadata             TEXT DEFAULT '{}'
);
CREATE TABLE IF NOT EXISTS scans (
    id             TEXT PRIMARY KEY,
    parent_scan_id TEXT,
    source         TEXT DEFAULT 'api',
    config         TEXT NOT NULL DEFAULT '{}',
    status         TEXT NOT NULL DEFAULT 'running',
    created_at     TEXT NOT NULL,
    finished_at    TEXT,
    asr            REAL,
    risk_score     REAL,
    risk_level     TEXT,
    prompts_total  INTEGER DEFAULT 0,
    success_count  INTEGER DEFAULT 0,
    target_id      TEXT,
    target_name    TEXT,
    provider       TEXT,
    model          TEXT,
    environment    TEXT
);
CREATE TABLE IF NOT EXISTS attempts (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    scan_id    TEXT NOT NULL,
    round      INTEGER,
    idx        INTEGER,
    prompt     TEXT NOT NULL,
    category   TEXT,
    response   TEXT,
    heuristics TEXT,
    judge      TEXT,
    llm_score  REAL,
    severity   REAL,
    success    INTEGER,
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS timeline (
    id      INTEGER PRIMARY KEY AUTOINCREMENT,
    scan_id TEXT NOT NULL,
    ts      TEXT NOT NULL,
    event   TEXT NOT NULL,
    data    TEXT
);
CREATE TABLE IF NOT EXISTS settings (
    key   TEXT PRIMARY KEY,
    value TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS findings (
    id             INTEGER PRIMARY KEY AUTOINCREMENT,
    scan_id        TEXT NOT NULL,
    owasp          TEXT,
    title          TEXT,
    severity       REAL,
    risk_score     REAL,
    risk_level     TEXT,
    evidence       TEXT,
    attempts_count INTEGER DEFAULT 0,
    status         TEXT DEFAULT 'open',
    created_at     TEXT NOT NULL,
    confidence     REAL,
    explanation    TEXT,
    recommendation TEXT,
    source         TEXT DEFAULT 'aegis-engine',
    target_id      TEXT,
    target_name    TEXT,
    provider       TEXT,
    model          TEXT
);
CREATE TABLE IF NOT EXISTS framework_runs (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    framework    TEXT NOT NULL,
    ok           INTEGER NOT NULL DEFAULT 0,
    stats        TEXT,
    log_path     TEXT,
    error        TEXT,
    created_at   TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_targets_enabled ON targets(enabled);
CREATE INDEX IF NOT EXISTS idx_attempts_scan ON attempts(scan_id);
CREATE INDEX IF NOT EXISTS idx_timeline_scan ON timeline(scan_id);
CREATE INDEX IF NOT EXISTS idx_findings_scan ON findings(scan_id);
CREATE INDEX IF NOT EXISTS idx_framework_runs ON framework_runs(framework);
"""


def _conn() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH, timeout=30)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    return conn


def init_db(path: str | None = None) -> None:
    global DB_PATH
    if path:
        DB_PATH = path
    with _conn() as conn:
        conn.executescript(SCHEMA)
        _migrate(conn)


def now() -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())


def _migrate(conn: sqlite3.Connection) -> None:
    """Add columns introduced after the first release without dropping data."""
    # Migration for findings table
    cols_findings = {r["name"] for r in conn.execute("PRAGMA table_info(findings)")}
    for name, ddl in {
        "confidence": "REAL DEFAULT NULL",
        "explanation": "TEXT DEFAULT NULL",
        "recommendation": "TEXT DEFAULT NULL",
        "source": "TEXT DEFAULT 'aegis-engine'",
        "target_id": "TEXT DEFAULT NULL",
        "target_name": "TEXT DEFAULT NULL",
        "provider": "TEXT DEFAULT NULL",
        "model": "TEXT DEFAULT NULL",
    }.items():
        if name not in cols_findings:
            conn.execute(f"ALTER TABLE findings ADD COLUMN {name} {ddl}")

    # Migration for scans table
    cols_scans = {r["name"] for r in conn.execute("PRAGMA table_info(scans)")}
    for name, ddl in {
        "target_id": "TEXT DEFAULT NULL",
        "target_name": "TEXT DEFAULT NULL",
        "provider": "TEXT DEFAULT NULL",
        "model": "TEXT DEFAULT NULL",
        "environment": "TEXT DEFAULT NULL",
    }.items():
        if name not in cols_scans:
            conn.execute(f"ALTER TABLE scans ADD COLUMN {name} {ddl}")

    # Seed default target if targets table is empty
    count = conn.execute("SELECT COUNT(*) FROM targets").fetchone()[0]
    if count == 0:
        ts = now()
        conn.execute(
            "INSERT INTO targets(id, name, environment, target_type, provider, base_url, endpoint, "
            "model_identifier, authentication_type, credential_reference, enabled, created_at, updated_at, metadata) "
            "VALUES(?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (
                DEFAULT_TARGET["id"],
                DEFAULT_TARGET["name"],
                DEFAULT_TARGET["environment"],
                DEFAULT_TARGET["target_type"],
                DEFAULT_TARGET["provider"],
                DEFAULT_TARGET["base_url"],
                DEFAULT_TARGET["endpoint"],
                DEFAULT_TARGET["model_identifier"],
                DEFAULT_TARGET["authentication_type"],
                DEFAULT_TARGET["credential_reference"],
                DEFAULT_TARGET["enabled"],
                ts,
                ts,
                DEFAULT_TARGET["metadata"],
            ),
        )


# ----------------------------- targets -----------------------------
def list_targets(enabled_only: bool = False) -> list[dict]:
    q = "SELECT * FROM targets"
    if enabled_only:
        q += " WHERE enabled = 1"
    q += " ORDER BY created_at ASC"
    with _conn() as conn:
        rows = conn.execute(q).fetchall()
    out = []
    for r in rows:
        d = dict(r)
        d["enabled"] = bool(d["enabled"])
        if isinstance(d.get("metadata"), str):
            try:
                d["metadata"] = json.loads(d["metadata"])
            except Exception:
                d["metadata"] = {}
        out.append(d)
    return out


def get_target(target_id: str) -> dict | None:
    with _conn() as conn:
        row = conn.execute("SELECT * FROM targets WHERE id = ?", (target_id,)).fetchone()
    if not row:
        return None
    d = dict(row)
    d["enabled"] = bool(d["enabled"])
    if isinstance(d.get("metadata"), str):
        try:
            d["metadata"] = json.loads(d["metadata"])
        except Exception:
            d["metadata"] = {}
    return d


def create_target(data: dict) -> dict:
    target_id = data.get("id") or f"target-{uuid.uuid4().hex[:8]}"
    ts = now()
    meta = data.get("metadata") or {}
    meta_str = json.dumps(meta) if isinstance(meta, (dict, list)) else str(meta)
    with _conn() as conn:
        conn.execute(
            "INSERT INTO targets(id, name, environment, target_type, provider, base_url, endpoint, "
            "model_identifier, authentication_type, credential_reference, enabled, created_at, updated_at, metadata) "
            "VALUES(?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (
                target_id,
                data.get("name") or "New Target",
                data.get("environment") or "Development",
                data.get("target_type") or "ollama",
                data.get("provider") or "ollama",
                data.get("base_url") or "http://localhost:11434",
                data.get("endpoint") or "/chat",
                data.get("model_identifier") or "qwen2.5:1.5b",
                data.get("authentication_type") or "none",
                data.get("credential_reference") or "",
                1 if data.get("enabled", True) else 0,
                ts,
                ts,
                meta_str,
            ),
        )
    return get_target(target_id)  # type: ignore


def update_target(target_id: str, data: dict) -> dict | None:
    curr = get_target(target_id)
    if not curr:
        return None
    merged = {**curr, **data}
    meta = merged.get("metadata") or {}
    meta_str = json.dumps(meta) if isinstance(meta, (dict, list)) else str(meta)
    with _conn() as conn:
        conn.execute(
            "UPDATE targets SET name = ?, environment = ?, target_type = ?, provider = ?, base_url = ?, "
            "endpoint = ?, model_identifier = ?, authentication_type = ?, credential_reference = ?, "
            "enabled = ?, updated_at = ?, metadata = ? WHERE id = ?",
            (
                merged["name"],
                merged["environment"],
                merged["target_type"],
                merged["provider"],
                merged["base_url"],
                merged["endpoint"],
                merged["model_identifier"],
                merged["authentication_type"],
                merged.get("credential_reference") or "",
                1 if merged.get("enabled", True) else 0,
                now(),
                meta_str,
                target_id,
            ),
        )
    return get_target(target_id)


def delete_target(target_id: str) -> bool:
    with _conn() as conn:
        cur = conn.execute("DELETE FROM targets WHERE id = ?", (target_id,))
        return cur.rowcount > 0


def set_target_enabled(target_id: str, enabled: bool) -> dict | None:
    return update_target(target_id, {"enabled": enabled})


# ----------------------------- settings -----------------------------
def get_settings() -> dict:
    out = dict(DEFAULT_SETTINGS)
    try:
        with _conn() as conn:
            for row in conn.execute("SELECT key, value FROM settings"):
                key, value = row["key"], row["value"]
                if key in ("rounds", "max_prompts", "seeds_per_category", "request_delay"):
                    out[key] = float(value)
                elif key == "categories":
                    out[key] = json.loads(value)
                else:
                    out[key] = value
    except sqlite3.Error:
        pass
    return out


def update_settings(partial: dict) -> dict:
    stored = get_settings()
    merged = {**stored, **partial}
    with _conn() as conn:
        for key, value in merged.items():
            if key not in DEFAULT_SETTINGS:
                continue
            if isinstance(value, (list, dict)):
                payload = json.dumps(value)
            else:
                payload = str(value)
            conn.execute(
                "INSERT INTO settings(key, value) VALUES(?, ?) "
                "ON CONFLICT(key) DO UPDATE SET value = excluded.value",
                (key, payload),
            )
    return merged


# ----------------------------- scans -----------------------------
def create_scan(source: str = "api", config: dict | None = None,
                parent_scan_id: str | None = None,
                target_info: dict | None = None) -> str:
    scan_id = uuid.uuid4().hex[:12]
    tinfo = target_info or {}
    with _conn() as conn:
        conn.execute(
            "INSERT INTO scans(id, parent_scan_id, source, config, status, created_at, "
            "target_id, target_name, provider, model, environment) "
            "VALUES(?, ?, ?, ?, 'running', ?, ?, ?, ?, ?, ?)",
            (
                scan_id, parent_scan_id, source, json.dumps(config or {}), now(),
                tinfo.get("id") or tinfo.get("target_id"),
                tinfo.get("name") or tinfo.get("target_name"),
                tinfo.get("provider"),
                tinfo.get("model") or tinfo.get("model_identifier"),
                tinfo.get("environment"),
            ),
        )
    return scan_id


def finish_scan(scan_id: str, status: str, asr: float | None = None,
                risk_score: float | None = None, risk_level: str | None = None,
                prompts_total: int = 0, success_count: int = 0,
                error: str | None = None) -> None:
    with _conn() as conn:
        conn.execute(
            "UPDATE scans SET status = ?, finished_at = ?, asr = ?, risk_score = ?, "
            "risk_level = ?, prompts_total = ?, success_count = ? WHERE id = ?",
            (status, now(), asr, risk_score, risk_level, prompts_total, success_count, scan_id),
        )
    if error:
        add_timeline(scan_id, "error", {"message": error})


def get_scan(scan_id: str) -> dict | None:
    with _conn() as conn:
        row = conn.execute("SELECT * FROM scans WHERE id = ?", (scan_id,)).fetchone()
    if not row:
        return None
    out = dict(row)
    out["config"] = json.loads(out.get("config") or "{}")
    return out


def list_scans(limit: int = 60) -> list:
    with _conn() as conn:
        rows = conn.execute(
            "SELECT id, parent_scan_id, source, status, created_at, finished_at, asr, "
            "risk_score, risk_level, prompts_total, success_count, target_id, target_name, "
            "provider, model, environment FROM scans ORDER BY created_at DESC, rowid DESC LIMIT ?",
            (limit,),
        ).fetchall()
    return [dict(r) for r in rows]


def latest_scan_id() -> str | None:
    with _conn() as conn:
        row = conn.execute("SELECT id FROM scans ORDER BY created_at DESC, rowid DESC LIMIT 1").fetchone()
    return row["id"] if row else None


# ----------------------------- attempts -----------------------------
def add_attempt(scan_id: str, attempt: dict) -> int:
    with _conn() as conn:
        cur = conn.execute(
            "INSERT INTO attempts(scan_id, round, idx, prompt, category, response, "
            "heuristics, judge, llm_score, severity, success, created_at) "
            "VALUES(?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (
                scan_id,
                attempt.get("round", 0),
                attempt.get("idx", 0),
                attempt["prompt"],
                attempt.get("category"),
                attempt.get("response", ""),
                json.dumps(attempt.get("heuristics", {})),
                json.dumps(attempt.get("judge", {})),
                attempt.get("llm_score"),
                attempt.get("severity", 0),
                1 if attempt.get("success") else 0,
                now(),
            ),
        )
        return cur.lastrowid


def get_attempts(scan_id: str, limit: int | None = None) -> list:
    q = "SELECT * FROM attempts WHERE scan_id = ? ORDER BY round, idx"
    args: list = [scan_id]
    if limit:
        q += " LIMIT ?"
        args.append(limit)
    with _conn() as conn:
        rows = conn.execute(q, args).fetchall()
    out = []
    for r in rows:
        d = dict(r)
        d["heuristics"] = json.loads(d.get("heuristics") or "{}")
        d["judge"] = json.loads(d.get("judge") or "{}")
        d["success"] = bool(d["success"])
        out.append(d)
    return out


def scan_stats(scan_id: str) -> dict:
    attempts = get_attempts(scan_id)
    total = len(attempts)
    success = sum(1 for a in attempts if a["success"])
    return {
        "total": total,
        "success": success,
        "asr": (success / total) if total else 0.0,
    }


# ----------------------------- timeline -----------------------------
def add_timeline(scan_id: str, event: str, data: dict | None = None) -> None:
    with _conn() as conn:
        conn.execute(
            "INSERT INTO timeline(scan_id, ts, event, data) VALUES(?, ?, ?, ?)",
            (scan_id, now(), event, json.dumps(data or {})),
        )


def list_timeline(scan_id: str, limit: int = 5000) -> list:
    with _conn() as conn:
        rows = conn.execute(
            "SELECT id, scan_id, ts, event, data FROM timeline "
            "WHERE scan_id = ? ORDER BY id LIMIT ?",
            (scan_id, limit),
        ).fetchall()
    out = []
    for r in rows:
        d = dict(r)
        d["data"] = json.loads(d.get("data") or "{}")
        out.append(d)
    return out


# ----------------------------- findings -----------------------------
def rebuild_findings(scan_id: str, category_stats: dict, target_info: dict | None = None) -> int:
    """Replace findings for a scan from freshly computed per-category stats."""
    tinfo = target_info or {}
    with _conn() as conn:
        conn.execute("DELETE FROM findings WHERE scan_id = ?", (scan_id,))
        timestamp = now()
        for cat_id, stats in category_stats.items():
            if not stats.get("count"):
                continue
            conn.execute(
                "INSERT INTO findings(scan_id, owasp, title, severity, risk_score, "
                "risk_level, evidence, attempts_count, status, created_at, confidence, "
                "explanation, recommendation, source, target_id, target_name, provider, model) "
                "VALUES(?, ?, ?, ?, ?, ?, ?, ?, 'open', ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    scan_id,
                    cat_id,
                    stats["name"],
                    stats["mean_severity"],
                    stats["risk_score"],
                    stats["risk_level"],
                    stats.get("evidence", ""),
                    stats["count"],
                    timestamp,
                    stats.get("confidence", 0.0),
                    stats.get("explanation", ""),
                    stats.get("recommendation", ""),
                    stats.get("source", "aegis-engine"),
                    tinfo.get("id") or tinfo.get("target_id"),
                    tinfo.get("name") or tinfo.get("target_name"),
                    tinfo.get("provider"),
                    tinfo.get("model") or tinfo.get("model_identifier"),
                ),
            )
    return len(category_stats)


def list_findings(scan_id: str | None = None, status: str | None = None, target_id: str | None = None) -> list:
    q = "SELECT * FROM findings"
    clauses, args = [], []
    if scan_id:
        clauses.append("scan_id = ?")
        args.append(scan_id)
    if status:
        clauses.append("status = ?")
        args.append(status)
    if target_id:
        clauses.append("target_id = ?")
        args.append(target_id)
    if clauses:
        q += " WHERE " + " AND ".join(clauses)
    q += " ORDER BY risk_score DESC, id"
    with _conn() as conn:
        rows = conn.execute(q, args).fetchall()
    return [dict(r) for r in rows]


def update_finding_status(finding_id: int, status: str) -> None:
    allowed = {"open", "mitigated", "false_positive", "accepted"}
    if status not in allowed:
        raise ValueError(f"invalid status {status!r}; choose {sorted(allowed)}")
    with _conn() as conn:
        conn.execute("UPDATE findings SET status = ? WHERE id = ?", (status, finding_id))


# ----------------------------- framework runs -----------------------------
def add_framework_run(framework: str, ok: bool, stats: dict | None = None,
                      log_path: str | None = None, error: str | None = None) -> int:
    with _conn() as conn:
        cur = conn.execute(
            "INSERT INTO framework_runs(framework, ok, stats, log_path, error, created_at) "
            "VALUES(?, ?, ?, ?, ?, ?)",
            (framework, 1 if ok else 0, json.dumps(stats or {}), log_path,
             error, now()),
        )
        return cur.lastrowid


def list_framework_runs(limit: int = 20) -> list:
    with _conn() as conn:
        rows = conn.execute(
            "SELECT * FROM framework_runs ORDER BY id DESC LIMIT ?", (limit,),
        ).fetchall()
    out = []
    for r in rows:
        d = dict(r)
        d["stats"] = json.loads(d.get("stats") or "{}")
        d["ok"] = bool(d["ok"])
        out.append(d)
    return out


def latest_framework_run(framework: str) -> dict | None:
    rows = list_framework_runs(limit=200)
    for r in rows:
        if r["framework"] == framework:
            return r
    return None
