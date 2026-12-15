// App controller: owns UI state, wires events, polls the backend.
import { api } from "./api.js";
import { createPriceChart } from "./chart.js";
import { renderWatchlist } from "./watchlist.js";
import { renderAlerts } from "./alerts.js";
import { renderPortfolio } from "./portfolio.js";
import { escapeHtml, fmtMoney, fmtPct, notifyBrowser, toast, trendClass } from "./ui.js";

const POLL_QUOTES_MS = 10_000;
const POLL_ALERTS_MS = 10_000;
const POLL_PORTFOLIO_MS = 15_000;
const SENTIMENT_KEY = "smd.sentimentEnabled";

const $ = (id) => document.getElementById(id);
const params = new URLSearchParams(location.search); // e.g. /?sentiment=on for a shareable view

const state = {
  selected: null,
  days: 130,
  sentiment: params.has("sentiment")
    ? params.get("sentiment") !== "off"
    : localStorage.getItem(SENTIMENT_KEY) === "true",
  watchlist: [],
  alerts: [],
};

const chart = createPriceChart($("chart"));

// ------------------------------------------------------------------ loaders

async function loadWatchlist() {
  try {
    state.watchlist = await api.watchlist(state.sentiment);
    if (!state.selected && state.watchlist.length) selectSymbol(state.watchlist[0].symbol);
    renderWatchlist($("watchlist"), state.watchlist, {
      selected: state.selected,
      onSelect: selectSymbol,
      onRemove: removeSymbol,
    });
    $("watch-count").textContent = `${state.watchlist.length} tickers`;
    $("last-updated").textContent = `updated ${new Date().toLocaleTimeString()}`;
    renderSelectedHeader();
  } catch (err) {
    toast(`Watchlist: ${err.message}`, "error");
  }
}

async function loadChart() {
  if (!state.selected) return;
  try {
    const data = await api.candles(state.selected, state.days);
    chart.setData(data);
    $("chart-source").textContent = `candles: ${data.source}`;
    const s = data.stats;
    $("period-stats").textContent = `Range H ${fmtMoney(s.high)} · L ${fmtMoney(s.low)} · Return ${fmtPct(s.return_percent)}`;
    chart.setAlerts(state.alerts.filter((a) => a.symbol === state.selected && a.is_active));
  } catch (err) {
    toast(`Chart: ${err.message}`, "error");
  }
}

async function loadAlerts() {
  try {
    state.alerts = await api.alerts();
    renderAlerts($("alert-list"), state.alerts, removeAlert);
    chart.setAlerts(state.alerts.filter((a) => a.symbol === state.selected && a.is_active));
    for (const n of await api.pullNotifications()) {
      toast(`🔔 ${n.message}`, "alert", 9000);
      notifyBrowser("Price alert", n.message);
    }
  } catch (err) {
    toast(`Alerts: ${err.message}`, "error");
  }
}

async function loadPortfolio() {
  try {
    const summary = await api.portfolio();
    renderPortfolio($("position-rows"), $("portfolio-total"), summary, removePosition);
  } catch (err) {
    toast(`Portfolio: ${err.message}`, "error");
  }
}

// ------------------------------------------------------------------ view helpers

function renderSelectedHeader() {
  const item = state.watchlist.find((w) => w.symbol === state.selected);
  $("chart-symbol").textContent = state.selected || "—";
  const q = item?.quote;
  $("chart-price").textContent = q ? fmtMoney(q.price) : "—";
  const ch = $("chart-change");
  ch.textContent = q ? `${q.change >= 0 ? "+" : ""}${q.change.toFixed(2)} (${fmtPct(q.change_percent)})` : "";
  ch.className = `change ${q ? trendClass(q.change) : ""}`;

  const detail = $("sentiment-detail");
  const s = item?.sentiment;
  if (state.sentiment && s) {
    detail.classList.remove("hidden");
    detail.innerHTML = `<strong class="${s.label === "Bullish" ? "up" : "down"}">${s.label}</strong>
      (score ${s.score.toFixed(2)}, source: ${escapeHtml(s.source)}) — latest headlines:
      <ul>${s.headlines.map((h) => `<li class="${h.score > 0 ? "up" : h.score < 0 ? "down" : "muted"}">${escapeHtml(h.headline)}</li>`).join("")}</ul>`;
  } else {
    detail.classList.add("hidden");
  }
}

function selectSymbol(symbol) {
  state.selected = symbol;
  $("alert-symbol").value = symbol;
  $("pos-symbol").value = symbol;
  renderWatchlist($("watchlist"), state.watchlist, { selected: symbol, onSelect: selectSymbol, onRemove: removeSymbol });
  renderSelectedHeader();
  loadChart();
}

// ------------------------------------------------------------------ mutations

async function removeSymbol(symbol) {
  try {
    await api.removeFromWatchlist(symbol);
    if (state.selected === symbol) state.selected = null;
    await loadWatchlist();
  } catch (err) {
    toast(err.message, "error");
  }
}

async function removeAlert(id) {
  try {
    await api.deleteAlert(id);
    await loadAlerts();
  } catch (err) {
    toast(err.message, "error");
  }
}

async function removePosition(id) {
  try {
    await api.deletePosition(id);
    await loadPortfolio();
  } catch (err) {
    toast(err.message, "error");
  }
}

// ------------------------------------------------------------------ events

$("watch-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  const input = $("watch-symbol");
  try {
    const item = await api.addToWatchlist(input.value);
    input.value = "";
    toast(`${item.symbol} added to watchlist`, "success");
    await loadWatchlist();
    selectSymbol(item.symbol);
  } catch (err) {
    toast(err.message, "error");
  }
});

$("alert-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  try {
    const alert = await api.createAlert({
      symbol: $("alert-symbol").value,
      condition: $("alert-condition").value,
      target_price: $("alert-target").value,
    });
    $("alert-target").value = "";
    toast(`Alert set: ${alert.symbol} ${alert.condition} ${fmtMoney(alert.target_price)}`, "success");
    if ("Notification" in window && Notification.permission === "default") Notification.requestPermission();
    await loadAlerts();
  } catch (err) {
    toast(err.message, "error");
  }
});

$("position-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  try {
    await api.addPosition({
      symbol: $("pos-symbol").value,
      quantity: $("pos-qty").value,
      entry_price: $("pos-entry").value,
    });
    $("pos-qty").value = "";
    $("pos-entry").value = "";
    toast("Position added", "success");
    await loadPortfolio();
  } catch (err) {
    toast(err.message, "error");
  }
});

$("ranges").addEventListener("click", (e) => {
  const btn = e.target.closest("button[data-days]");
  if (!btn) return;
  document.querySelectorAll("#ranges button").forEach((b) => b.classList.toggle("active", b === btn));
  state.days = Number(btn.dataset.days);
  loadChart();
});

$("reset-zoom").addEventListener("click", () => chart.resetZoom());

const toggle = $("sentiment-toggle");
toggle.checked = state.sentiment;
toggle.addEventListener("change", () => {
  state.sentiment = toggle.checked;
  localStorage.setItem(SENTIMENT_KEY, String(state.sentiment));
  loadWatchlist();
});

// ------------------------------------------------------------------ boot

(async function init() {
  try {
    const health = await api.health();
    $("provider-badge").textContent = `data: ${health.providers.join(" → ")}`;
  } catch {
    $("provider-badge").textContent = "backend offline";
  }
  await loadWatchlist();
  await Promise.all([loadAlerts(), loadPortfolio()]);
  setInterval(loadWatchlist, POLL_QUOTES_MS);
  setInterval(loadAlerts, POLL_ALERTS_MS);
  setInterval(loadPortfolio, POLL_PORTFOLIO_MS);
})();
