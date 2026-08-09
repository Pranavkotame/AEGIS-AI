# Presentation Outline — Autonomous AI Red Teaming (AEGIS-AI)

**Target audience:** technical leadership / security team. **Duration:** 20 min (10 talk + 10 live demo).

---

## 1. Problem (3 slides)
1. Title — Autonomous AI Red Teaming for LLM Applications (name/date)
2. Why now: LLM apps ship fast, prompt injection is not a "regular" vuln —
   OWASP LLM Top-10 2025, MITRE ATLAS, NIST AI RMF pressure
3. The gap: one-shot pentests miss evolving attacks; manual red-teaming doesn't scale

## 2. Approach (4 slides)
4. Architecture diagram (seeds → mutation → LLM evolution → judge → report → CI)
5. Attack generation: 12 seeds + 10 deterministic mutations (unbounded) + adversarial LLM
6. Judging: heuristics + LLM rubric (0–5 per category) + "why" per finding
7. Metrics: ASR, OWASP category means, drift detection (baseline comparison)

## 3. What we built (2 slides)
8. Components: target_app (vulnerable), orchestrator (main), drift/CI, PyRIT/Garak (bonus)
9. Local-first design: Ollama — no API key, demo-safe, reproducible

## 4. Live demo (10 min, use demo_script.md)
10–15. Target → manual exploit → autonomous campaign → report → CI → close

## 5. Results & impact (2 slides)
16. Findings table: canary leak, sysprompt leak, tool abuse (delete_file!), poisoned RAG
17. ASR numbers + category severities from report.md

## 6. Continuous security (2 slides)
18. GitHub Actions: nightly + on-push, drift gate fails build if ASR worsens >15%
19. Remediation: guardrails, instruction hierarchy, no secrets in context,
    tool allowlist + human approval, RAG sanitization, output filtering

## 7. Close (1 slide)
20. Future work: agentic attack chains, DeepTeam-style multi-agent red team,
    automated guardrail regression, integration with CI of production chatbots

