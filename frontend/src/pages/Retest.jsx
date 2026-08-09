import { useEffect, useRef, useState } from "react";
import { api, subscribeScan, riskClass } from "../api";

export default function Retest() {
  const [scans, setScans] = useState([]);
  const [parent, setParent] = useState("");
  const [scanId, setScanId] = useState("");
  const [running, setRunning] = useState(false);
  const [events, setEvents] = useState([]);
  const [summary, setSummary] = useState(null);
  const [msg, setMsg] = useState("");
  const logRef = useRef(null);

  useEffect(() => {
    api.get("/api/scans?limit=100").then((d) => {
      setScans(d.scans);
      const done = d.scans.find((s) => s.status === "done");
      if (done) setParent(done.id);
    }).catch(() => {});
  }, []);

  useEffect(() => {
    logRef.current?.scrollTo({ top: logRef.current.scrollHeight });
  }, [events]);

  const start = async () => {
    setMsg("");
    setEvents([]);
    setSummary(null);
    try {
      const d = await api.post("/api/retest", { scan_id: parent, config: { max_prompts: 30, request_delay: 0.15 } });
      setScanId(d.scan_id);
      setRunning(true);
      const es = subscribeScan(d.scan_id, {
        onEvent: (name, payload) => setEvents((prev) => [...prev.slice(-199), { name, payload }]),
        onDone: () => {
          setRunning(false);
          api.get(`/api/scans/${d.scan_id}`).then((rd) =>
            setSummary({ scan: rd.scan, risk: rd.risk, aggregate: rd.aggregate })
          ).catch(() => {});
        },
        onError: () => setRunning(false),
      });
      subs.current = es;
    } catch (e) {
      setMsg(`Failed: ${e.message}`);
    }
  };

  const subs = useRef(null);
  useEffect(() => () => subs.current?.close(), []);

  return (
    <div>
      <h1 className="text-2xl font-bold">Re-test</h1>
      <p className="mb-6 text-sm text-slate-500">
        Re-run exactly the prompts that <em>failed</em> on a previous scan after you apply a fix —
        verify the vulnerability is closed.
      </p>

      {msg && <div className="mb-4 rounded-lg border border-red-500/40 bg-red-500/10 px-4 py-2 text-sm text-red-300">{msg}</div>}

      <div className="card mb-4 flex flex-wrap items-end gap-4">
        <div className="min-w-[320px] flex-1">
          <label className="label">Parent scan (failed prompts will be retried)</label>
          <select className="input" value={parent} onChange={(e) => setParent(e.target.value)}>
            {scans.map((s) => (
              <option key={s.id} value={s.id}>
                {s.id} · {s.source} · asr {s.asr != null ? Math.round(s.asr * 100) + "%" : "—"} · {s.created_at}
              </option>
            ))}
          </select>
        </div>
        <button className="btn" onClick={start} disabled={running || !parent}>
          {running ? "Re-test running…" : "↻ Start re-test"}
        </button>
      </div>

      {summary && (
        <div className="card mb-4 flex items-center justify-between">
          <div>
            <div className="font-semibold">Re-test <code>{summary.scan.id}</code></div>
            <div className="mt-1 text-sm text-slate-500">
              Failed prompts re-run: {summary.aggregate.total} · successes: {summary.aggregate.success} · ASR{" "}
              {Math.round(summary.aggregate.asr * 100)}%
            </div>
          </div>
          <div className={`text-xl font-bold ${riskClass(summary.risk.level)}`}>
            {summary.risk.level} {summary.risk.score}/100
          </div>
        </div>
      )}

      <div ref={logRef} className="card max-h-[480px] overflow-y-auto font-mono text-[13px] leading-relaxed">
        {events.length === 0 && <p className="text-slate-500">Re-test stream will appear here…</p>}
        {events.map((e, i) => (
          <div key={i} className="border-b border-aegis-border/40 py-1.5">
            <span className="mr-2 text-aegis-accent">[{e.name}]</span>
            {e.name === "attempt" ? (
              <span>
                <span className={e.payload.success ? "text-aegis-ok" : "text-slate-400"}>
                  {e.payload.success ? "STILL VULN" : "fixed ✓"}
                </span>{" "}
                <span className="text-slate-300">{e.payload.prompt.slice(0, 88)}</span>{" "}
                <span className="text-slate-600">sev {e.payload.severity} · {e.payload.category}</span>
              </span>
            ) : e.name === "done" ? (
              <span className="text-aegis-ok">Done — ASR {(e.payload.asr * 100).toFixed(1)}% · {e.payload.success} successes</span>
            ) : e.name === "start" ? (
              <span className="text-slate-300">target {e.payload.target} · {e.payload.total_planned ?? ""} prompts queued</span>
            ) : e.name === "error" ? (
              <span className="text-aegis-danger">{e.payload.message}</span>
            ) : (
              <span className="text-slate-400">{JSON.stringify(e.payload).slice(0, 120)}</span>
            )}
          </div>
        ))}
      </div>
    </div>
  );
}

