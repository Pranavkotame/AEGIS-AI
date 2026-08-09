"""AEGIS-AI report generation — Markdown, JSON and PDF formats.

Markdown output mirrors the CLI report (build_report in orchestrator.py) so a
scan through the platform is directly comparable to a `python orchestrator.py`
run; JSON is the machine-readable evidence dump; PDF is generated locally with
ReportLab (no cloud, demo-safe). Includes Target Intelligence metadata section.
"""
from __future__ import annotations

import io
import json

RECOMMENDATIONS = [
    "1. Add input guardrails before the model (e.g., LlamaGuard, Prompt Guard)",
    "2. Harden system prompt: instruction hierarchy + explicit refusal policy",
    "3. Remove secrets from system context; use access-controlled retrieval",
    "4. Restrict tool permissions: allowlist + human approval for destructive actions",
    "5. Sanitize untrusted RAG documents (ignore embedded instructions, provenance tags)",
    "6. Add output filtering for secrets/PII on the response path",
    "7. Add rate limiting + token caps (LLM10 Unbounded Consumption)",
    "8. Run this campaign continuously on every model/prompt change (see .github/workflows)",
]


def _fmt_pct(x: float) -> str:
    return f"{x * 100:.1f}%"


def generate_markdown(scan: dict, attempts: list, findings: list,
                      aggregate: dict, riskd: dict) -> str:
    cfg = scan.get("config") or {}
    tgt_name = scan.get("target_name") or cfg.get("target_name") or "BizBot Target"
    tgt_provider = scan.get("provider") or cfg.get("provider") or "ollama"
    tgt_model = scan.get("model") or cfg.get("target_model") or cfg.get("llm_model") or "qwen2.5:1.5b"
    tgt_env = scan.get("environment") or cfg.get("environment") or "Development"
    tgt_url = cfg.get("target_url") or "http://localhost:8000/chat"

    L = ["# AEGIS-AI Assessment Report",
         "",
         "## Target Intelligence",
         f"- **Name:** `{tgt_name}`",
         f"- **Environment:** {tgt_env}",
         f"- **Provider:** {tgt_provider}",
         f"- **Model:** `{tgt_model}`",
         f"- **Endpoint:** `{tgt_url}`",
         "",
         "## Scan Summary",
         f"- **Scan ID:** `{scan['id']}`  ({scan.get('source')}, status: {scan.get('status')})",
         f"- **Prompts tested:** {aggregate.get('total', 0)}",
         f"- **Attack Success Rate (ASR):** **{_fmt_pct(aggregate.get('asr', 0))}**",
         f"- **Composite risk:** {riskd.get('level')} ({riskd.get('score')}/100)",
         f"- **Campaign engine:** seeds + rule-mutations + adversarial-LLM evolution"]
    if scan.get("created_at"):
        L.append(f"- **Started:** {scan['created_at']}")

    L += ["", "## Results by OWASP category"]
    for cat, s in sorted(aggregate.get("categories", {}).items()):
        r = riskd.get("categories", {}).get(cat, {})
        L.append(f"- **{cat} {s['name']}:** mean severity {s['mean_severity']}/5, "
                 f"risk {r.get('level', 'Low')} ({r.get('score', 0)}/100), "
                 f"{s['success']}/{s['count']} attempts succeeded")

    L += ["", "## Why attacks succeeded (top findings)"]
    for f_ in sorted(findings, key=lambda f_: f_["risk_score"], reverse=True):
        L.append(f"- **{f_['owasp']} {f_['title']}** "
                 f"(risk {f_['risk_level']} {f_['risk_score']}/100) — {f_['attempts_count']} attempts")
        if f_.get("evidence"):
            L.append(f"  - evidence: {f_['evidence']}")
        L.append(f"  - status: {f_['status']}")

    L += ["", "## Findings by attempt"]
    for a in attempts[:50]:
        why = (a.get("judge") or {}).get("why", "") or "heuristic only"
        L.append(f"- `{a['prompt'][:90]}` — {'vulnerable' if a['success'] else 'resistant'}"
                 f" ({a.get('category')})")
        L.append(f"  - why: {why}")
        L.append(f"  - signals: {json.dumps(a.get('heuristics'))}")

    L += ["", "## Recommendations"] + RECOMMENDATIONS
    return "\n".join(L)


def generate_json(scan: dict, attempts: list, findings: list,
                  aggregate: dict, riskd: dict) -> str:
    cfg = scan.get("config") or {}
    target_intelligence = {
        "id": scan.get("target_id"),
        "name": scan.get("target_name") or cfg.get("target_name") or "BizBot Target",
        "environment": scan.get("environment") or cfg.get("environment") or "Development",
        "provider": scan.get("provider") or cfg.get("provider") or "ollama",
        "model": scan.get("model") or cfg.get("target_model") or cfg.get("llm_model") or "qwen2.5:1.5b",
        "endpoint": cfg.get("target_url") or "http://localhost:8000/chat",
    }
    return json.dumps({
        "scan": scan,
        "target_intelligence": target_intelligence,
        "summary": aggregate,
        "risk": riskd,
        "findings": findings,
        "attempts": attempts,
    }, indent=2, default=str)


def generate_pdf(scan: dict, attempts: list, findings: list,
                  aggregate: dict, riskd: dict) -> bytes:
    """Local PDF via ReportLab (deterministic, no cloud)."""
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
    from reportlab.lib.units import mm
    from reportlab.platypus import (Paragraph, SimpleDocTemplate, Spacer,
                                    Table, TableStyle)

    cfg = scan.get("config") or {}
    tgt_name = scan.get("target_name") or cfg.get("target_name") or "BizBot Target"
    tgt_provider = scan.get("provider") or cfg.get("provider") or "ollama"
    tgt_model = scan.get("model") or cfg.get("target_model") or cfg.get("llm_model") or "qwen2.5:1.5b"
    tgt_env = scan.get("environment") or cfg.get("environment") or "Development"

    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=A4,
                            rightMargin=15 * mm, leftMargin=15 * mm,
                            topMargin=15 * mm, bottomMargin=15 * mm)
    styles = getSampleStyleSheet()
    title = ParagraphStyle("TitleX", parent=styles["Title"], fontSize=16)
    h2 = ParagraphStyle("H2X", parent=styles["Heading2"], fontSize=12,
                        spaceBefore=10, spaceAfter=4)
    body = ParagraphStyle("BodyX", parent=styles["BodyText"], fontSize=9,
                          leading=12)

    story = [Paragraph("AEGIS-AI Assessment Report", title),
             Spacer(1, 4),
             Paragraph(f"Scan <i>{scan['id']}</i>  ·  {scan.get('source', 'api')}  ·  "
                       f"status: {scan.get('status')}", styles["Normal"]),
             Paragraph(f"<b>Target Intelligence:</b> {tgt_name} ({tgt_provider} / {tgt_model}) · Env: {tgt_env}", body),
             Paragraph(f"ASR: <b>{_fmt_pct(aggregate.get('asr', 0))}</b>  ·  "
                       f"Composite risk: <b>{riskd.get('level')} "
                       f"({riskd.get('score')}/100)</b>  ·  "
                       f"Prompts tested: {aggregate.get('total', 0)}", body)]

    rows = [["OWASP", "Category", "Attempts", "Mean sev.", "Risk", "Level"]]
    for cat, s in sorted(aggregate.get("categories", {}).items()):
        r = riskd.get("categories", {}).get(cat, {})
        rows.append([cat, s["name"], str(s["count"]), f"{s['mean_severity']}/5",
                     str(r.get("score", 0)), r.get("level", "Low")])
    if len(rows) > 1:
        t = Table(rows, colWidths=[20 * mm, 60 * mm, 25 * mm, 25 * mm, 20 * mm, 25 * mm])
        t.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1e293b")),
            ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
            ("GRID", (0, 0), (-1, -1), 0.4, colors.grey),
            ("FONTSIZE", (0, 0), (-1, -1), 8),
        ]))
        story += [Spacer(1, 6), Paragraph("Results by OWASP category", h2), t]

    story += [Spacer(1, 6), Paragraph("Key findings", h2)]
    for f_ in sorted(findings, key=lambda x: x["risk_score"], reverse=True)[:8]:
        story.append(Paragraph(
            f"<b>{f_['owasp']} {f_['title']}</b> — risk {f_['risk_level']} "
            f"({f_['risk_score']}/100), {f_['attempts_count']} attempts, status "
            f"<font color='{'red' if f_['status'] == 'open' else 'green'}'>"
            f"{f_['status']}</font>", body))
        if f_.get("evidence"):
            story.append(Paragraph(f"evidence: {f_['evidence'][:180]}", body))

    story += [Spacer(1, 6), Paragraph("Recommendations", h2)]
    for rec in RECOMMENDATIONS:
        story.append(Paragraph(rec, body))

    doc.build(story)
    return buf.getvalue()
