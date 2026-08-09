const BASE = "";

async function request(path, options = {}) {
  const resp = await fetch(`${BASE}${path}`, {
    headers: { "Content-Type": "application/json", ...(options.headers || {}) },
    ...options,
  });
  if (!resp.ok) {
    let detail = `HTTP ${resp.status}`;
    try {
      const body = await resp.json();
      if (body.detail) detail = typeof body.detail === "string" ? body.detail : JSON.stringify(body.detail);
    } catch (_) {
      /* non-JSON error body */
    }
    throw new Error(detail);
  }
  if (resp.status === 204) return null;
  const ct = resp.headers.get("content-type") || "";
  if (ct.includes("application/json")) return resp.json();
  return resp;
}

export const api = {
  get: (path) => request(path),
  post: (path, body) => request(path, { method: "POST", body: JSON.stringify(body || {}) }),
  put: (path, body) => request(path, { method: "PUT", body: JSON.stringify(body || {}) }),
  patch: (path, body) => request(path, { method: "PATCH", body: JSON.stringify(body || {}) }),
  blob: async (path) => {
    const resp = await fetch(`${BASE}${path}`);
    if (!resp.ok) throw new Error(`HTTP ${resp.status}`);
    return resp.blob();
  },
};

/** Subscribe to a scan's SSE stream. Returns an EventSource (call .close() to stop). */
export function subscribeScan(scanId, { onEvent, onDone, onError }) {
  const es = new EventSource(`${BASE}/api/scans/${scanId}/events`);
  const names = ["start", "round", "attempt", "done", "error"];
  names.forEach((name) => {
    es.addEventListener(name, (e) => {
      let payload = {};
      try {
        payload = JSON.parse(e.data);
      } catch (_) {
        /* ignore malformed */
      }
      if (onEvent) onEvent(name, payload);
      if (name === "done" && onDone) onDone(payload);
      if (name === "error" && onError) onError(payload);
    });
  });
  es.onerror = () => {
    if (es.readyState === EventSource.CLOSED && onDone) onDone({ disconnected: true });
  };
  return es;
}

export function riskClass(level) {
  return `risk-${level || "None"}`;
}

