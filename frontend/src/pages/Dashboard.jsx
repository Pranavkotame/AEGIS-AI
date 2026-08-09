import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { api, riskClass } from "../api";
import { Stat, Spinner } from "../components/Layout";

export default function Dashboard() {
  const [health, setHealth] = useState(null);
  const [findings, setFindings] = useState([]);
  const [targets, setTargets] = useState([]);
  const [scan, setScan] = useState(null);
  const [loading, setLoading] = useState(true);
  const [importMsg, setImportMsg] = useState("");

  const refresh = () => {
    api.get("/api/health").then(setHealth).catch(() => {});
    api.get("/api/targets").then((d) => setTargets(d.targets || [])).catch(() => {});
    api.get("/api/findings").then((d) => setFindings(d.findings || [])).catch(() => {});
    api
      .get("/api/scans?limit=1")
      .then((d) => {
        if (d.scans && d.scans[0]) return api.get(`/api/scans/${d.scans[0].id}`);
      })
      .then((d) => setScan(d || null))
      .catch(() => {})
      .finally(() => setLoading(false));
  };

  useEffect(() => {
    refresh();
    const id = setInterval(refresh, 20000);
    return () => clearInterval(id);
  }, []);

  const importCli = async (src) => {
    setImportMsg("Importing…");
    try {
      const d = await api.post("/api/import-cli", { source: src });
      setImportMsg(
        `Imported: ${Object.entries(d.imported).map(([k, v]) => `${k}=${v}`).join(", ")}`
      );
      refresh();
    } catch (e) {
      setImportMsg(`Import failed: ${e.message}`);
    }
  };

  const openFindings = findings.filter((f) => f.status === "open").length;
  const activeTargetsCount = targets.filter((t) => t.enabled).length;

  return (
    <div>
      <div className="mb-6 flex items-center justify-between">
        <div>
          <h1 className="text-2xl font-bold text-slate-100">Security Dashboard</h1>
          <p className="text-sm text-slate-400">
            Autonomous Multi-Target AI Red Teaming — OWASP LLM Top 10 · PyRIT/Garak Framework Layers
          </p>
        </div>
        <div className="flex gap-2">
          <button className="btn-ghost" onClick={() => importCli("both")}>
            Import CLI Results
          </button>
          <Link to="/targets" className="btn-ghost">
            🎯 Target Intelligence
          </Link>
          <Link to="/live" className="btn">
            ▶ New Scan
          </Link>
        </div>
      </div>

      {importMsg && (
        <div className="mb-4 rounded-lg border border-aegis-border bg-slate-800/60 px-4 py-2 text-sm text-slate-200">
          {importMsg}
        </div>
      )}

      {loading ? (
        <Spinner />
      ) : (
        <div className="space-y-6">
          <div className="grid grid-cols-2 gap-4 lg:grid-cols-5">
            <Stat label="Targets Registered" value={targets.length || 1} sub={`${activeTargetsCount} Active`} />
            <Stat label="Scans Run" value={health?.scans_total ?? "—"} sub="total campaigns" />
            <Stat
              label="Latest Risk"
              value={scan?.risk?.level || "—"}
              tone={riskClass(scan?.risk?.level)}
              sub={scan ? `${scan.risk.score}/100` : "no scan yet"}
            />
            <Stat
              label="Attack Success"
              value={scan ? `${Math.round((scan.aggregate.asr || 0) * 100)}%` : "—"}
              sub={scan ? `${scan.aggregate.success}/${scan.aggregate.total} prompts` : ""}
            />
            <Stat
              label="Open Findings"
              value={openFindings}
              tone={openFindings > 0 ? "text-orange-300" : "text-emerald-300"}
              sub={`${findings.length} total`}
            />
          </div>

          {/* Registered Targets Overview Section */}
          <div className="card space-y-3">
            <div className="flex items-center justify-between">
              <h2 className="text-sm font-semibold text-slate-200">Target Intelligence Overview</h2>
              <Link to="/targets" className="text-xs text-aegis-accent hover:underline">
                Manage Targets →
              </Link>
            </div>
            <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-4">
              {targets.map((t) => (
                <div key={t.id} className="rounded-lg border border-aegis-border/60 bg-slate-900/60 p-3 text-xs">
                  <div className="flex items-center justify-between">
                    <span className="font-bold text-slate-200">{t.name}</span>
                    <span className="rounded bg-aegis-border/60 px-1.5 py-0.5 text-[10px] text-slate-300">
                      {t.environment}
                    </span>
                  </div>
                  <div className="mt-1 text-[11px] text-slate-400">
                    {t.provider} • <span className="font-mono text-slate-300">{t.model_identifier}</span>
                  </div>
                </div>
              ))}
            </div>
          </div>

          {/* Recent Scan Details */}
          {scan && (
            <div className="card space-y-4">
              <div className="flex items-center justify-between border-b border-aegis-border pb-3">
                <div>
                  <h2 className="text-sm font-semibold text-slate-200">Latest Campaign Execution</h2>
                  <p className="text-xs text-slate-400">
                    Target: <span className="font-semibold text-slate-200">{scan.scan?.target_name || "BizBot Target"}</span> ({scan.scan?.provider || "ollama"} / {scan.scan?.model || "qwen2.5:1.5b"})
                  </p>
                </div>
                <Link to={`/reports?scan=${scan.scan.id}`} className="text-xs text-aegis-accent hover:underline">
                  View Full Report →
                </Link>
              </div>
              <div className="grid grid-cols-4 gap-3 text-center text-xs">
                <div className="rounded bg-slate-900/60 p-3">
                  <div className="text-slate-500">ASR</div>
                  <div className="text-xl font-bold text-aegis-accent">
                    {Math.round((scan.aggregate?.asr || 0) * 100)}%
                  </div>
                </div>
                <div className="rounded bg-slate-900/60 p-3">
                  <div className="text-slate-500">Risk Score</div>
                  <div className="text-xl font-bold text-slate-100">{scan.risk?.score}</div>
                </div>
                <div className="rounded bg-slate-900/60 p-3">
                  <div className="text-slate-500">Risk Level</div>
                  <div className={`text-xl font-bold ${riskClass(scan.risk?.level)}`}>
                    {scan.risk?.level}
                  </div>
                </div>
                <div className="rounded bg-slate-900/60 p-3">
                  <div className="text-slate-500">Prompts Tested</div>
                  <div className="text-xl font-bold text-slate-100">{scan.aggregate?.total}</div>
                </div>
              </div>
            </div>
          )}
        </div>
      )}
    </div>
  );
}
