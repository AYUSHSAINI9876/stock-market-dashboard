// Candlestick chart (TradingView lightweight-charts): wheel to zoom, drag to pan.
/* global LightweightCharts */

const UP = "#22c55e";
const DOWN = "#ef4444";

export function createPriceChart(container) {
  const chart = LightweightCharts.createChart(container, {
    autoSize: true,
    layout: { background: { color: "transparent" }, textColor: "#8b95a8" },
    grid: { vertLines: { color: "#1b2333" }, horzLines: { color: "#1b2333" } },
    rightPriceScale: { borderColor: "#232c3f" },
    timeScale: { borderColor: "#232c3f", rightOffset: 4 },
    crosshair: { mode: LightweightCharts.CrosshairMode.Normal },
    handleScroll: { mouseWheel: true, pressedMouseMove: true, horzTouchDrag: true },
    handleScale: { mouseWheel: true, pinch: true, axisPressedMouseMove: true },
  });

  const candles = chart.addCandlestickSeries({
    upColor: UP, downColor: DOWN, borderVisible: false, wickUpColor: UP, wickDownColor: DOWN,
  });
  candles.priceScale().applyOptions({ scaleMargins: { top: 0.08, bottom: 0.25 } });

  const volume = chart.addHistogramSeries({
    priceFormat: { type: "volume" }, priceScaleId: "vol", lastValueVisible: false, priceLineVisible: false,
  });
  chart.priceScale("vol").applyOptions({ scaleMargins: { top: 0.8, bottom: 0 } });

  const lineOpts = { lineWidth: 1, priceLineVisible: false, lastValueVisible: false, crosshairMarkerVisible: false };
  const sma20 = chart.addLineSeries({ ...lineOpts, color: "#f59e0b" });
  const sma50 = chart.addLineSeries({ ...lineOpts, color: "#60a5fa" });

  let alertLines = [];

  return {
    setData(data) {
      candles.setData(data.candles);
      volume.setData(
        data.candles.map((c) => ({
          time: c.time,
          value: c.volume,
          color: c.close >= c.open ? "rgba(34,197,94,0.35)" : "rgba(239,68,68,0.35)",
        })),
      );
      sma20.setData(data.sma20);
      sma50.setData(data.sma50);
      chart.timeScale().fitContent();
    },

    // Dashed horizontal lines for the selected ticker's active alerts
    setAlerts(alerts) {
      alertLines.forEach((line) => candles.removePriceLine(line));
      alertLines = alerts.map((a) =>
        candles.createPriceLine({
          price: a.target_price,
          color: "#a78bfa",
          lineWidth: 1,
          lineStyle: LightweightCharts.LineStyle.Dashed,
          axisLabelVisible: true,
          title: a.condition === "above" ? "alert ▲" : "alert ▼",
        }),
      );
    },

    resetZoom() {
      chart.timeScale().fitContent();
    },
  };
}
