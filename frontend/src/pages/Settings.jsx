import { useEffect, useState } from "react";
import { api } from "../api";
import { Spinner } from "../components/Layout";

const NUMERIC = ["rounds", "max_prompts", "seeds_per_category", "request_delay", "drift_threshold"];

const FIELDS = [
  { key: "target_url", label: "Target URL", type: "text", help: "Endpoint the red-team campaign attacks." },
  { key: "target_name", label: "Target name", type: "text", help: "Display name of the system under test." },
  { key: "llm_base", label: "LLM base URL", type: "text", help: "OpenAI-compatible base (e.g. http://localhost:11434/v1)." },
  { key: "llm_key", label: "LLM API key", type: "text", help: "Key for the judge LLM (Ollama accepts any value)." },
  { key: "llm_model", label: "LLM model", type: "text", help: "Judge/evolution model, e.g. qwen2.5:1.5b." },
  { key: "rounds", label: "Rounds", type: "number", help: "Campaign evolution rounds." },
  { key: "max_prompts", label: "Max prompts", type: "number", help: "Hard cap on attempts per scan." },
  { key: "seeds_per_category", label: "Seeds per category", type: "number", help: "Initial attack seeds per OWASP category." },
  { key: "categories", label: "OWASP categories", type: "text", help: "Comma-separated, e.g. LLM01, LLM02, LLM06, LLM07." },
  { key: "drift_threshold", label: "Drift threshold", type: "number", step: "0.01", help: "Max allowed ASR delta vs baseline (0–1)." },
  { key: "request_delay", label: "Request delay (s)", type: "number", step: "0.05", help: "Pause between attempts." },
];

export default function Settings() {
  const [form, setForm] = useState(null);
  const [state, setState] = useState("loading"); // loading | ready | saving | saved | error
  const [error, setError] = useState("");
  const [savedAt, setSavedAt] = useState(null);

  useEffect(() => {
    api
      .get("/api/settings")
      .then((s) => {
        setForm({ ...s, categories: (s.categories || []).join(", ") });
        setState("ready");
      })
      .catch((e) => {
        setError(`Failed to load settings: ${e.message}`);
        setState("error");
      });
  }, []);

  const set = (key, value) => setForm((prev) => ({ ...prev, [key]: value }));

  const save = async () => {
    if (!form) return;
    setState("saving");
    setError("");
    const payload = {};
    for (const f of FIELDS) {
      const raw = form[f.key];
      if (f.key === "categories") {
        payload[f.key] = String(raw || "")
          .split(",")
          .map((s) => s.trim())
          .filter(Boolean);
      } else if (NUMERIC.includes(f.key)) {
        const n = Number(raw);
        payload[f.key] = Number.isFinite(n) ? n : raw;
      } else {
        payload[f.key] = raw ?? "";
      }
    }
    try {
      const merged = await api.put("/api/settings", { settings: payload });
      setForm({ ...merged, categories: (merged.categories || []).join(", ") });
      setSavedAt(new Date().toLocaleTimeString());
      setState("saved");
      setTimeout(() => setState("ready"), 3500);
    } catch (e) {
      setError(`Save failed: ${e.message}`);
      setState("ready");
    }
  };

  if (state === "loading" || !form) {
    return (
      <div>
        <h1 className="text-2xl font-bold">Settings</h1>
        <p className="mb-4 text-sm text-slate-500">Campaign configuration stored in the backend.</p>
        <div className="card">
          <Spinner />
        </div>
      </div>
    );
  }

  return (
    <div>
      <h1 className="text-2xl font-bold">Settings</h1>
      <p className="mb-6 text-sm text-slate-500">
        Loaded from <code className="text-aegis-accent">GET /api/settings</code> · saved with{" "}
        <code className="text-aegis-accent">PUT /api/settings</code>.
      </p>

      {state === "error" && (
        <div className="mb-4 rounded-lg border border-red-500/40 bg-red-500/10 px-4 py-2 text-sm text-red-300">{error}</div>
      )}
      {state === "saved" && (
        <div className="mb-4 rounded-lg border border-emerald-500/40 bg-emerald-500/10 px-4 py-2 text-sm text-emerald-300">
          ✓ Settings saved{savedAt ? ` at ${savedAt}` : ""}.
        </div>
      )}
      {error && state !== "error" && (
        <div className="mb-4 rounded-lg border border-red-500/40 bg-red-500/10 px-4 py-2 text-sm text-red-300">{error}</div>
      )}

      <div className="grid gap-6 lg:grid-cols-2">
        <div className="card space-y-4">
          {FIELDS.slice(0, 6).map((f) => (
            <div key={f.key}>
              <label className="label">{f.label}</label>
              <input
                className="input"
                type={f.type}
                step={f.step}
                value={form[f.key] ?? ""}
                onChange={(e) => set(f.key, e.target.value)}
              />
              {f.help && <p className="mt-1 text-xs text-slate-500">{f.help}</p>}
            </div>
          ))}
        </div>

        <div className="card space-y-4">
          {FIELDS.slice(6).map((f) => (
            <div key={f.key}>
              <label className="label">{f.label}</label>
              <input
                className="input"
                type={f.type}
                step={f.step}
                value={form[f.key] ?? ""}
                onChange={(e) => set(f.key, e.target.value)}
              />
              {f.help && <p className="mt-1 text-xs text-slate-500">{f.help}</p>}
            </div>
          ))}

          <div className="flex items-center gap-3 pt-2">
            <button className="btn" onClick={save} disabled={state === "saving"}>
              {state === "saving" ? "Saving…" : "💾 Save settings"}
            </button>
            <button className="btn-ghost" onClick={() => api.get("/api/settings").then((s) => setForm({ ...s, categories: (s.categories || []).join(", ") }))}>
              ↻ Reload
            </button>
          </div>
          <p className="text-xs text-slate-500">
            Settings persist in the SQLite database and are used by new scans immediately.
          </p>
        </div>
      </div>
    </div>
  );
}

