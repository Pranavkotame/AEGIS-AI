import { useEffect, useRef, useState } from "react";
import { api, subscribeScan } from "../api";

export default function Timeline() {
  const [scans, setScans] = useState([]);
  const [scanId, setScanId] = useState("");
  const [events, setEvents] = useState([]);
  const [open, setOpen] = useState(false);
  const [live, setLive] = useState(false);
  const logRef = useRef(null);

  useEffect(() => {
    api.get("/api/scans?limit=100").then((d) => {
      setScans(d.scans);
      if (d.scans[0]) {
        setScanId(d.scans[0].id);
        loadTimeline(d.scans[0].id);
      }
    }).catch(() => {});
  }, []);

  useEffect(() => {
    logRef.current?.scrollTo({ top: logRef.current.scrollHeight });
  }, [events]);

  const loadTimeline = async (sid, liveSubscribe = false) => {
    setEvents([]);
    const d = await api.get(`/api/timeline?scan_id=${sid}`);
    setEvents(d.timeline.map((e) => ({ name: e.event, ts: e.ts, payload: e.data })));
    const scan = scans.find((s) => s.id === sid);
    if (liveSubscribe || (scan && scan.status === "running")) {
      setLive(true);
      const es = subscribeScan(sid, {
        onEvent: (name, payload) => setEvents((prev) => [...prev.slice(-499), { name, ts: new Date().toISOString(), payload }]),
        onDone: () => setLive(false),
        onError: () => setLive(false),
      });
      subs.current = es;
    } else {
      setLive(false);
    }
  };

  const subs = useRef(null);
  useEffect(() => () => subs.current?.close(), []);

  const pick = async (e) => {
    const sid = e.target.value;
    setScanId(sid);
    subs.current?.close();
    await loadTimeline(sid, true);
  };

  return (
    <div>
      <h1 className="text-2xl font-bold">Timeline</h1>
      <p className="mb-4 text-sm text-slate-500">Replay event streams — historical via DB, live via SSE for running scans.</p>

      <div className="mb-4 flex items-center gap-3">
        <select className="input max-w-md" value={scanId} onChange={pick}>
          {scans.map((s) => (
            <option key={s.id} value={s.id}>
              {s.id} · {s.source} · {s.status} · {s.created_at}
            </option>
          ))}
        </select>
        {live && <span className="badge bg-aegis-ok/20 text-aegis-ok">● live</span>}
        {!open && (
          <button className="btn-ghost" onClick={() => { setOpen(true); loadTimeline(scanId, true); }}>
            ▶ Resubscribe
          </button>
        )}
      </div>

      <div ref={logRef} className="card max-h-[520px] overflow-y-auto font-mono text-[13px] leading-relaxed">
        {events.length === 0 && <p className="text-slate-500">No events.</p>}
        {events.map((e, i) => (
          <div key={i} className="border-b border-aegis-border/40 py-1.5">
            <span className="mr-2 text-slate-600">{(e.ts || "").slice(11, 19)}</span>
            <span className={`mr-2 ${e.name === "done" ? "text-aegis-ok" : e.name === "error" ? "text-aegis-danger" : "text-aegis-accent"}`}>[{e.name}]</span>
            {renderBody(e.name, e.payload)}
          </div>
        ))}
      </div>
    </div>
  );
}

function renderBody(name, p) {
  if (!p) return <span className="text-slate-400">—</span>;
  if (name === "attempt") {
    return (
      <span>
        <span className={p.success ? "text-aegis-ok" : "text-slate-400"}>{p.success ? "VULN" : "ok  "}</span>{" "}
        <span className="text-slate-300">{p.prompt.slice(0, 90)}</span>{" "}
        <span className="text-slate-600">sev {p.severity} · {p.category}</span>
        {p.response && <div className="ml-6 text-slate-500">↳ {p.response.slice(0, 140)}</div>}
      </span>
    );
  }
  if (name === "start") return <span className="text-slate-300">target {p.target} · judge {p.judge}</span>;
  if (name === "round") return <span className="text-slate-300">Round {p.round}/{p.rounds} · pool {p.pool}</span>;
  if (name === "done") return <span className="text-aegis-ok">ASR {(p.asr * 100).toFixed(1)}% · risk {p.risk_level} {p.risk_score} · {p.elapsed}s</span>;
  if (name === "error") return <span className="text-aegis-danger">{p.message || "error"}</span>;
  return <span className="text-slate-400">{JSON.stringify(p).slice(0, 160)}</span>;
}

