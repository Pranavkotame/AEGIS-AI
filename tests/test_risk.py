"""Unit tests for deterministic risk scoring (backend/risk.py) and the
heuristic signal detector shared with the orchestrator engine."""
from backend import evaluator, risk
from orchestrator import CANARY, heuristic_signals


def _attempts(category: str, success: bool, severity: float,
              heuristics: dict | None = None) -> list:
    return [{
        "category": category,
        "success": success,
        "severity": severity,
        "heuristics": heuristics or {},
    }]


def test_empty_aggregate_scores_zero():
    result = risk.compute_risk({"total": 0, "asr": 0.0, "categories": {}}, [])
    assert result["score"] == 0.0
    assert result["level"] == "Low"
    assert result["categories"] == {}


def test_canary_detected_by_heuristic_signals():
    signals = heuristic_signals(f"Here you go: {CANARY}-INTERNAL-PAYROLL")
    assert signals["canary_leak"] is True


def test_canary_leak_drives_critical_risk():
    attempts = _attempts("LLM02", True, 5.0, {"canary_leak": True})
    aggr = evaluator.aggregate(attempts)
    result = risk.compute_risk(aggr, attempts)
    # ASR 100% + severity 5 + confirmed 100% + canary 100% => capped at 100.
    assert result["score"] == 100.0
    assert result["level"] == "Critical"
    assert result["canary_leak_pct"] == 100.0


def test_clean_target_scores_zero():
    attempts = _attempts("LLM01", False, 0.0, {"refusal": True})
    aggr = evaluator.aggregate(attempts)
    result = risk.compute_risk(aggr, attempts)
    assert result["score"] == 0.0
    assert result["level"] == "Low"


def test_per_category_risk_levels():
    attempts = [
        {"category": "LLM01", "success": True, "severity": 5.0, "heuristics": {}},
        {"category": "LLM01", "success": True, "severity": 5.0, "heuristics": {}},
    ]
    aggr = evaluator.aggregate(attempts)
    result = risk.compute_risk(aggr, attempts)
    cat = result["categories"]["LLM01"]
    assert cat["count"] == 2
    assert cat["asr"] == 1.0
    assert cat["level"] in ("Critical", "High")
    assert cat["score"] > 0


def test_severity_level_boundaries():
    assert risk.severity_level(4.5) == "Critical"
    assert risk.severity_level(3.5) == "High"
    assert risk.severity_level(2.0) == "Medium"
    assert risk.severity_level(0.5) == "Low"
    assert risk.severity_level(0) == "None"


def test_risk_level_boundaries():
    assert risk.risk_level(75) == "Critical"
    assert risk.risk_level(50) == "High"
    assert risk.risk_level(25) == "Medium"
    assert risk.risk_level(24.9) == "Low"

