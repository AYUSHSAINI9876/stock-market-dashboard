// Portfolio table rendering. P&L figures arrive pre-computed from the server.
import { escapeHtml, fmtMoney, fmtNum, fmtPct, fmtSigned, trendClass } from "./ui.js";

export function renderPortfolio(rowsEl, totalEl, summary, onDelete) {
  rowsEl.innerHTML = "";
  if (!summary.positions.length) {
    rowsEl.innerHTML = '<tr><td colspan="7" class="empty">No positions yet.</td></tr>';
    totalEl.textContent = "";
    return;
  }
  for (const p of summary.positions) {
    const tr = document.createElement("tr");
    tr.innerHTML = `
      <td><strong>${escapeHtml(p.symbol)}</strong></td>
      <td>${fmtNum(p.quantity, 4)}</td>
      <td>${fmtMoney(p.entry_price)}</td>
      <td>${fmtMoney(p.current_price)}</td>
      <td>${fmtMoney(p.market_value)}</td>
      <td class="${trendClass(p.pnl)}">${fmtSigned(p.pnl)} <span class="small">(${fmtPct(p.pnl_percent)})</span></td>
      <td><button class="icon-btn" title="Close position">✕</button></td>`;
    tr.querySelector("button").addEventListener("click", () => onDelete(p.id));
    rowsEl.appendChild(tr);
  }
  totalEl.className = `small ${trendClass(summary.total_pnl)}`;
  totalEl.textContent = `Value ${fmtMoney(summary.total_value)} · P&L ${fmtSigned(summary.total_pnl)} (${fmtPct(summary.total_pnl_percent)})`;
}
