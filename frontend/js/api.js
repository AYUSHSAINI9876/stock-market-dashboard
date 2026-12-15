// Thin HTTP client. The backend owns all business logic; this only moves JSON.

function describeError(detail, status) {
  if (Array.isArray(detail)) {
    // FastAPI/Pydantic validation errors
    return detail.map((d) => String(d.msg || d).replace(/^Value error, /, "")).join("; ");
  }
  return detail || `Request failed (HTTP ${status})`;
}

async function request(path, options = {}) {
  const res = await fetch(path, {
    headers: { "Content-Type": "application/json" },
    ...options,
  });
  if (res.status === 204) return null;
  const body = await res.json().catch(() => ({}));
  if (!res.ok) throw new Error(describeError(body.detail, res.status));
  return body;
}

const post = (path, payload) => request(path, { method: "POST", body: JSON.stringify(payload) });
const del = (path) => request(path, { method: "DELETE" });
const enc = encodeURIComponent;

export const api = {
  health: () => request("/api/health"),

  watchlist: (withSentiment) => request(`/api/watchlist?sentiment=${withSentiment ? "true" : "false"}`),
  addToWatchlist: (symbol) => post("/api/watchlist", { symbol }),
  removeFromWatchlist: (symbol) => del(`/api/watchlist/${enc(symbol)}`),

  candles: (symbol, days) => request(`/api/market/candles/${enc(symbol)}?days=${days}`),
  sentiment: (symbol) => request(`/api/sentiment/${enc(symbol)}`),

  alerts: () => request("/api/alerts"),
  createAlert: (payload) => post("/api/alerts", payload),
  deleteAlert: (id) => del(`/api/alerts/${id}`),
  pullNotifications: () => post("/api/alerts/notifications/pull", {}),

  portfolio: () => request("/api/portfolio"),
  addPosition: (payload) => post("/api/portfolio/positions", payload),
  deletePosition: (id) => del(`/api/portfolio/positions/${id}`),
};
