/**
 * Modulo de graficas historicas con Chart.js local (CERO CDNs).
 */
export class ChartsController {
  constructor() {
    this.chartAmbiente = null;
    this.chartEnergia = null;
  }

  _formatLabel(isoString) {
    const d = new Date(isoString);
    return d.toLocaleString("es-NI", {
      month: "2-digit",
      day: "2-digit",
      hour: "2-digit",
      minute: "2-digit",
      hour12: false,
    });
  }

  _aggregateSeries(lecturas, variable) {
    const buckets = new Map();
    for (const r of lecturas) {
      if (r.variable !== variable || r.valor === null || r.es_anomalia) continue;
      // Agrupar por minuto ISO para combinar zonas limpiamente cuando no hay filtro de zona
      const key = r.marca_tiempo.slice(0, 16);
      if (!buckets.has(key)) buckets.set(key, []);
      buckets.get(key).push(Number(r.valor));
    }

    const keys = Array.from(buckets.keys()).sort();
    const isSum = variable === "consumo_w" || variable === "ocupacion";
    return keys.map((k) => {
      const arr = buckets.get(k);
      const val = isSum
        ? arr.reduce((a, b) => a + b, 0)
        : arr.reduce((a, b) => a + b, 0) / arr.length;
      return { x: this._formatLabel(k), y: Number(val.toFixed(2)) };
    });
  }

  render(lecturas) {
    if (typeof window.Chart === "undefined") return;

    const tempPts = this._aggregateSeries(lecturas, "temperatura");
    const humPts = this._aggregateSeries(lecturas, "humedad");
    const consPts = this._aggregateSeries(lecturas, "consumo_w");
    const ocupPts = this._aggregateSeries(lecturas, "ocupacion");

    const labelsAmb = tempPts.length >= humPts.length ? tempPts.map((p) => p.x) : humPts.map((p) => p.x);
    const labelsEne = consPts.length >= ocupPts.length ? consPts.map((p) => p.x) : ocupPts.map((p) => p.x);

    const ctxAmb = document.getElementById("chart-ambiente");
    if (ctxAmb) {
      if (this.chartAmbiente) this.chartAmbiente.destroy();
      this.chartAmbiente = new window.Chart(ctxAmb, {
        type: "line",
        data: {
          labels: labelsAmb,
          datasets: [
            {
              label: "Temperatura (°C)",
              data: tempPts.map((p) => p.y),
              borderColor: "#dc2626",
              backgroundColor: "rgba(220, 38, 38, 0.10)",
              borderWidth: 2,
              pointRadius: 1.5,
              tension: 0.25,
              yAxisID: "yTemp",
            },
            {
              label: "Humedad (%)",
              data: humPts.map((p) => p.y),
              borderColor: "#1d4ed8",
              backgroundColor: "rgba(29, 78, 216, 0.08)",
              borderWidth: 2,
              pointRadius: 1.5,
              tension: 0.25,
              yAxisID: "yHum",
            },
          ],
        },
        options: {
          responsive: true,
          maintainAspectRatio: false,
          interaction: { mode: "index", intersect: false },
          plugins: { legend: { position: "top", labels: { boxWidth: 12, font: { size: 11 } } } },
          scales: {
            x: { ticks: { maxTicksLimit: 7, font: { size: 10 } } },
            yTemp: { type: "linear", position: "left", title: { display: true, text: "°C" } },
            yHum: { type: "linear", position: "right", grid: { drawOnChartArea: false }, title: { display: true, text: "%" } },
          },
        },
      });
    }

    const ctxEne = document.getElementById("chart-energia");
    if (ctxEne) {
      if (this.chartEnergia) this.chartEnergia.destroy();
      this.chartEnergia = new window.Chart(ctxEne, {
        type: "line",
        data: {
          labels: labelsEne,
          datasets: [
            {
              label: "Consumo (W)",
              data: consPts.map((p) => p.y),
              borderColor: "#b45309",
              backgroundColor: "rgba(180, 83, 9, 0.12)",
              fill: true,
              borderWidth: 2,
              pointRadius: 1.5,
              tension: 0.2,
              yAxisID: "yW",
            },
            {
              label: "Ocupación (personas)",
              data: ocupPts.map((p) => p.y),
              borderColor: "#15803d",
              backgroundColor: "rgba(21, 128, 61, 0.10)",
              borderWidth: 2,
              pointRadius: 1.5,
              tension: 0.2,
              yAxisID: "yOcup",
            },
          ],
        },
        options: {
          responsive: true,
          maintainAspectRatio: false,
          interaction: { mode: "index", intersect: false },
          plugins: { legend: { position: "top", labels: { boxWidth: 12, font: { size: 11 } } } },
          scales: {
            x: { ticks: { maxTicksLimit: 7, font: { size: 10 } } },
            yW: { type: "linear", position: "left", title: { display: true, text: "Watts" } },
            yOcup: { type: "linear", position: "right", grid: { drawOnChartArea: false }, title: { display: true, text: "Personas" } },
          },
        },
      });
    }
  }
}
