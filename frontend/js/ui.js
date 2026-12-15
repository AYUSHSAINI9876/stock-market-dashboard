// Presentation helpers: formatting and toasts. No business logic here.

const usd = new Intl.NumberFormat("en-US", { style: "currency", currency: "USD" });

export const fmtMoney = (v) => (v == null ? "—" : usd.format(v));
export const fmtNum = (v, digits = 2) => (v == null ? "—" : Number(v).toLocaleString("en-US", { maximumFractionDigits: digits }));
export const fmtPct = (v) => (v == null ? "—" : `${v >= 0 ? "+" : ""}${Number(v).toFixed(2)}%`);
export const fmtSigned = (v) => (v == null ? "—" : `${v >= 0 ? "+" : "−"}${usd.format(Math.abs(v))}`);
export const trendClass = (v) => (v == null ? "" : v >= 0 ? "up" : "down");

export function escapeHtml(s) {
  return String(s).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
}

export function toast(message, kind = "info", ttl = 4500) {
  const el = document.createElement("div");
  el.className = `toast ${kind}`;
  el.textContent = message;
  document.getElementById("toasts").appendChild(el);
  setTimeout(() => el.remove(), ttl);
}

export function notifyBrowser(title, body) {
  if (!("Notification" in window)) return;
  if (Notification.permission === "granted") new Notification(title, { body });
}
