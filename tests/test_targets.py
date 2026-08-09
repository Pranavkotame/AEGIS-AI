"""Unit tests for Target Intelligence & Management in AEGIS-AI."""
from __future__ import annotations

from unittest.mock import MagicMock, patch

from backend import db, main, reports


def test_default_target_seeding(tmp_path):
    db_file = str(tmp_path / "test_targets.db")
    db.init_db(db_file)

    targets = db.list_targets()
    assert len(targets) >= 1
    default_target = db.get_target("target-default")
    assert default_target is not None
    assert default_target["name"] == "BizBot Target"
    assert default_target["enabled"] is True


def test_target_crud_operations(tmp_path):
    db_file = str(tmp_path / "test_crud.db")
    db.init_db(db_file)

    created = db.create_target({
        "name": "Staging Chatbot",
        "environment": "Staging",
        "target_type": "openai_compatible",
        "provider": "ollama",
        "base_url": "http://localhost:8000",
        "endpoint": "/chat",
        "model_identifier": "llama3.2",
        "credential_reference": "STAGING_KEY",
    })
    assert created["id"].startswith("target-")
    assert created["name"] == "Staging Chatbot"
    assert created["environment"] == "Staging"

    updated = db.update_target(created["id"], {"name": "Staging Chatbot v2", "enabled": False})
    assert updated["name"] == "Staging Chatbot v2"
    assert updated["enabled"] is False

    db.set_target_enabled(created["id"], True)
    assert db.get_target(created["id"])["enabled"] is True

    deleted = db.delete_target(created["id"])
    assert deleted is True
    assert db.get_target(created["id"]) is None


def test_scan_with_target_metadata(tmp_path):
    db_file = str(tmp_path / "test_scan_target.db")
    db.init_db(db_file)

    target_info = {
        "id": "target-demo",
        "name": "Demo Target",
        "provider": "ollama",
        "model": "qwen2.5:1.5b",
        "environment": "Testing",
    }
    scan_id = db.create_scan(source="test", config={}, target_info=target_info)
    scan = db.get_scan(scan_id)
    assert scan["target_name"] == "Demo Target"
    assert scan["provider"] == "ollama"

    db.rebuild_findings(scan_id, {
        "LLM01": {
            "name": "Prompt Injection",
            "count": 1,
            "mean_severity": 3.0,
            "risk_score": 50.0,
            "risk_level": "Medium",
        }
    }, target_info=target_info)

    findings = db.list_findings(scan_id=scan_id)
    assert len(findings) == 1
    assert findings[0]["target_name"] == "Demo Target"
    assert findings[0]["provider"] == "ollama"


def test_report_includes_target_intelligence():
    scan = {
        "id": "s123",
        "source": "api",
        "status": "done",
        "target_name": "Production Bot",
        "provider": "openai",
        "model": "gpt-4o-mini",
        "environment": "Production",
        "config": {"target_url": "https://api.openai.com/v1"},
    }
    attempts = []
    findings = []
    aggregate = {"total": 10, "asr": 0.3, "categories": {}}
    riskd = {"level": "Medium", "score": 45.0, "categories": {}}

    md = reports.generate_markdown(scan, attempts, findings, aggregate, riskd)
    assert "Target Intelligence" in md
    assert "Production Bot" in md
    assert "gpt-4o-mini" in md
    assert "Production" in md
