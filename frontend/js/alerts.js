// Alert list rendering + "newly triggered" detection for notifications.
import { escapeHtml, fmtMoney, fmtPct } from "./ui.js";

const SEEN_KEY = "smd.seenTriggeredAlerts";

export function renderAlerts(listEl, alerts, onDelete) {
  listEl.innerHTML = "";
  if (!alerts.length) {
    listEl.innerHTML = '<li class="empty">No alerts. Set a price target above.</li>';
    return;
  }
  for (const a of alerts) {
    const li = document.createElement("li");
    if (!a.is_active) li.classList.add("triggered");
    const arrow = a.condition === "above" ? "▲ above" : "▼ below";
    const status = a.is_active
      ? `<span class="muted small">now ${fmtMoney(a.current_price)} · ${fmtPct(a.distance_percent)} to go</span>`
      : `<span class="small" style="color:var(--amber)">triggered at ${fmtMoney(a.triggered_price)}</span>`;
    li.innerHTML = `
      <div>
        <strong>${escapeHtml(a.symbol)}</strong> ${arrow} <strong>${fmtMoney(a.target_price)}</strong><br/>
        ${status}
      </div>
      <button class="icon-btn" title="Delete alert">✕</button>`;
    li.querySelector("button").addEventListener("click", () => onDelete(a.id));
    listEl.appendChild(li);
  }
}

// Returns alerts that fired since the user last saw them (remembered across reloads).
export function takeNewlyTriggered(alerts) {
  const seen = new Set(JSON.parse(localStorage.getItem(SEEN_KEY) || "[]"));
  const fresh = alerts.filter((a) => !a.is_active && a.triggered_at && !seen.has(a.id));
  if (fresh.length) {
    fresh.forEach((a) => seen.add(a.id));
    localStorage.setItem(SEEN_KEY, JSON.stringify([...seen]));
  }
  return fresh;
}
