import { useEffect, useState } from "react";
import { NavLink, Outlet } from "react-router-dom";
import { api } from "../api";

const NAV = [
  { to: "/", label: "Dashboard", icon: "▦" },
  { to: "/targets", label: "Targets", icon: "🎯" },
  { to: "/live", label: "Live Scan", icon: "▶" },
  { to: "/timeline", label: "Timeline", icon: "≡" },
  { to: "/findings", label: "Findings", icon: "⚠" },
  { to: "/retest", label: "Re-test", icon: "↻" },
  { to: "/history", label: "History", icon: "☰" },
  { to: "/reports", label: "Reports", icon: "▤" },
  { to: "/settings", label: "Settings", icon: "⚙" },
];

export default function Layout() {
  const [health, setHealth] = useState(null);

  useEffect(() => {
    const tick = () =>
      api.get("/api/health").then(setHealth).catch(() => setHealth(null));
    tick();
    const id = setInterval(tick, 15000);
    return () => clearInterval(id);
  }, []);

  return (
    <div className="flex min-h-screen">
      <aside className="w-56 shrink-0 border-r border-aegis-border bg-aegis-panel/60 p-4">
        <div className="mb-6">
          <div className="text-lg font-bold text-aegis-accent">AEGIS-AI</div>
          <div className="text-[11px] uppercase tracking-widest text-slate-500">SOC Dashboard</div>
        </div>
        <nav className="space-y-1">
          {NAV.map((n) => (
            <NavLink
              key={n.to}
              to={n.to}
              className={({ isActive }) =>
                `flex items-center gap-3 rounded-lg px-3 py-2 text-sm transition ${
                  isActive
                    ? "bg-aegis-accent/15 text-aegis-accent"
                    : "text-slate-400 hover:bg-aegis-border/40 hover:text-slate-200"
                }`
              }
            >
              <span className="w-4 text-center">{n.icon}</span>
              {n.label}
            </NavLink>
          ))}
        </nav>
        <div className="mt-8 space-y-2 rounded-lg border border-aegis-border bg-slate-900/50 p-3 text-xs">
          <div className="flex items-center justify-between">
            <span className="text-slate-400">Ollama Engine</span>
            <span
              className={`h-2 w-2 rounded-full ${health?.ollama ? "bg-aegis-ok" : "bg-aegis-danger"}`}
            />
          </div>
          <div className="flex items-center justify-between">
            <span className="text-slate-400">Target :8000</span>
            <span
              className={`h-2 w-2 rounded-full ${health?.target_ok ? "bg-aegis-ok" : "bg-aegis-danger"}`}
            />
          </div>
          <div className="flex items-center justify-between">
            <span className="text-slate-400">Registered Targets</span>
            <span className="font-semibold text-aegis-accent">{health?.targets_count || 1}</span>
          </div>
          <div className="truncate text-slate-500">Judge: {health?.model || "…"}</div>
        </div>
      </aside>
      <main className="flex-1 p-6">
        <Outlet />
      </main>
    </div>
  );
}

export function Stat({ label, value, sub, tone = "text-slate-100" }) {
  return (
    <div className="card">
      <div className="text-xs uppercase tracking-wide text-slate-500">{label}</div>
      <div className={`mt-1 text-2xl font-bold ${tone}`}>{value}</div>
      {sub && <div className="mt-1 text-xs text-slate-500">{sub}</div>}
    </div>
  );
}

export function Spinner() {
  return (
    <div className="flex items-center gap-2 text-sm text-aegis-accent">
      <span className="inline-block h-3 w-3 animate-spin rounded-full border-2 border-aegis-accent border-t-transparent" />
      Working…
    </div>
  );
}
