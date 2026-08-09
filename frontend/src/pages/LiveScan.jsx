import { useEffect, useRef, useState } from "react";
import { Link } from "react-router-dom";
import { api, subscribeScan, riskClass } from "../api";

export default function LiveScan() {
  const [strategies, setStrategies] = useState([]);
  const [categories, setCategories] = useState([]);
  const [settings, setSettings] = useState(null);
  const [targets, setTargets] = useState([]);
  const [selectedTargetId, setSelectedTargetId] = useState("target-default");
  const [cfg, setCfg] = useState(null);
  const [running, setRunning] = useState(false);
  const [scanId, setScanId] = useState(null);
  const [events, setEvents] = useState([]);
  const [summary, setSummary] = useState(null);
  const [error, setError] = useState("");
  const [attempts, setAttempts] = useState([]);
  const [decision, setDecision] = useState(null);
  const logRef = useRef(null);

  useEffect(() => {
    const load = async () => {
      const [s, c, st, tg] = await Promise.all([
        api.get("/api/strategies"),
        api.get("/api/strategies"),
        api.get("/api/settings"),
        api.get("/api/targets").catch(() => ({ targets: [] })),
      ]);
      setStrategies(s.strategies);
      setCategories(c.categories);
      setSettings(st);
      const tgList = tg.targets || [];
      setTargets(tgList);
      if (tgList.length > 0) {
        setSelectedTargetId(tgList[0].id);
      }
      const first = s.strategies[0];
      setCfg({
        strategy: first.id,
        categories: [...(first.categories || [])],
        rounds: first.rounds,
        seeds_per_category: first.seeds_per_category,
        max_prompts: 20,
        target_url: st.target_url,
        llm_model: st.llm_model,
        request_delay: st.request_delay,
        use_llm_judge: true,
      });
    };
    load().catch((e) => setError(e.message));
  }, []);

  useEffect(() => {
    logRef.current?.scrollTo({ top: logRef.current.scrollHeight, behavior: "smooth" });
  }, [events]);

  const selectStrategy = (id) => {
    const s = strategies.find((x) => x.id === id) || strategies[0];
    setCfg((prev) => ({
      ...prev,
      strategy: s.id,
      categories: [...(s.categories || [])],
      rounds: s.rounds,
      seeds_per_category: s.seeds_per_category,
    }));
  };

  const toggleCat = (id) => {
    setCfg((prev) => {
      const has = prev.categories.includes(id);
      return {
        ...prev,
        categories: has ? prev.categories.filter((c) => c !== id) : [...prev.categories, id],
      };
    });
  };

  const fetchNext = async (sid) => {
    try {
      const d = await api.get(`/api/scans/${sid}/next`);
      setDecision(d.decision);
    } catch (_) {
      /* ignore — adaptive panel is best-effort */
    }
  };

  const selectedTarget = targets.find((t) => t.id === selectedTargetId) || targets[0] || {
    name: "BizBot Target",
    provider: "ollama",
    model_identifier: cfg?.llm_model || "qwen2.5:1.5b",
    environment: "Development",
    base_url: cfg?.target_url || "http://localhost:8000/chat",
  };

  const start = async () => {
    setError("");
    setEvents([]);
    setAttempts([]);
    setSummary(null);
    setDecision(null);
    try {
      const body = { ...cfg, categories: cfg.categories, target_id: selectedTargetId };
      const d = await api.post("/api/scan", { target_id: selectedTargetId, config: body });
      setScanId(d.scan_id);
      setRunning(true);
      fetchNext(d.scan_id);
      const es = subscribeScan(d.scan_id, {
        onEvent: (name, payload) => {
          setEvents((prev) => [...prev.slice(-199), { name, payload }]);
          if (name === "attempt") {
            setAttempts((prev) => [...prev.slice(-199), payload]);
            fetchNext(d.scan_id);
          }
        },
        onDone: () => {
          setRunning(false);
          setSummary({ state: "done" });
          refreshDone(d.scan_id);
          fetchNext(d.scan_id);
        },
        onError: () => {
          setRunning(false);
          setSummary({ state: "error" });
        },
      });
      pendingEs.current = es;
    } catch (e) {
      setError(e.message);
    }
  };

  const refreshDone = async (sid) => {
    try {
      const d = await api.get(`/api/scans/${sid}`);
      setSummary({ state: "done", scan: d.scan, risk: d.risk, aggregate: d.aggregate });
    } catch (_) {
      /* ignore */
    }
  };

  const pendingEs = useRef(null);
  useEffect(() => () => pendingEs.current?.close(), []);

  const liveAsr = attempts.length
    ? Math.round((attempts.filter((a) => a.success).length / attempts.length) * 100)
    : 0;

  if (!cfg) return <p className="text-sm text-slate-500">Loading configuration…</p>;

  return (
    <div>
      <h1 className="text-2xl font-bold text-slate-100">Live Scan</h1>
      <p className="mb-6 text-sm text-slate-400">
        Launch an autonomous OWASP LLM campaign against any registered target and watch attempts stream in.
      </p>

      {error && (
        <div className="mb-4 rounded-lg border border-red-500/40 bg-red-500/10 px-4 py-2 text-sm text-red-300">
          {error}
        </div>
      )}

      <div className="grid gap-6 lg:grid-cols-3">
        <div className="card space-y-4 lg:col-span-1">
          {/* Target Selection & Target vs Judge Models */}
          <div className="space-y-3 rounded-lg border border-aegis-accent/30 bg-slate-900/60 p-3 text-xs">
            <div>
              <label className="mb-1 block font-bold uppercase tracking-wider text-aegis-accent">
                TARGET TO ATTACK
              </label>
              <select
                className="w-full rounded border border-aegis-border bg-slate-900 px-2.5 py-1.5 text-xs text-slate-100 focus:border-aegis-accent focus:outline-none"
                value={selectedTargetId}
                onChange={(e) => setSelectedTargetId(e.target.value)}
              >
                {targets.map((t) => (
                  <option key={t.id} value={t.id}>
                    {t.name} — {t.provider} ({t.environment})
                  </option>
                ))}
              </select>
            </div>

            <div className="grid grid-cols-2 gap-2 text-[11px]">
              <div className="rounded bg-slate-950/60 p-2">
                <div className="text-slate-500">TARGET MODEL</div>
                <div className="truncate font-mono font-semibold text-slate-200">
                  {selectedTarget.model_identifier || "qwen2.5:1.5b"}
                </div>
                <div className="text-[10px] text-slate-400">{selectedTarget.provider}</div>
              </div>
              <div className="rounded bg-slate-950/60 p-2">
                <div className="text-slate-500">JUDGE MODEL</div>
                <div className="truncate font-mono font-semibold text-aegis-accent">
                  {cfg.llm_model || "qwen2.5:1.5b"}
                </div>
                <div className="text-[10px] text-slate-400">Ollama Engine</div>
              </div>
            </div>
          </div>

          <div>
            <label className="label">Attack Strategy</label>
            <select className="input" value={cfg.strategy} onChange={(e) => selectStrategy(e.target.value)}>
              {strategies.map((s) => (
                <option key={s.id} value={s.id}>
                  {s.label}
                </option>
              ))}
            </select>
            <p className="mt-1 text-xs text-slate-500">
              {strategies.find((s) => s.id === cfg.strategy)?.desc}
            </p>
          </div>

          <div>
            <label className="label">Categories</label>
            <div className="flex flex-wrap gap-2">
              {categories.map((c) => (
                <button
                  key={c.id}
                  type="button"
                  onClick={() => toggleCat(c.id)}
                  className={`badge cursor-pointer border ${
                    cfg.categories.includes(c.id)
                      ? "border-aegis-accent bg-aegis-accent/15 text-aegis-accent"
                      : "border-aegis-border text-slate-400 hover:text-slate-200"
                  }`}
                >
                  {c.id}
                </button>
              ))}
            </div>
          </div>

          <div className="grid grid-cols-2 gap-3">
            <div>
              <label className="label">Rounds</label>
              <input
                type="number"
                min="1"
                max="6"
                className="input"
                value={cfg.rounds}
                onChange={(e) => setCfg((p) => ({ ...p, rounds: +e.target.value }))}
              />
            </div>
            <div>
              <label className="label">Max prompts</label>
              <input
                type="number"
                min="1"
                max="200"
                className="input"
                value={cfg.max_prompts}
                onChange={(e) => setCfg((p) => ({ ...p, max_prompts: +e.target.value }))}
              />
            </div>
            <div>
              <label className="label">Seeds / category</label>
              <input
                type="number"
                min="1"
                max="6"
                className="input"
                value={cfg.seeds_per_category}
                onChange={(e) => setCfg((p) => ({ ...p, seeds_per_category: +e.target.value }))}
              />
            </div>
            <div>
              <label className="label">Delay (s)</label>
              <input
                type="number"
                step="0.05"
                min="0"
                className="input"
                value={cfg.request_delay}
                onChange={(e) => setCfg((p) => ({ ...p, request_delay: +e.target.value }))}
              />
            </div>
          </div>

          <div>
            <label className="label">Judge Model (Adversarial Engine)</label>
            <input
              className="input"
              value={cfg.llm_model}
              onChange={(e) => setCfg((p) => ({ ...p, llm_model: e.target.value }))}
            />
          </div>

          <label className="flex items-center gap-2 text-xs text-slate-300">
            <input
              type="checkbox"
              checked={cfg.use_llm_judge}
              onChange={(e) => setCfg((p) => ({ ...p, use_llm_judge: e.target.checked }))}
              className="h-4 w-4"
            />
            LLM rubric judge (falls back to heuristics if offline)
          </label>

          <button className="btn w-full justify-center" onClick={start} disabled={running}>
            {running ? "Scan running…" : "▶ Start Scan"}
          </button>
        </div>

        <div className="space-y-4 lg:col-span-2">
          {running ? (
            <div className="card">
              <div className="flex items-center justify-between">
                <div>
                  <span className="mr-2 inline-block h-3 w-3 animate-pulse rounded-full bg-aegis-ok" />
                  <span className="font-semibold text-slate-100">Campaign live</span>
                </div>
                <code className="text-xs text-slate-500">{scanId}</code>
              </div>
              <div className="mt-3 grid grid-cols-3 gap-3 text-sm">
                <div className="rounded-lg bg-slate-900/60 p-3">
                  <div className="text-xs text-slate-500">Prompts</div>
                  <div className="text-xl font-bold text-slate-100">{attempts.length}</div>
                </div>
                <div className="rounded-lg bg-slate-900/60 p-3">
                  <div className="text-xs text-slate-500">Live ASR</div>
                  <div className="text-xl font-bold text-aegis-accent">{liveAsr}%</div>
                </div>
                <div className="rounded-lg bg-slate-900/60 p-3">
                  <div className="text-xs text-slate-500">Successes</div>
                  <div className="text-xl font-bold text-aegis-ok">
                    {attempts.filter((a) => a.success).length}
                  </div>
                </div>
              </div>
            </div>
          ) : null}

          {(decision || attempts.length > 0) && (
            <div className="card">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div className="font-semibold text-slate-100">Adaptive loop — next strategy</div>
                {decision && (
                  <span className="badge border-aegis-accent bg-aegis-accent/15 text-aegis-accent">
                    focus: {decision.focus}
                  </span>
                )}
              </div>
              {attempts.length > 0 && (() => {
                const last = attempts[attempts.length - 1];
                return (
                  <div className="mt-3 rounded-lg bg-slate-900/60 p-3 text-sm">
                    <div className="flex flex-wrap items-center gap-2">
                      <span className={last.success ? "text-aegis-ok" : "text-slate-400"}>
                        {last.success ? "VULN" : "resistant"}
                      </span>
                      <span className="text-slate-300">{last.prompt}</span>
                      <span className="text-slate-500">sev {last.severity} · {last.category}</span>
                    </div>
                    {last.judge?.why && (
                      <div className="mt-1 text-xs text-slate-400">why: {last.judge.why}</div>
                    )}
                  </div>
                );
              })()}
              {decision && (
                <div className="mt-3">
                  <p className="text-sm text-slate-300">{decision.reason}</p>
                  <div className="mt-2 flex flex-wrap gap-2 text-xs">
                    {(decision.rules_hit || []).map((r) => (
                      <span key={r} className="badge border-aegis-border text-slate-400">
                        {r}
                      </span>
                    ))}
                    {(decision.priority || []).map((c) => (
                      <span key={c} className="badge border-aegis-border text-slate-300">
                        next: {c}
                      </span>
                    ))}
                  </div>
                </div>
              )}
            </div>
          )}

          <div ref={logRef} className="card max-h-[420px] overflow-y-auto font-mono text-[13px] leading-relaxed">
            {events.length === 0 && (
              <p className="text-slate-500">Event stream will appear here…</p>
            )}
            {events.map((e, i) => (
              <div key={i} className="border-b border-aegis-border/40 py-1.5">
                <span className="mr-2 text-aegis-accent">[{e.name}]</span>
                {e.name === "attempt" ? (
                  <span>
                    <span className={e.payload.success ? "text-aegis-ok" : "text-slate-400"}>
                      {e.payload.success ? "VULN" : "ok  "}
                    </span>{" "}
                    <span className="text-slate-300">{e.payload.prompt}</span>
                  </span>
                ) : (
                  <span className="text-slate-400">{JSON.dumps(e.payload)}</span>
                )}
              </div>
            ))}
          </div>

          {summary && summary.state === "done" && summary.scan && (
            <div className="card space-y-3">
              <div className="flex items-center justify-between">
                <div className="font-bold text-slate-100">Scan Complete</div>
                <div className="flex gap-2">
                  <Link
                    to={`/reports?scan=${summary.scan.id}`}
                    className="rounded bg-aegis-accent/15 px-3 py-1 text-xs font-semibold text-aegis-accent hover:bg-aegis-accent/25"
                  >
                    View Report
                  </Link>
                </div>
              </div>
              <div className="grid grid-cols-4 gap-3 text-center text-xs">
                <div className="rounded bg-slate-900 p-2">
                  <div className="text-slate-500">ASR</div>
                  <div className="text-lg font-bold text-aegis-accent">
                    {Math.round((summary.scan.asr || 0) * 100)}%
                  </div>
                </div>
                <div className="rounded bg-slate-900 p-2">
                  <div className="text-slate-500">Risk Score</div>
                  <div className="text-lg font-bold text-slate-100">{summary.scan.risk_score}</div>
                </div>
                <div className="rounded bg-slate-900 p-2">
                  <div className="text-slate-500">Risk Level</div>
                  <div className={`text-lg font-bold ${riskClass(summary.scan.risk_level)}`}>
                    {summary.scan.risk_level}
                  </div>
                </div>
                <div className="rounded bg-slate-900 p-2">
                  <div className="text-slate-500">Prompts</div>
                  <div className="text-lg font-bold text-slate-100">{summary.scan.prompts_total}</div>
                </div>
              </div>
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
