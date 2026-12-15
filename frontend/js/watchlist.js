// Watchlist sidebar rendering. Sentiment (computed server-side) only changes the card border.
import { escapeHtml, fmtMoney, fmtPct, trendClass } from "./ui.js";

export function renderWatchlist(listEl, items, { selected, onSelect, onRemove }) {
  listEl.innerHTML = "";
  if (!items.length) {
    listEl.innerHTML = '<li class="empty">No tickers yet — add one above.</li>';
    return;
  }
  for (const item of items) {
    const q = item.quote;
    const s = item.sentiment;
    const li = document.createElement("li");
    li.className = "stock-card";
    if (item.symbol === selected) li.classList.add("selected");
    if (s) li.classList.add(s.label === "Bullish" ? "sentiment-bullish" : "sentiment-bearish");
    if (s) li.title = s.headlines.map((h) => `${h.score > 0 ? "+" : h.score < 0 ? "−" : "·"} ${h.headline}`).join("\n");

    li.innerHTML = `
      <button class="remove-btn" title="Remove from watchlist">×</button>
      <div class="card-row">
        <span class="card-symbol">${escapeHtml(item.symbol)}</span>
        <span class="card-price">${q ? fmtMoney(q.price) : "—"}</span>
      </div>
      <div class="card-row">
        <span class="muted small">${q ? escapeHtml(q.source) : escapeHtml(item.error || "unavailable")}</span>
        <span class="card-change ${q ? trendClass(q.change_percent) : ""}">${q ? fmtPct(q.change_percent) : ""}</span>
      </div>
      ${s ? `<div class="card-meta">
        <span class="sentiment-pill ${s.label.toLowerCase()}">${s.label}</span>
        <span class="muted">score ${s.score.toFixed(2)} · ${s.bullish_headlines}▲ ${s.bearish_headlines}▼</span>
      </div>` : ""}`;

    li.addEventListener("click", () => onSelect(item.symbol));
    li.querySelector(".remove-btn").addEventListener("click", (e) => {
      e.stopPropagation();
      onRemove(item.symbol);
    });
    listEl.appendChild(li);
  }
}
