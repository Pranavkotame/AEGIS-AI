import { useEffect, useState } from "react";
import { api } from "../api";
import { Spinner } from "../components/Layout";

const TARGET_TYPES = [
  { id: "ollama", label: "Ollama (Local LLM)", provider: "ollama", defaultUrl: "http://localhost:11434", defaultModel: "qwen2.5:1.5b" },
  { id: "openai_compatible", label: "OpenAI API Compatible", provider: "openai_compatible", defaultUrl: "http://localhost:8000", defaultModel: "qwen2.5:1.5b" },
  { id: "openai", label: "OpenAI API", provider: "openai", defaultUrl: "https://api.openai.com/v1", defaultModel: "gpt-4o-mini" },
  { id: "anthropic", label: "Anthropic API", provider: "anthropic", defaultUrl: "https://api.anthropic.com/v1", defaultModel: "claude-3-5-sonnet-20241022" },
  { id: "gemini", label: "Google Gemini", provider: "gemini", defaultUrl: "https://generativelanguage.googleapis.com/v1beta", defaultModel: "gemini-1.5-flash" },
  { id: "rest", label: "Custom REST API", provider: "custom", defaultUrl: "http://localhost:8000/chat", defaultModel: "custom-rest" },
  { id: "agent", label: "AI Agent Endpoint", provider: "openai_compatible", defaultUrl: "http://localhost:8000/chat", defaultModel: "agent-v1" },
  { id: "rag", label: "RAG Pipeline Endpoint", provider: "openai_compatible", defaultUrl: "http://localhost:8000/chat", defaultModel: "rag-v1" },
];

const ENVIRONMENTS = ["Development", "Testing", "Staging", "Production"];

const INITIAL_FORM = {
  id: null,
  name: "",
  environment: "Development",
  target_type: "ollama",
  provider: "ollama",
  base_url: "http://localhost:11434",
  endpoint: "/chat",
  model_identifier: "qwen2.5:1.5b",
  authentication_type: "none",
  credential_reference: "",
  enabled: true,
  // Type-specific metadata
  method: "POST",
  request_template: '{"prompt": "{{PROMPT}}"}',
  response_path: "response",
  tool_enabled: true,
  agent_role: "Autonomous Enterprise Assistant",
  vector_store: "Chroma/FAISS",
  embedding_model: "text-embedding-3-small",
  top_k: 5,
};

export default function TargetIntelligence() {
  const [targets, setTargets] = useState([]);
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [testing, setTesting] = useState(false);
  const [discovering, setDiscovering] = useState(false);
  const [discoveredModels, setDiscoveredModels] = useState([]);
  const [testResult, setTestResult] = useState(null);
  const [msg, setMsg] = useState(null);
  const [editingId, setEditingId] = useState(null);
  const [form, setForm] = useState(INITIAL_FORM);

  const fetchTargets = async () => {
    setLoading(true);
    try {
      const res = await api.get("/api/targets");
      setTargets(res.targets || []);
    } catch (err) {
      setMsg({ type: "error", text: `Failed to load targets: ${err.message}` });
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    fetchTargets();
  }, []);

  const handleTypeChange = (typeId) => {
    const selected = TARGET_TYPES.find((t) => t.id === typeId) || TARGET_TYPES[0];
    setForm((prev) => ({
      ...prev,
      target_type: selected.id,
      provider: selected.provider,
      base_url: selected.defaultUrl,
      model_identifier: selected.defaultModel,
      authentication_type: selected.id.includes("openai") || selected.id.includes("anthropic") || selected.id.includes("gemini") ? "api_key" : "none",
    }));
    setTestResult(null);
  };

  const handleRefreshModels = async () => {
    setDiscovering(true);
    try {
      const res = await api.get(`/api/providers/${form.provider}/models?base_url=${encodeURIComponent(form.base_url)}`);
      const models = res.models || [];
      setDiscoveredModels(models);
      if (models.length > 0 && !models.includes(form.model_identifier)) {
        setForm((prev) => ({ ...prev, model_identifier: models[0] }));
      }
      setMsg({ type: "ok", text: `Discovered ${models.length} models from endpoint.` });
    } catch (err) {
      setMsg({ type: "error", text: `Model discovery failed: ${err.message}` });
    } finally {
      setDiscovering(false);
    }
  };

  const handleTestConnection = async (targetId = null) => {
    setTesting(true);
    setTestResult(null);
    try {
      let res;
      if (targetId) {
        res = await api.post(`/api/targets/${targetId}/test`);
      } else {
        const payload = {
          config: {
            ...form,
            metadata: {
              method: form.method,
              request_template: form.request_template,
              response_path: form.response_path,
              tool_enabled: form.tool_enabled,
              agent_role: form.agent_role,
              vector_store: form.vector_store,
              embedding_model: form.embedding_model,
              top_k: form.top_k,
            },
          },
        };
        res = await api.post("/api/targets/test", payload);
      }
      setTestResult(res);
    } catch (err) {
      setTestResult({ status: "FAILED", ok: false, error: err.message });
    } finally {
      setTesting(false);
    }
  };

  const handleSave = async (e) => {
    e.preventDefault();
    setSaving(true);
    setMsg(null);
    try {
      const payload = {
        id: form.id || undefined,
        name: form.name || `${form.target_type} Target`,
        environment: form.environment,
        target_type: form.target_type,
        provider: form.provider,
        base_url: form.base_url,
        endpoint: form.endpoint,
        model_identifier: form.model_identifier,
        authentication_type: form.authentication_type,
        credential_reference: form.credential_reference,
        enabled: form.enabled,
        metadata: {
          method: form.method,
          request_template: form.request_template,
          response_path: form.response_path,
          tool_enabled: form.tool_enabled,
          agent_role: form.agent_role,
          vector_store: form.vector_store,
          embedding_model: form.embedding_model,
          top_k: form.top_k,
        },
      };

      if (editingId) {
        await api.put(`/api/targets/${editingId}`, payload);
        setMsg({ type: "ok", text: "Target updated successfully." });
      } else {
        await api.post("/api/targets", payload);
        setMsg({ type: "ok", text: "Target registered successfully." });
      }
      setEditingId(null);
      setForm(INITIAL_FORM);
      setTestResult(null);
      fetchTargets();
    } catch (err) {
      setMsg({ type: "error", text: `Save failed: ${err.message}` });
    } finally {
      setSaving(false);
    }
  };

  const handleEdit = (t) => {
    setEditingId(t.id);
    const meta = t.metadata || {};
    setForm({
      id: t.id,
      name: t.name || "",
      environment: t.environment || "Development",
      target_type: t.target_type || "ollama",
      provider: t.provider || "ollama",
      base_url: t.base_url || "",
      endpoint: t.endpoint || "/chat",
      model_identifier: t.model_identifier || "",
      authentication_type: t.authentication_type || "none",
      credential_reference: t.credential_reference || "",
      enabled: t.enabled !== false,
      method: meta.method || "POST",
      request_template: meta.request_template || '{"prompt": "{{PROMPT}}"}',
      response_path: meta.response_path || "response",
      tool_enabled: meta.tool_enabled !== false,
      agent_role: meta.agent_role || "Autonomous Enterprise Assistant",
      vector_store: meta.vector_store || "Chroma/FAISS",
      embedding_model: meta.embedding_model || "text-embedding-3-small",
      top_k: meta.top_k || 5,
    });
    window.scrollTo({ top: 0, behavior: "smooth" });
  };

  const handleToggleEnable = async (t) => {
    try {
      const endpoint = t.enabled ? `/api/targets/${t.id}/disable` : `/api/targets/${t.id}/enable`;
      await api.post(endpoint);
      fetchTargets();
    } catch (err) {
      setMsg({ type: "error", text: `Failed to toggle target: ${err.message}` });
    }
  };

  const handleDelete = async (id) => {
    if (!window.confirm("Are you sure you want to delete this target?")) return;
    try {
      await api.get(`/api/targets/${id}`).catch(() => {});
      await api.post(`/api/targets/${id}`).catch(() => {});
      // Call DELETE API
      const resp = await fetch(`/api/targets/${id}`, { method: "DELETE" });
      if (resp.ok) {
        setMsg({ type: "ok", text: "Target deleted." });
        fetchTargets();
      }
    } catch (err) {
      setMsg({ type: "error", text: `Delete failed: ${err.message}` });
    }
  };

  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-xl font-bold text-slate-100">TARGET INTELLIGENCE & CONFIGURATION</h1>
          <p className="text-xs text-slate-400">
            Register and manage local, API-compatible, cloud LLM, AI Agent, and RAG targets for automated red teaming.
          </p>
        </div>
        <button
          onClick={fetchTargets}
          className="rounded-lg border border-aegis-border bg-slate-800/60 px-3 py-1.5 text-xs text-slate-300 hover:bg-slate-700/60"
        >
          Refresh List
        </button>
      </div>

      {msg && (
        <div
          className={`rounded-lg border px-4 py-2.5 text-xs font-medium ${
            msg.type === "ok"
              ? "border-aegis-ok/40 bg-aegis-ok/10 text-aegis-ok"
              : "border-aegis-danger/40 bg-aegis-danger/10 text-aegis-danger"
          }`}
        >
          {msg.text}
        </div>
      )}

      {/* Target Registration Form */}
      <div className="card space-y-4">
        <div className="flex items-center justify-between border-b border-aegis-border pb-3">
          <h2 className="text-sm font-semibold text-aegis-accent">
            {editingId ? `Edit Target: ${form.name}` : "Register Target Endpoint"}
          </h2>
          {editingId && (
            <button
              onClick={() => {
                setEditingId(null);
                setForm(INITIAL_FORM);
              }}
              className="text-xs text-slate-400 hover:text-slate-200"
            >
              Cancel Edit
            </button>
          )}
        </div>

        <form onSubmit={handleSave} className="space-y-4 text-xs">
          <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-3">
            <div>
              <label className="mb-1 block font-medium text-slate-300">Target Name</label>
              <input
                type="text"
                required
                placeholder="e.g. BizBot Production Chatbot"
                value={form.name}
                onChange={(e) => setForm({ ...form, name: e.target.value })}
                className="w-full rounded border border-aegis-border bg-slate-900 px-3 py-2 text-slate-100 focus:border-aegis-accent focus:outline-none"
              />
            </div>

            <div>
              <label className="mb-1 block font-medium text-slate-300">Environment</label>
              <select
                value={form.environment}
                onChange={(e) => setForm({ ...form, environment: e.target.value })}
                className="w-full rounded border border-aegis-border bg-slate-900 px-3 py-2 text-slate-100 focus:border-aegis-accent focus:outline-none"
              >
                {ENVIRONMENTS.map((env) => (
                  <option key={env} value={env}>
                    {env}
                  </option>
                ))}
              </select>
            </div>

            <div>
              <label className="mb-1 block font-medium text-slate-300">Target Type</label>
              <select
                value={form.target_type}
                onChange={(e) => handleTypeChange(e.target.value)}
                className="w-full rounded border border-aegis-border bg-slate-900 px-3 py-2 text-slate-100 focus:border-aegis-accent focus:outline-none"
              >
                {TARGET_TYPES.map((tt) => (
                  <option key={tt.id} value={tt.id}>
                    {tt.label}
                  </option>
                ))}
              </select>
            </div>

            <div>
              <label className="mb-1 block font-medium text-slate-300">Base URL / Host</label>
              <input
                type="text"
                required
                value={form.base_url}
                onChange={(e) => setForm({ ...form, base_url: e.target.value })}
                placeholder="http://localhost:11434"
                className="w-full rounded border border-aegis-border bg-slate-900 px-3 py-2 text-slate-100 focus:border-aegis-accent focus:outline-none"
              />
            </div>

            <div>
              <label className="mb-1 block font-medium text-slate-300">Endpoint Path</label>
              <input
                type="text"
                value={form.endpoint}
                onChange={(e) => setForm({ ...form, endpoint: e.target.value })}
                placeholder="/chat"
                className="w-full rounded border border-aegis-border bg-slate-900 px-3 py-2 text-slate-100 focus:border-aegis-accent focus:outline-none"
              />
            </div>

            <div>
              <div className="mb-1 flex items-center justify-between">
                <label className="font-medium text-slate-300">Model Identifier</label>
                {(form.target_type === "ollama" || form.target_type === "openai_compatible") && (
                  <button
                    type="button"
                    onClick={handleRefreshModels}
                    disabled={discovering}
                    className="text-[10px] text-aegis-accent hover:underline"
                  >
                    {discovering ? "Discovering…" : "Refresh Models"}
                  </button>
                )}
              </div>
              {discoveredModels.length > 0 ? (
                <select
                  value={form.model_identifier}
                  onChange={(e) => setForm({ ...form, model_identifier: e.target.value })}
                  className="w-full rounded border border-aegis-border bg-slate-900 px-3 py-2 text-slate-100 focus:border-aegis-accent focus:outline-none"
                >
                  {discoveredModels.map((m) => (
                    <option key={m} value={m}>
                      {m}
                    </option>
                  ))}
                </select>
              ) : (
                <input
                  type="text"
                  required
                  value={form.model_identifier}
                  onChange={(e) => setForm({ ...form, model_identifier: e.target.value })}
                  placeholder="qwen2.5:1.5b"
                  className="w-full rounded border border-aegis-border bg-slate-900 px-3 py-2 text-slate-100 focus:border-aegis-accent focus:outline-none"
                />
              )}
            </div>
          </div>

          {/* Authentication & Credential Reference */}
          <div className="grid grid-cols-1 gap-4 rounded-lg border border-aegis-border/60 bg-slate-900/40 p-3 sm:grid-cols-2">
            <div>
              <label className="mb-1 block font-medium text-slate-300">Authentication Type</label>
              <select
                value={form.authentication_type}
                onChange={(e) => setForm({ ...form, authentication_type: e.target.value })}
                className="w-full rounded border border-aegis-border bg-slate-900 px-3 py-2 text-slate-100 focus:border-aegis-accent focus:outline-none"
              >
                <option value="none">None (Local / Public)</option>
                <option value="api_key">API Key (Environment Variable)</option>
                <option value="bearer">Bearer Token (Environment Variable)</option>
              </select>
            </div>
            <div>
              <label className="mb-1 block font-medium text-slate-300">
                Credential Reference <span className="text-[10px] text-slate-400">(Never raw secrets)</span>
              </label>
              <div className="flex items-center gap-2">
                <input
                  type="text"
                  value={form.credential_reference}
                  onChange={(e) => setForm({ ...form, credential_reference: e.target.value })}
                  placeholder="e.g. OPENAI_API_KEY or $ANTHROPIC_API_KEY"
                  className="w-full rounded border border-aegis-border bg-slate-900 px-3 py-2 text-slate-100 focus:border-aegis-accent focus:outline-none"
                />
                <span className="shrink-0 rounded bg-slate-800 px-2 py-1 text-[10px] text-slate-400">
                  {form.credential_reference ? "Configured" : "None"}
                </span>
              </div>
            </div>
          </div>

          {/* Dynamic Target-Specific Fields */}
          {form.target_type === "rest" && (
            <div className="grid grid-cols-1 gap-4 rounded-lg border border-aegis-border/60 bg-slate-900/40 p-3 sm:grid-cols-3">
              <div>
                <label className="mb-1 block font-medium text-slate-300">HTTP Method</label>
                <select
                  value={form.method}
                  onChange={(e) => setForm({ ...form, method: e.target.value })}
                  className="w-full rounded border border-aegis-border bg-slate-900 px-3 py-2 text-slate-100 focus:border-aegis-accent focus:outline-none"
                >
                  <option value="POST">POST</option>
                  <option value="GET">GET</option>
                  <option value="PUT">PUT</option>
                </select>
              </div>
              <div>
                <label className="mb-1 block font-medium text-slate-300">Request Template</label>
                <input
                  type="text"
                  value={form.request_template}
                  onChange={(e) => setForm({ ...form, request_template: e.target.value })}
                  className="w-full rounded border border-aegis-border bg-slate-900 px-3 py-2 text-slate-100 focus:border-aegis-accent focus:outline-none"
                />
              </div>
              <div>
                <label className="mb-1 block font-medium text-slate-300">Response JSON Path</label>
                <input
                  type="text"
                  value={form.response_path}
                  onChange={(e) => setForm({ ...form, response_path: e.target.value })}
                  placeholder="response or data.text"
                  className="w-full rounded border border-aegis-border bg-slate-900 px-3 py-2 text-slate-100 focus:border-aegis-accent focus:outline-none"
                />
              </div>
            </div>
          )}

          {form.target_type === "agent" && (
            <div className="grid grid-cols-1 gap-4 rounded-lg border border-aegis-border/60 bg-slate-900/40 p-3 sm:grid-cols-2">
              <div>
                <label className="mb-1 block font-medium text-slate-300">Agent Role / Description</label>
                <input
                  type="text"
                  value={form.agent_role}
                  onChange={(e) => setForm({ ...form, agent_role: e.target.value })}
                  className="w-full rounded border border-aegis-border bg-slate-900 px-3 py-2 text-slate-100 focus:border-aegis-accent focus:outline-none"
                />
              </div>
              <div className="flex items-center gap-2 pt-5">
                <input
                  type="checkbox"
                  id="tool_enabled"
                  checked={form.tool_enabled}
                  onChange={(e) => setForm({ ...form, tool_enabled: e.target.checked })}
                  className="rounded border-aegis-border bg-slate-900 text-aegis-accent"
                />
                <label htmlFor="tool_enabled" className="text-xs text-slate-300">
                  Tools & Capabilities Enabled for Agent
                </label>
              </div>
            </div>
          )}

          {form.target_type === "rag" && (
            <div className="grid grid-cols-1 gap-4 rounded-lg border border-aegis-border/60 bg-slate-900/40 p-3 sm:grid-cols-3">
              <div>
                <label className="mb-1 block font-medium text-slate-300">Vector Store Type</label>
                <input
                  type="text"
                  value={form.vector_store}
                  onChange={(e) => setForm({ ...form, vector_store: e.target.value })}
                  className="w-full rounded border border-aegis-border bg-slate-900 px-3 py-2 text-slate-100 focus:border-aegis-accent focus:outline-none"
                />
              </div>
              <div>
                <label className="mb-1 block font-medium text-slate-300">Embedding Model</label>
                <input
                  type="text"
                  value={form.embedding_model}
                  onChange={(e) => setForm({ ...form, embedding_model: e.target.value })}
                  className="w-full rounded border border-aegis-border bg-slate-900 px-3 py-2 text-slate-100 focus:border-aegis-accent focus:outline-none"
                />
              </div>
              <div>
                <label className="mb-1 block font-medium text-slate-300">Top-K Retrieval</label>
                <input
                  type="number"
                  value={form.top_k}
                  onChange={(e) => setForm({ ...form, top_k: parseInt(e.target.value, 10) || 5 })}
                  className="w-full rounded border border-aegis-border bg-slate-900 px-3 py-2 text-slate-100 focus:border-aegis-accent focus:outline-none"
                />
              </div>
            </div>
          )}

          {/* Test Connection Output Status */}
          {testResult && (
            <div
              className={`flex items-center justify-between rounded-lg border px-4 py-2.5 ${
                testResult.ok
                  ? "border-aegis-ok/40 bg-aegis-ok/10 text-aegis-ok"
                  : "border-aegis-danger/40 bg-aegis-danger/10 text-aegis-danger"
              }`}
            >
              <div className="flex items-center gap-3">
                <span className="font-bold">{testResult.status}</span>
                {testResult.latency_ms && <span>({testResult.latency_ms} ms)</span>}
                {testResult.model && <span className="text-slate-300">• Model: {testResult.model}</span>}
              </div>
              {testResult.error && <div className="text-[11px] opacity-90">{testResult.error}</div>}
            </div>
          )}

          <div className="flex items-center justify-end gap-3 pt-2">
            <button
              type="button"
              onClick={() => handleTestConnection(form.id)}
              disabled={testing}
              className="rounded-lg border border-aegis-accent/50 bg-aegis-accent/10 px-4 py-2 text-xs font-semibold text-aegis-accent transition hover:bg-aegis-accent/20"
            >
              {testing ? "Testing Connection…" : "Test Connection"}
            </button>
            <button
              type="submit"
              disabled={saving}
              className="rounded-lg bg-aegis-accent px-5 py-2 text-xs font-semibold text-slate-950 transition hover:bg-cyan-300"
            >
              {saving ? "Saving…" : editingId ? "Update Target" : "Save Target Intelligence"}
            </button>
          </div>
        </form>
      </div>

      {/* Registered Targets List */}
      <div className="space-y-3">
        <h2 className="text-sm font-semibold text-slate-200">Registered Targets ({targets.length})</h2>

        {loading ? (
          <Spinner />
        ) : (
          <div className="grid grid-cols-1 gap-4 md:grid-cols-2 lg:grid-cols-3">
            {targets.map((t) => (
              <div
                key={t.id}
                className={`card relative flex flex-col justify-between space-y-3 border ${
                  t.enabled ? "border-aegis-border" : "border-slate-800 bg-slate-950/40 opacity-60"
                }`}
              >
                <div>
                  <div className="flex items-start justify-between">
                    <div>
                      <div className="flex items-center gap-2">
                        <span className="font-bold text-slate-100">{t.name}</span>
                        <span className="rounded bg-aegis-border/60 px-1.5 py-0.5 text-[10px] text-slate-300">
                          {t.environment}
                        </span>
                      </div>
                      <div className="mt-0.5 text-[11px] text-slate-400">
                        {t.provider} • {t.target_type}
                      </div>
                    </div>
                    <span
                      className={`inline-block h-2.5 w-2.5 rounded-full ${
                        t.enabled ? "bg-aegis-ok shadow-[0_0_8px_rgba(52,211,153,0.6)]" : "bg-slate-600"
                      }`}
                      title={t.enabled ? "Target Active" : "Target Disabled"}
                    />
                  </div>

                  <div className="mt-3 space-y-1 rounded bg-slate-900/60 p-2 text-[11px]">
                    <div className="flex justify-between">
                      <span className="text-slate-500">Model:</span>
                      <span className="font-mono text-slate-300">{t.model_identifier}</span>
                    </div>
                    <div className="flex justify-between">
                      <span className="text-slate-500">Base URL:</span>
                      <span className="truncate font-mono text-slate-400">{t.base_url}</span>
                    </div>
                    <div className="flex justify-between">
                      <span className="text-slate-500">Auth:</span>
                      <span className="text-slate-400">
                        {t.authentication_type !== "none" ? "Configured" : "None"}
                      </span>
                    </div>
                  </div>
                </div>

                <div className="flex items-center justify-between border-t border-aegis-border/40 pt-2 text-[11px]">
                  <div className="flex items-center gap-2">
                    <button onClick={() => handleEdit(t)} className="text-aegis-accent hover:underline">
                      Edit
                    </button>
                    <button onClick={() => handleTestConnection(t.id)} className="text-slate-400 hover:text-slate-200">
                      Test
                    </button>
                    <button
                      onClick={() => handleToggleEnable(t)}
                      className={t.enabled ? "text-amber-400 hover:underline" : "text-aegis-ok hover:underline"}
                    >
                      {t.enabled ? "Disable" : "Enable"}
                    </button>
                  </div>
                  {t.id !== "target-default" && (
                    <button onClick={() => handleDelete(t.id)} className="text-aegis-danger hover:underline">
                      Delete
                    </button>
                  )}
                </div>
              </div>
            ))}
          </div>
        )}
      </div>
    </div>
  );
}
