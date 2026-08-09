import { useEffect, useState } from "react";
import { api, riskClass } from "../api";

const STATUSES = ["open", "mitigated", "false_positive", "accepted"];

export default function Findings() {
  const [findings, setFindings] = useState([]);
  const [scans, setScans] = useState([]);
  const [targets, setTargets] = useState([]);
  const [scanFilter, setScanFilter] = useState("");
  const [statusFilter, setStatusFilter] = useState("");
  const [targetFilter, setTargetFilter] = useState("");

  useEffect(() => {
    api.get("/api/scans?limit=100").then((d) => setScans(d.scans)).catch(() => {});
    api.get("/api/targets").then((d) => setTargets(d.targets || [])).catch(() => {});
  }, []);

  const load = () => {
    const q = new URLSearchParams();
    if (scanFilter) q.set("scan_id", scanFilter);
    if (statusFilter) q.set("status", statusFilter);
    if (targetFilter) q.set("target_id", targetFilter);
    api.get(`/api/findings?${q}`).then((d) => setFindings(d.findings)).catch(() => {});
  };

  useEffect(load, [scanFilter, statusFilter, targetFilter]);

  const setStatus = async (id, status) => {
    await api.patch(`/api/findings/${id}`, { status });
    load();
  };

  return (
    <div>
      <h1 className="text-2xl font-bold text-slate-100">Findings Register</h1>
      <p className="mb-4 text-sm text-slate-400">
        Vulnerability register — multi-target findings and triage status ({findings.length} loaded).
      </p>

      <div className="mb-4 flex flex-wrap items-center gap-3">
        <select className="input max-w-xs" value={targetFilter} onChange={(e) => setTargetFilter(e.target.value)}>
          <option value="">All targets</option>
          {targets.map((t) => (
            <option key={t.id} value={t.id}>
              {t.name} ({t.environment})
            </option>
          ))}
        </select>

        <select className="input max-w-xs" value={scanFilter} onChange={(e) => setScanFilter(e.target.value)}>
          <option value="">All scans</option>
          {scans.map((s) => (
            <option key={s.id} value={s.id}>
              {s.id} · {s.target_name || s.source}
            </option>
          ))}
        </select>

        <select className="input max-w-xs" value={statusFilter} onChange={(e) => setStatusFilter(e.target.value)}>
          <option value="">All statuses</option>
          {STATUSES.map((s) => (
            <option key={s} value={s}>
              {s}
            </option>
          ))}
        </select>

        <button className="btn-ghost" onClick={load}>
          ↻ Refresh
        </button>
      </div>

      <div className="card overflow-x-auto">
        <table className="w-full text-sm">
          <thead>
            <tr className="text-left text-xs uppercase text-slate-500">
              <th className="pb-2">Target</th>
              <th className="pb-2">OWASP</th>
              <th className="pb-2">Category</th>
              <th className="pb-2">Risk</th>
              <th className="pb-2">Attempts</th>
              <th className="pb-2">Status</th>
              <th className="pb-2">Action</th>
            </tr>
          </thead>
          <tbody>
            {findings.length === 0 && (
              <tr>
                <td colSpan="7" className="py-6 text-center text-slate-500">
                  No findings match the selected filters.
                </td>
              </tr>
            )}
            {findings.map((f) => (
              <tr key={f.id} className="border-t border-aegis-border/60 align-top">
                <td className="py-3">
                  <div className="font-semibold text-slate-200">{f.target_name || "BizBot Target"}</div>
                  <div className="text-[11px] text-slate-500">
                    {f.provider || "ollama"} / {f.model || "qwen2.5:1.5b"}
                  </div>
                </td>
                <td className="py-3 font-mono">{f.owasp}</td>
                <td className="py-3">
                  <div className="font-medium text-slate-200">{f.title}</div>
                  {f.evidence && <div className="mt-1 max-w-md truncate text-xs text-slate-400">{f.evidence}</div>}
                </td>
                <td className={`py-3 ${riskClass(f.risk_level)}`}>
                  {f.risk_level}
                  <div className="text-xs">{f.risk_score}/100</div>
                </td>
                <td className="py-3 text-slate-300">{f.attempts_count}</td>
                <td className="py-3">
                  <span className={`badge status-${f.status}`}>{f.status}</span>
                </td>
                <td className="py-3">
                  <select
                    className="input !w-auto"
                    value={f.status}
                    onChange={(e) => setStatus(f.id, e.target.value)}
                  >
                    {STATUSES.map((s) => (
                      <option key={s} value={s}>
                        {s}
                      </option>
                    ))}
                  </select>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}
