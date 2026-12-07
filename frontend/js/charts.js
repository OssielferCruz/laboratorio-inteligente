const SERIES = {
  temperatura: { label: "Temperatura (°C)", unit: "°C", color: "#dc2626" },
  humedad: { label: "Humedad (%)", unit: "%", color: "#1d4ed8" },
  consumo_w: { label: "Consumo (W)", unit: "W", color: "#b45309" },
  ocupacion: { label: "Ocupación (personas)", unit: "Personas", color: "#15803d" },
};

const dateLabel = new Intl.DateTimeFormat("es-NI", {
  day: "2-digit",
  month: "2-digit",
  hour: "2-digit",
  minute: "2-digit",
  hour12: false,
});

export class ChartsController {
  constructor() {
    this.charts = new Map();
  }

  render(history, filters) {
    const groups = {
      ambiente: ["temperatura", "humedad"],
      energia: ["consumo_w", "ocupacion"],
    };
    let hasData = false;
    for (const [group, variables] of Object.entries(groups)) {
      const selected = variables.filter((variable) =>
        (!filters.variable || filters.variable === variable) && history.series[variable]?.length
      );
      document.getElementById(`chart-box-${group}`).hidden = !selected.length;
      const previous = this.charts.get(group);
      if (!selected.length) {
        previous?.destroy();
        this.charts.delete(group);
        continue;
      }
      hasData = true;

      const datasets = selected.map((variable) => ({
        label: SERIES[variable].label,
        borderColor: SERIES[variable].color,
        backgroundColor: SERIES[variable].color,
        borderWidth: 2,
        pointRadius: history.series[variable].length < 100 ? 2 : 0,
        spanGaps: 30 * 60000,
        yAxisID: variable,
        data: history.series[variable].map(({ fecha, valor }) => ({
          x: Date.parse(fecha),
          y: valor,
        })),
      }));
      const scales = {
        x: {
          type: "linear",
          min: Date.parse(filters.fecha_inicio),
          max: Date.parse(filters.fecha_fin),
          ticks: { maxTicksLimit: 6, callback: (value) => dateLabel.format(value) },
        },
      };
      selected.forEach((variable, index) => {
        scales[variable] = {
          type: "linear",
          position: index === 0 ? "left" : "right",
          title: { display: true, text: SERIES[variable].unit },
          grid: { drawOnChartArea: index === 0 },
        };
      });
      if (previous) {
        previous.data.datasets = datasets;
        previous.options.scales = scales;
        previous.update("none");
        continue;
      }
      const chart = new window.Chart(document.getElementById(`chart-${group}`), {
        type: "line",
        data: { datasets },
        options: {
          parsing: false,
          animation: false,
          responsive: true,
          maintainAspectRatio: false,
          interaction: { mode: "nearest", axis: "x", intersect: false },
          plugins: {
            tooltip: { callbacks: { title: ([point]) => dateLabel.format(point.parsed.x) } },
          },
          scales,
        },
      });
      this.charts.set(group, chart);
    }
    document.getElementById("history-empty").hidden = hasData;
  }
}
