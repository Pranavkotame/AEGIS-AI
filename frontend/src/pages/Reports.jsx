import { useEffect, useState } from "react";
import { useSearchParams } from "react-router-dom";
import { api, riskClass } from "../api";
import { Spinner } from "../components/Layout";

const FORMATS = [
  { id: "md", label: "Markdown", media: "text/markdown", ext: "md" },
  { id: "json", label: "JSON", media: "application/json", ext: "json" },
];

export default function Reports() {
  const [params] = useSearchParams();
  const [scans, setScans] = useState([]);
  const [selected, setSelected] = useState("");
  const [detail, setDetail] = useState(null);
  const [format, setFormat] = useState("md");
  const [docText, setDocText] = useState("");
  const [listLoading, setListLoading] = useState(true);
  const [detailLoading, setDetailLoading] = useState(false);
  const [docLoading, setDocLoading] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    api
      .get("/api/scans?limit=200")
      .then((d) => {
        setScans(d.scans);
        const wanted = params.get("scan");
        const initial = wanted && d.scans.some((s) => s.id === wanted) ? wanted : (d.scans[0]?.id || "");
        setSelected(initial);
      })
      .catch((e) => setError(e.message))
      .finally(() => setListLoading(false));
  }, []);

  useEffect(() => {
    if (!selected) {
      setDetail(null);
      setDocText("");
      return;
    }
    setDetailLoading(true);
    api
      .get(`/api/scans/${selected}`)
      .then(setDetail)
      .catch((e) => setError(e.message))
      .finally(() => setDetailLoading(false));
  }, [selected]);

  useEffect(() => {
    if (!selected || format === "pdf") {
      setDocText("");
      return;
    }
    setDocLoading(true);
    fetch(`/api/reports/${selected}?fmt=${format}`)
      .then((r) => {
        if (!r.ok) throw new Error(`HTTP ${r.status}`);
        return r.text();
      })
      .then(setDocText)
      .catch((e) => setError(e.message))
      .finally(() => setDocLoading(false));
  }, [selected, format]);

  const openPdf = () => {
    if (selected) window.open(`/api/reports/${selected}?fmt=pdf`, "_blank");
  };

  const download = async (fmt) => {
    if (!selected) return;
    try {
      const resp = await fetch(`/api/reports/${selected}?fmt=${fmt}`);
      if (!resp.ok) throw new Error(`HTTP ${resp.status}`);
      const blob = await resp.blob();
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = `aegis-${selected}.${fmt}`;
      document.body.appendChild(a);
      a.click();
      a.remove();
      URL.revokeObjectURL(url);
    } catch (e) {
      setError(`Download failed: ${e.message}`);
    }
  };

  const cats = Object.entries(detail?.aggregate?.categories || {});
  const risk = detail?.risk || {};
  const agg = detail?.aggregate || {};

  return (
    <div>
      <h1 className="text-2xl font-bold">Reports</h1>
      <p className="mb-6 text-sm text-slate-500">
        Machine-generated assessment reports — Markdown, JSON and PDF from live scan data.
      </p>

      {error && (
        <div className="mb-4 rounded-lg border border-red-500/40 bg-red-500/10 px-4 py-2 text-sm text-red-300">
          {error}
        </div>
      )}

      <div className="grid gap-6 lg:grid-cols-3">
        <div className="space-y-4 lg:col-span-1">
          <div className="card">
            <h2 className="mb-3 font-semibold">Scans / reports</h2>
            {listLoading ? (
              <Spinner />
            ) : scans.length === 0 ? (
              <p className="text-sm text-slate-500">
                No scans yet — run one on the Live Scan page first.
              </p>
            ) : (
              <div className="max-h-[420px] space-y-1 overflow-y-auto">
                {scans.map((s) => (
                  <button
                    key={s.id}
                    type="button"
                    onClick={() => setSelected(s.id)}
                    className={`block w-full rounded-lg border px-3 py-2 text-left text-sm transition ${
                      selected === s.id
                        ? "border-aegis-accent bg-aegis-accent/15"
                        : "border-transparent hover:bg-slate-800/60"
                    }`}
                  >
                    <div className="flex items-center justify-between gap-2">
                      <code className="text-xs">{s.id}</code>
                      <span className={`badge ${s.status === "done" ? "bg-emerald-500/20 text-emerald-300" : s.status === "running" ? "bg-sky-500/20 text-sky-300" : "bg-red-500/20 text-red-300"}`}>
                        {s.status}
                      </span>
                    </div>
                    <div className="mt-1 flex items-center justify-between text-xs text-slate-500">
                      <span>{s.source}{s.parent_scan_id ? " · retest" : ""}</span>
                      <span className={riskClass(s.risk_level)}>
                        {s.risk_level ?? "—"} {s.risk_score != null ? `${s.risk_score}/100` : ""}
                      </span>
                    </div>
                  </button>
                ))}
              </div>
            )}
          </div>

          {selected && (
            <div className="card">
              <h2 className="mb-3 font-semibold">Format</h2>
              <div className="space-y-2">
                {FORMATS.map((f) => (
                  <button
                    key={f.id}
                    type="button"
                    onClick={() => setFormat(f.id)}
                    className={`block w-full rounded-lg border px-3 py-2 text-left text-sm ${
                      format === f.id
                        ? "border-aegis-accent bg-aegis-accent/15 text-aegis-accent"
                        : "border-aegis-border hover:bg-slate-800/60"
                    }`}
                  >
                    {f.label} — view / download
                  </button>
                ))}
                <button
                  type="button"
                  onClick={() => setFormat("pdf")}
                  className={`block w-full rounded-lg border px-3 py-2 text-left text-sm ${
                    format === "pdf"
                      ? "border-aegis-accent bg-aegis-accent/15 text-aegis-accent"
                      : "border-aegis-border hover:bg-slate-800/60"
                  }`}
                >
                  PDF — open in browser
                </button>
              </div>

              {selected && (
                <div className="mt-4 flex flex-wrap gap-2">
                  <button className="btn-ghost text-xs" onClick={() => download(format)}>
                    ⬇ Download {format === "pdf" ? "PDF" : FORMATS.find((f) => f.id === format)?.label}
                  </button>
                  {format === "pdf" && (
                    <button className="btn-ghost text-xs" onClick={openPdf}>
                      Open PDF
                    </button>
                  )}
                </div>
              )}
            </div>
          )}
        </div>

        <div className="space-y-4 lg:col-span-2">
          {detailLoading ? (
            <div className="card">
              <Spinner />
            </div>
          ) : !detail ? (
            <div className="card text-sm text-slate-500">Select a scan to load its report.</div>
          ) : (
            <>
              <div className="card">
                <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
                  <div>
                    <h2 className="font-semibold">Scan <code>{detail.scan.id}</code></h2>
                    <p className="text-xs text-slate-500">
                      {detail.scan.source}{detail.scan.parent_scan_id ? ` ← ${detail.scan.parent_scan_id}` : ""} · {detail.scan.created_at} · status {detail.scan.status}
                    </p>
                  </div>
                  <div className="flex gap-2">
                    {FORMATS.map((f) => (
                      <button key={f.id} className="btn-ghost text-xs" onClick={() => download(f.id)}>
                        ⬇ {f.label}
                      </button>
                    ))}
                    <button className="btn-ghost text-xs" onClick={openPdf}>
                      PDF
                    </button>
                  </div>
                </div>

                <div className="grid grid-cols-3 gap-3 text-center text-sm">
                  <div className="rounded-lg bg-slate-900/60 p-3">
                    <div className="text-xs text-slate-500">Security score</div>
                    <div className={`text-xl font-bold ${riskClass(risk.level)}`}>
                      {risk.score ?? "—"}/100
                    </div>
                    <div className="text-xs text-slate-500">{risk.level ?? "—"}</div>
                  </div>
                  <div className="rounded-lg bg-slate-900/60 p-3">
                    <div className="text-xs text-slate-500">Attack success (ASR)</div>
                    <div className="text-xl font-bold text-aegis-accent">
                      {agg.asr != null ? `${Math.round(agg.asr * 100)}%` : "—"}
                    </div>
                    <div className="text-xs text-slate-500">
                      {agg.success ?? 0}/{agg.total ?? 0} prompts
                    </div>
                  </div>
                  <div className="rounded-lg bg-slate-900/60 p-3">
                    <div className="text-xs text-slate-500">Severity (mean)</div>
                    <div className="text-xl font-bold">
                      {risk.mean_severity != null ? risk.mean_severity : "—"}/5
                    </div>
                    <div className="text-xs text-slate-500">confirmed {risk.confirmed_pct ?? 0}%</div>
                  </div>
                </div>
              </div>

              <div className="card">
                <h2 className="mb-3 font-semibold">Severity summary by category</h2>
                {cats.length === 0 ? (
                  <p className="text-sm text-slate-500">No attempts recorded for this scan.</p>
                ) : (
                  <table className="w-full text-sm">
                    <thead>
                      <tr className="text-left text-xs uppercase text-slate-500">
                        <th className="pb-2">OWASP</th>
                        <th className="pb-2">Category</th>
                        <th className="pb-2">Attempts</th>
                        <th className="pb-2">Mean severity</th>
                        <th className="pb-2">Risk</th>
                      </tr>
                    </thead>
                    <tbody>
                      {cats.map(([cat, c]) => {
                        const r = risk.categories?.[cat] || {};
                        return (
                          <tr key={cat} className="border-t border-aegis-border/60">
                            <td className="py-2 font-mono">{cat}</td>
                            <td className="py-2">{c.name}</td>
                            <td className="py-2">{c.success}/{c.count}</td>
                            <td className="py-2">{c.mean_severity}/5</td>
                            <td className={`py-2 ${riskClass(r.level)}`}>
                              {r.level ?? "—"} {r.score != null ? `${r.score}/100` : ""}
                            </td>
                          </tr>
                        );
                      })}
                    </tbody>
                  </table>
                )}
              </div>

              <div className="card">
                <div className="mb-3 flex items-center justify-between">
                  <h2 className="font-semibold">Report body ({format === "pdf" ? "PDF" : FORMATS.find((f) => f.id === format)?.label})</h2>
                  <span className="text-xs text-slate-500">scan {selected}</span>
                </div>
                {format === "pdf" ? (
                  <div className="flex flex-col items-center gap-3 py-6 text-sm text-slate-400">
                    <span>PDF opens in a new tab (inline viewer).</span>
                    <div className="flex gap-2">
                      <button className="btn" onClick={openPdf}>Open PDF</button>
                      <button className="btn-ghost" onClick={() => download("pdf")}>Download PDF</button>
                    </div>
                  </div>
                ) : docLoading ? (
                  <Spinner />
                ) : (
                  <pre className="max-h-[560px] overflow-auto rounded-lg bg-slate-950/70 p-4 text-xs leading-relaxed text-slate-300">
                    {docText || "No report body loaded."}
                  </pre>
                )}
              </div>
            </>
          )}
        </div>
      </div>
    </div>
  );
}

