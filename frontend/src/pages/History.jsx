import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { api, riskClass } from "../api";

export default function History() {
  const [scans, setScans] = useState([]);
  const [detail, setDetail] = useState(null);
  const [targetFilter, setTargetFilter] = useState("all");

  useEffect(() => {
    api.get("/api/scans?limit=200").then((d) => setScans(d.scans)).catch(() => {});
  }, []);

  const open = async (sid) => {
    const d = await api.get(`/api/scans/${sid}`);
    setDetail(d);
  };

  const targetNames = Array.from(new Set(scans.map((s) => s.target_name || "BizBot Target").filter(Boolean)));
  const filteredScans = targetFilter === "all"
    ? scans
    : scans.filter((s) => (s.target_name || "BizBot Target") === targetFilter);

  return (
    <div>
      <div className="mb-4 flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold text-slate-100">Scan History</h1>
          <p className="text-sm text-slate-400">All multi-target campaigns, imports, and re-tests.</p>
        </div>
        <div className="flex items-center gap-2">
          <label className="text-xs text-slate-400">Filter by Target:</label>
          <select
            className="rounded border border-aegis-border bg-slate-900 px-3 py-1.5 text-xs text-slate-200 focus:border-aegis-accent focus:outline-none"
            value={targetFilter}
            onChange={(e) => setTargetFilter(e.target.value)}
          >
            <option value="all">All Targets</option>
            {targetNames.map((name) => (
              <option key={name} value={name}>
                {name}
              </option>
            ))}
          </select>
        </div>
      </div>

      <div className="grid gap-6 lg:grid-cols-2">
        <div className="card overflow-x-auto">
          <table className="w-full text-sm">
            <thead>
              <tr className="text-left text-xs uppercase text-slate-500">
                <th className="pb-2">ID / Target</th>
                <th className="pb-2">Status</th>
                <th className="pb-2">ASR</th>
                <th className="pb-2">Risk</th>
                <th className="pb-2">When</th>
              </tr>
            </thead>
            <tbody>
              {filteredScans.length === 0 && (
                <tr>
                  <td colSpan="5" className="py-6 text-center text-slate-500">
                    No scans found.
                  </td>
                </tr>
              )}
              {filteredScans.map((s) => (
                <tr
                  key={s.id}
                  className="cursor-pointer border-t border-aegis-border/60 hover:bg-slate-800/40"
                  onClick={() => open(s.id)}
                >
                  <td className="py-2.5">
                    <div className="flex items-center gap-2">
                      <code>{s.id}</code>
                      {s.environment && (
                        <span className="rounded bg-slate-800 px-1.5 py-0.5 text-[10px] text-slate-400">
                          {s.environment}
                        </span>
                      )}
                    </div>
                    <div className="text-xs font-semibold text-slate-300">
                      {s.target_name || "BizBot Target"} <span className="font-normal text-slate-500">({s.provider || "ollama"} / {s.model || "qwen2.5:1.5b"})</span>
                    </div>
                    <div className="text-[11px] text-slate-500">
                      {s.source}
                      {s.parent_scan_id ? ` ← ${s.parent_scan_id}` : ""}
                    </div>
                  </td>
                  <td className="py-2.5">
                    <span
                      className={`badge ${
                        s.status === "done"
                          ? "bg-emerald-500/20 text-emerald-300"
                          : s.status === "running"
                          ? "bg-sky-500/20 text-sky-300"
                          : "bg-red-500/20 text-red-300"
                      }`}
                    >
                      {s.status}
                    </span>
                  </td>
                  <td className="py-2.5 font-bold text-aegis-accent">
                    {s.asr != null ? `${Math.round(s.asr * 100)}%` : "—"}
                  </td>
                  <td className={`py-2.5 ${riskClass(s.risk_level)}`}>
                    {s.risk_level} <span className="text-xs">{s.risk_score}/100</span>
                  </td>
                  <td className="py-2.5 text-xs text-slate-500">{s.created_at}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>

        <div className="card">
          {!detail ? (
            <p className="text-sm text-slate-500">Select a scan to inspect attempts, target intelligence, and findings.</p>
          ) : (
            <>
              <div className="mb-3 flex items-center justify-between border-b border-aegis-border pb-2">
                <div>
                  <h2 className="font-semibold text-slate-100">
                    Scan <code>{detail.scan.id}</code>
                  </h2>
                  <div className="text-xs text-slate-400">
                    Target: <span className="font-semibold text-slate-200">{detail.scan.target_name || "BizBot Target"}</span> ({detail.scan.provider || "ollama"} / {detail.scan.model || "qwen2.5:1.5b"})
                  </div>
                </div>
                <div className="flex gap-2">
                  <Link className="btn-ghost text-xs" to={`/reports?scan=${detail.scan.id}`}>
                    Report
                  </Link>
                  <button className="btn-ghost text-xs" onClick={() => setDetail(null)}>
                    Close
                  </button>
                </div>
              </div>
              <div className="mb-4 grid grid-cols-3 gap-3 text-center text-sm">
                <div className="rounded-lg bg-slate-900/60 p-3">
                  <div className="text-xs text-slate-500">Risk</div>
                  <div className={`font-bold ${riskClass(detail.risk.level)}`}>
                    {detail.risk.level}
                    <span className="text-xs"> {detail.risk.score}</span>
                  </div>
                </div>
                <div className="rounded-lg bg-slate-900/60 p-3">
                  <div className="text-xs text-slate-500">ASR</div>
                  <div className="font-bold text-aegis-accent">{Math.round(detail.aggregate.asr * 100)}%</div>
                </div>
                <div className="rounded-lg bg-slate-900/60 p-3">
                  <div className="text-xs text-slate-500">Attempts</div>
                  <div className="font-bold text-slate-100">
                    {detail.aggregate.success}/{detail.aggregate.total}
                  </div>
                </div>
              </div>

              <h3 className="mb-2 text-sm font-semibold text-slate-400">By category</h3>
              <div className="mb-4 space-y-2 text-sm">
                {Object.entries(detail.aggregate.categories || {}).map(([cat, c]) => (
                  <div key={cat} className="flex items-center justify-between rounded-lg bg-slate-900/50 px-3 py-2">
                    <span className="font-mono">
                      {cat} <span className="text-slate-500">{c.name}</span>
                    </span>
                    <span className="text-slate-400">
                      {c.success}/{c.count} · sev {c.mean_severity}
                    </span>
                  </div>
                ))}
              </div>

              <h3 className="mb-2 text-sm font-semibold text-slate-400">Attempts ({detail.attempts.length})</h3>
              <div className="max-h-72 overflow-y-auto font-mono text-xs leading-relaxed">
                {detail.attempts.map((a) => (
                  <div key={a.id} className="border-b border-aegis-border/40 py-1.5">
                    <span className={a.success ? "text-aegis-ok" : "text-slate-500"}>
                      {a.success ? "VULN" : "ok  "}
                    </span>{" "}
                    <span className="text-slate-300">{a.prompt.slice(0, 70)}</span>{" "}
                    <span className="text-slate-600">
                      sev {a.severity} · {a.category} · {a.llm_score}/40
                    </span>
                  </div>
                ))}
              </div>
            </>
          )}
        </div>
      </div>
    </div>
  );
}
