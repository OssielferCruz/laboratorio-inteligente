import { ChartsController } from "./charts.js";
import { Twin3DController } from "./twin3d.js";

const STORAGE_KEY = "ulsa_lab_auth";
const HOUR_MS = 3600000;
const variables = {
  temperatura: ["Temperatura", "°C"],
  humedad: ["Humedad", "%"],
  ocupacion: ["Ocupación", "personas"],
  consumo_w: ["Consumo", "W"],
};
const views = ["resumen", "alertas", "historico", "equipos", "administracion"];
const byId = (id) => document.getElementById(id);
const state = {
  auth: null,
  view: "resumen",
  zone: "",
  hours: 168,
  customRange: null,
  editingDates: false,
  history: null,
  valueFilters: {},
  equipment: null,
  demo: null,
  historyMode: "charts",
  tablePage: 1,
  tableQuery: null,
  tableRequest: null,
  pendingRefresh: null,
  pendingAlerts: new Set(),
};
const charts = new ChartsController();
const twin3d = new Twin3DController("lab-model-viewer", selectZone);
const dateFormat = new Intl.DateTimeFormat("es-NI", {
  dateStyle: "short",
  timeStyle: "short",
  hour12: false,
});
const formatDate = (value) => value ? dateFormat.format(new Date(value)) : "—";
const detailedDateFormat = new Intl.DateTimeFormat("es-NI", {
  dateStyle: "short",
  timeStyle: "medium",
  hour12: false,
});
const number = new Intl.NumberFormat("es-NI", { maximumFractionDigits: 2 });
const localInputValue = (date) =>
  new Date(date.getTime() - date.getTimezoneOffset() * 60000).toISOString().slice(0, 16);
let toastTimer;
let refreshTimer;

function showToast(message, isError = false) {
  const toast = byId("toast-banner");
  toast.textContent = message;
  toast.classList.toggle("toast-error", isError);
  toast.hidden = false;
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => { toast.hidden = true; }, 6500);
}

function setSyncStatus(ok, text) {
  const status = byId("sync-status");
  status.textContent = text;
  status.classList.toggle("status-ok", ok);
  status.classList.toggle("status-err", !ok);
}

async function apiFetch(path, options = {}) {
  const auth = state.auth;
  const response = await fetch(path, {
    ...options,
    headers: { Authorization: `Bearer ${auth.access_token}` },
  });
  if (response.status === 401 && auth === state.auth) {
    logout("Sesión expirada. Inicia sesión nuevamente.");
  }
  if (!response.ok) throw new Error(`HTTP ${response.status}`);
  return response;
}

function logout(message = "") {
  localStorage.removeItem(STORAGE_KEY);
  state.auth = null;
  state.equipment = null;
  state.demo = null;
  byId("demo-result").hidden = true;
  if (byId("record-detail").open) byId("record-detail").close();
  resetHistory();
  state.pendingRefresh?.abort();
  clearInterval(refreshTimer);
  byId("app-shell").hidden = true;
  byId("login-screen").hidden = false;
  byId("login-error").textContent = message;
  byId("login-error").hidden = !message;
  byId("login-username").focus();
}

function showView() {
  const requested = window.location.hash.slice(1);
  state.view = views.includes(requested) ? requested : "resumen";
  if (state.view === "administracion" && state.auth?.rol !== "admin") state.view = "resumen";
  for (const view of views) byId(view).hidden = view !== state.view;
  for (const link of document.querySelectorAll(".section-nav a")) {
    if (link.hash === `#${state.view}`) link.setAttribute("aria-current", "page");
    else link.removeAttribute("aria-current");
  }
  byId("zone-toolbar").hidden = state.view === "administracion";
  if (state.view === "historico") renderHistory();
  if (state.view === "administracion") loadBackups();
}

function enterApp(auth) {
  state.auth = auth;
  byId("user-badge").textContent = `${auth.username} · ${auth.rol === "admin" ? "Administración" : "Mantenimiento"}`;
  byId("admin-nav").hidden = auth.rol !== "admin";
  byId("login-screen").hidden = true;
  byId("app-shell").hidden = false;
  showView();
  refreshAll();
  clearInterval(refreshTimer);
  refreshTimer = setInterval(() => {
    if (!state.pendingRefresh) refreshAll(true);
  }, 15000);
}

function selectZone(zone) {
  state.zone = zone;
  byId("select-zona").value = zone;
  twin3d.setSelectedZone(zone);
  resetHistory();
  refreshAll();
}

function historyFilters() {
  if (state.view === "historico" && state.historyMode === "table" && state.history) {
    const { fecha_inicio, fecha_fin } = state.history.filters;
    return { fecha_inicio, fecha_fin, zona: state.zone };
  }
  const end = new Date();
  const range = state.customRange ?? {
    fecha_inicio: new Date(end.getTime() - state.hours * HOUR_MS).toISOString(),
    fecha_fin: end.toISOString(),
  };
  return { ...range, zona: state.zone };
}

function query(filters) {
  return new URLSearchParams(Object.entries(filters).filter(([, value]) => value));
}

function resetHistory() {
  state.history = null;
  state.tableRequest?.abort();
  state.tableQuery = null;
  state.tablePage = 1;
  byId("history-table-wrap").hidden = true;
  byId("history-pagination").hidden = true;
  byId("btn-history-retry").hidden = true;
  byId("history-table-status").textContent = "";
  byId("btn-exportar-csv").disabled = true;
  byId("history-range").textContent = "Consultando período…";
  byId("history-empty").hidden = true;
  byId("chart-box-ambiente").hidden = true;
  byId("chart-box-energia").hidden = true;
}

function renderHistory() {
  const tableView = state.historyMode === "table";
  byId("history-charts").hidden = tableView;
  byId("history-table").hidden = !tableView;
  const history = state.history;
  const awaitingDates = state.editingDates;
  if (!history || awaitingDates) {
    byId("btn-exportar-csv").disabled = true;
    if (awaitingDates) byId("history-range").textContent = "Selecciona las fechas y aplica el rango.";
    return;
  }
  const { data, filters } = history;
  const interval = tableView ? "" : ` · Intervalos de ${data.intervalo_minutos} min`;
  const zoneLabel = byId("select-zona").selectedOptions[0]?.textContent;
  byId("history-range").textContent = `${zoneLabel} · ${formatDate(filters.fecha_inicio)} – ${formatDate(filters.fecha_fin)}${interval}`;
  if (state.view === "historico") {
    if (tableView) loadHistoryTable(filters);
    else charts.render(data, filters);
  }
  byId("btn-exportar-csv").disabled = false;
}

async function loadHistoryTable(filters, page) {
  const orden = byId("history-order").value;
  const por_pagina = byId("history-size").value;
  const options = { ...filters, orden, por_pagina };
  const key = query(options).toString();
  if (page === undefined && key === state.tableQuery) return;
  state.tableRequest?.abort();
  const controller = new AbortController();
  state.tableRequest = controller;
  state.tableQuery = key;
  state.tablePage = page ?? 1;
  const table = byId("history-table-wrap");
  const pagination = byId("history-pagination");
  const status = byId("history-table-status");
  const previous = byId("btn-history-prev");
  const next = byId("btn-history-next");
  const retry = byId("btn-history-retry");
  const params = query({ ...options, pagina: state.tablePage });
  previous.disabled = true;
  next.disabled = true;
  retry.hidden = true;
  if (page === undefined) {
    table.hidden = true;
    pagination.hidden = true;
  }
  status.textContent = "Cargando lecturas…";
  try {
    const response = await apiFetch(`/api/v1/reportes/historico/lecturas?${params}`, { signal: controller.signal });
    const result = await response.json();
    if (controller.signal.aborted) return;
    state.tablePage = result.pagina;
    const start = (result.pagina - 1) * result.por_pagina;
    const end = start + result.lecturas.length;
    const body = byId("history-table-body");
    body.replaceChildren();
    for (const lectura of result.lecturas) {
      const row = body.insertRow();
      const [label, unit] = variables[lectura.variable] ?? [lectura.variable, lectura.unidad];
      tableCell(row, detailedDateFormat.format(new Date(lectura.marca_tiempo)));
      tableCell(row, lectura.puesto_id);
      tableCell(row, label);
      tableCell(row, lectura.valor == null ? "—" : `${number.format(lectura.valor)} ${unit}`, "reading-value");
      tableAction(row, "Ver lectura", () => showReading(lectura));
    }
    const byValue = orden.startsWith("valor");
    byId("history-date-heading").removeAttribute("aria-sort");
    byId("history-value-heading").removeAttribute("aria-sort");
    byId(byValue ? "history-value-heading" : "history-date-heading").setAttribute(
      "aria-sort", ["antiguas", "valor_asc"].includes(orden) ? "ascending" : "descending",
    );
    table.hidden = result.total === 0;
    pagination.hidden = result.total <= result.por_pagina;
    status.textContent = result.total
      ? `Mostrando ${number.format(start + 1)}–${number.format(end)} de ${number.format(result.total)} lecturas`
      : "Sin lecturas válidas para los filtros elegidos.";
    previous.disabled = result.pagina <= 1;
    next.disabled = end >= result.total;
  } catch {
    if (controller.signal.aborted) return;
    table.hidden = true;
    pagination.hidden = true;
    retry.hidden = false;
    status.textContent = "No se pudo cargar la tabla de lecturas.";
  }
}

function renderKPIs(resumen, history, filters) {
  const zonas = resumen.zonas.filter((zone) => !filters.zona || zone.id === filters.zona);
  const latest = [];
  for (const [variable, [, unit]] of Object.entries(variables)) {
    const card = byId(`kpi-${variable}`);
    const set = (field, value) => { card.querySelector(`[data-field="${field}"]`).textContent = value; };
    const readings = zonas.map((zone) => zone.variables[variable]).filter((r) => r?.ultimo_valor != null);
    latest.push(...readings.map((reading) => Date.parse(reading.ultima_fecha)).filter(Number.isFinite));
    const sum = readings.reduce((total, reading) => total + reading.ultimo_valor, 0);
    const accumulated = variable === "consumo_w" || variable === "ocupacion";
    const actual = accumulated ? sum : sum / readings.length;
    const stats = history.estadisticas[variable];
    const trends = { subiendo: "↑ Subiendo", bajando: "↓ Bajando", estable: "→ Estable" };
    set("actual", readings.length ? `${number.format(actual)} ${unit}` : "—");
    set("tendencia", stats ? trends[stats.tendencia] : "Sin datos del período");
    set("minmax", stats ? `${number.format(stats.minimo)} / ${number.format(stats.maximo)}` : "—");
    set("promedio", stats ? `${number.format(stats.promedio)} ${unit}` : "—");
    if (variable === "consumo_w") {
      const energy = stats?.energia_kwh_periodo;
      set("kwh", energy != null ? `${number.format(energy)} kWh` : "—");
    }
  }
  byId("latest-reading-label").textContent = latest.length
    ? `Última lectura disponible · ${formatDate(Math.max(...latest))}`
    : "Sin lecturas disponibles";
  byId("kpi-period-label").textContent =
    `Estadísticas del período · ${formatDate(filters.fecha_inicio)} – ${formatDate(filters.fecha_fin)}`;
  const active = zonas.reduce((count, zone) => count + zone.alertas_activas, 0);
  const alertCount = byId("overview-alert-count");
  alertCount.textContent = active === 1 ? "1 alerta activa" : `${active} alertas activas`;
  alertCount.classList.toggle("has-alert", active > 0);
  byId("nav-alert-count").textContent = active;
  byId("nav-alert-count").hidden = active === 0;
}

function tableCell(row, text, className = "") {
  const cell = row.insertCell();
  cell.textContent = text;
  cell.className = className;
  return cell;
}

function tableAction(row, label, onClick) {
  const button = document.createElement("button");
  button.type = "button";
  button.className = "btn btn-outline btn-sm";
  button.textContent = label;
  button.addEventListener("click", onClick);
  tableCell(row, "").append(button);
}

function showDetail(title, fields, actions) {
  const dialog = byId("record-detail");
  byId("detail-title").textContent = title;
  const details = byId("detail-fields");
  details.replaceChildren();
  for (const [label, value] of fields) {
    const name = document.createElement("dt");
    const text = document.createElement("dd");
    name.textContent = label;
    text.textContent = value;
    details.append(name, text);
  }
  const buttons = byId("detail-actions");
  buttons.replaceChildren();
  for (const [label, action] of actions) {
    const button = document.createElement("button");
    button.type = "button";
    button.className = "btn btn-primary btn-sm";
    button.textContent = label;
    button.addEventListener("click", () => {
      dialog.close();
      action();
    });
    buttons.append(button);
  }
  dialog.showModal();
}

function displayValue(variable, value, fallbackUnit = "") {
  return value == null ? "—" : `${number.format(value)} ${variables[variable]?.[1] ?? fallbackUnit}`;
}

function exploreReading(zone, variable, date, mode = "table") {
  const minute = 60000;
  const time = Date.parse(date);
  const start = new Date(Math.floor((time - 30 * minute) / minute) * minute);
  const end = new Date(Math.ceil((time + 30 * minute) / minute) * minute);
  byId("select-periodo").value = "custom";
  byId("custom-dates").hidden = false;
  for (const input of dateInputs) {
    input.disabled = false;
    input.required = true;
  }
  byId("input-fecha-inicio").value = localInputValue(start);
  byId("input-fecha-fin").value = localInputValue(end);
  byId("select-variable").value = variable;
  state.customRange = { fecha_inicio: start.toISOString(), fecha_fin: end.toISOString() };
  state.editingDates = false;
  byId("history-error").hidden = true;
  clearValueFilters();
  setHistoryMode(mode);
  window.location.hash = "historico";
  selectZone(zone);
}

function showReading(reading) {
  showDetail(`Lectura #${reading.id}`, [
    ["Fecha y hora", detailedDateFormat.format(new Date(reading.marca_tiempo))],
    ["Zona", reading.puesto_id],
    ["Variable", variables[reading.variable]?.[0] ?? reading.variable],
    ["Valor registrado", displayValue(reading.variable, reading.valor, reading.unidad)],
  ], [["Ver gráfica alrededor de esta lectura", () =>
    exploreReading(reading.puesto_id, reading.variable, reading.marca_tiempo, "charts")]]);
}

function emptyRow(body, message, columns = 8) {
  const cell = tableCell(body.insertRow(), message, "empty-cell");
  cell.colSpan = columns;
}

function renderAlerts(alerts) {
  const activeCount = alerts.filter((alert) => alert.estado === "activa").length;
  byId("alerts-summary").textContent = `${alerts.length} resultados · ${activeCount} activas en la lista`;
  const body = byId("alerts-tbody");
  const focused = body.contains(document.activeElement) ? document.activeElement.dataset.alertAction : null;
  body.replaceChildren();
  if (!alerts.length) emptyRow(body, "Sin alertas para los filtros elegidos.");
  for (const alert of alerts) {
    const row = body.insertRow();
    const active = alert.estado === "activa";
    row.classList.toggle("highlight-row", state.demo?.lecturas.some((reading) => reading.alerta_id === alert.id) ?? false);
    const [label, unit] = variables[alert.variable] ?? [alert.variable, ""];
    tableCell(row, formatDate(alert.creada_en));
    tableCell(row, alert.puesto_id, "table-emphasis");
    tableCell(row, label);
    tableCell(row, `${number.format(alert.valor_detectado)} ${unit}`);
    tableCell(row, alert.umbral_ref);
    const severity = document.createElement("span");
    severity.className = `badge ${alert.severidad === "alta" ? "badge-alta" : "badge-media"}`;
    severity.textContent = alert.severidad === "alta" ? "Alta" : "Media";
    tableCell(row, "").append(severity);
    tableCell(row, active ? "Activa" : "Atendida", active ? "alert-text" : "");
    const action = tableCell(row, "", "row-actions");
    const detail = document.createElement("button");
    detail.type = "button";
    detail.className = "btn btn-outline btn-sm";
    detail.textContent = "Ver detalle";
    detail.dataset.alertAction = `detalle-${alert.id}`;
    detail.addEventListener("click", () => showAlert(alert));
    action.append(detail);
    if (focused === detail.dataset.alertAction) detail.focus({ preventScroll: true });
    if (active) {
      const button = document.createElement("button");
      button.type = "button";
      button.className = "btn btn-outline btn-sm";
      button.textContent = "Atender";
      button.dataset.id = alert.id;
      button.dataset.alertAction = `atender-${alert.id}`;
      button.disabled = state.pendingAlerts.has(button.dataset.id);
      action.append(button);
      if (button.dataset.alertAction === focused) button.focus({ preventScroll: true });
    }
  }
}

function showAlert(alert) {
  showDetail(`Alerta #${alert.id}`, [
    ["Zona", alert.puesto_id],
    ["Fecha y hora", detailedDateFormat.format(new Date(alert.creada_en))],
    ["Variable", variables[alert.variable]?.[0] ?? alert.variable],
    ["Valor detectado", displayValue(alert.variable, alert.valor_detectado)],
    ["Regla aplicada", alert.umbral_ref],
    ["Severidad", alert.severidad],
    ["Estado", alert.estado],
  ], [["Consultar lecturas cercanas", () =>
    exploreReading(alert.puesto_id, alert.variable, alert.creada_en)]]);
}

function equipmentFresh(pc) {
  const maxAge = pc.origen === "real" ? 2 : 15;
  return Date.now() - Date.parse(pc.marca_tiempo) <= maxAge * 60000;
}

function equipmentMetric(row, value) {
  const cell = tableCell(row, "");
  const content = document.createElement("span");
  content.className = "equipment-metric";
  const meter = document.createElement("meter");
  meter.max = 100;
  meter.high = 85;
  meter.optimum = 0;
  meter.value = value;
  meter.setAttribute("aria-hidden", "true");
  content.append(meter, `${number.format(value)} %`);
  cell.append(content);
}

function renderPCs(equipos) {
  state.equipment = equipos;
  const name = byId("equipment-search").value.trim().toLowerCase();
  const origin = byId("equipment-origin").value;
  const status = byId("equipment-state").value;
  const order = byId("equipment-order").value;
  const body = byId("pcs-tbody");
  const rows = Object.values(equipos.por_zona).flat().filter((pc) => {
    const current = equipmentFresh(pc) ? pc.estado_energia : "sin-actualizar";
    return pc.equipo_id.toLowerCase().includes(name) && (!origin || pc.origen === origin)
      && (!status || current === status);
  }).sort((a, b) => {
    if (order === "marca_tiempo") return Date.parse(b.marca_tiempo) - Date.parse(a.marca_tiempo);
    if (order !== "equipo") return b[order] - a[order];
    return (b.origen === "real") - (a.origen === "real") || a.equipo_id.localeCompare(b.equipo_id);
  });
  const stale = rows.filter((pc) => !equipmentFresh(pc)).length;
  byId("pcs-summary-badge").textContent = `${rows.length} de ${equipos.total_equipos} equipos · ${stale} sin actualizar`;
  body.replaceChildren();
  if (!rows.length) emptyRow(body, "No hay equipos que coincidan con estos filtros.", 9);
  for (const pc of rows) {
    const row = body.insertRow();
    if (pc.origen === "real") row.className = "real-equipment";
    tableCell(row, pc.equipo_id, "table-emphasis");
    tableCell(row, pc.zona_id);
    const reportedStatus = pc.estado_energia === "encendida" ? "Encendida" : "Apagada";
    const fresh = equipmentFresh(pc);
    tableCell(row, fresh ? reportedStatus : "Sin actualizar", fresh ? "" : "stale-text");
    equipmentMetric(row, pc.cpu_pct);
    equipmentMetric(row, pc.ram_pct);
    tableCell(row, `${number.format(pc.uptime_horas)} h`);
    tableCell(row, pc.origen === "real" ? "Real" : "Simulado", "table-emphasis");
    tableCell(row, detailedDateFormat.format(new Date(pc.marca_tiempo)));
    tableAction(row, "Ver equipo", () => showDetail(pc.equipo_id, [
      ["Zona", pc.zona_id],
      ["Origen", pc.origen === "real" ? "Real" : "Simulado"],
      ["Último estado recibido", `${reportedStatus}${fresh ? "" : " (sin actualizar)"}`],
      ["Última lectura", detailedDateFormat.format(new Date(pc.marca_tiempo))],
      ["CPU", `${number.format(pc.cpu_pct)} %`],
      ["RAM", `${number.format(pc.ram_pct)} %`],
      ["Tiempo encendida", `${number.format(pc.uptime_horas)} h`],
    ], [["Ver zona en el gemelo 3D", () => {
      window.location.hash = "resumen";
      selectZone(pc.zona_id);
    }]]));
  }
}

async function refreshAll(silent = false) {
  if (!state.auth) return;
  state.pendingRefresh?.abort();
  const controller = new AbortController();
  state.pendingRefresh = controller;
  const { signal } = controller;
  const overviewFilters = historyFilters();
  const zone = query({ zona: overviewFilters.zona });
  const alertFilters = query({
    zona: overviewFilters.zona,
    estado: byId("select-estado-alerta").value,
    severidad: byId("select-severidad-alerta").value,
    variable: byId("select-variable-alerta").value,
  });
  const viewFilters = { ...overviewFilters, variable: byId("select-variable").value, ...state.valueFilters };
  const hasValueFilter = Object.keys(state.valueFilters).length > 0;

  try {
    const paths = [
      "/api/v1/dashboard/resumen?horas=1",
      `/api/v1/reportes/historico?${query(overviewFilters)}`,
      `/api/v1/alertas?${alertFilters}`,
      `/api/v1/equipos/estado?${zone}`,
    ];
    if (hasValueFilter) paths.push(`/api/v1/reportes/historico?${query(viewFilters)}`);
    const [overview, history, alerts, equipment, filteredHistory] = await Promise.all(paths.map(async (path) =>
      (await apiFetch(path, { signal })).json()
    ));
    if (signal.aborted) return;
    state.history = { data: filteredHistory ?? history, filters: viewFilters };
    twin3d.updateZones(overview.zonas);
    renderKPIs(overview, history, overviewFilters);
    renderHistory();
    renderAlerts(alerts);
    renderPCs(equipment);
    setSyncStatus(true, `En línea · ${new Date().toLocaleTimeString("es-NI", { hour12: false })}`);
  } catch {
    if (signal.aborted) return;
    setSyncStatus(false, "Sin actualizar");
    if (!state.history && byId("select-periodo").value !== "custom") {
      byId("history-range").textContent = "No se pudo cargar el período.";
    }
    if (!silent) showToast("No se pudo actualizar el tablero desde el servidor.", true);
  } finally {
    if (state.pendingRefresh === controller) state.pendingRefresh = null;
  }
}

byId("login-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  const err = byId("login-error");
  const button = event.submitter;
  err.hidden = true;
  button.disabled = true;
  try {
    const response = await fetch("/api/v1/auth/login", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        username: byId("login-username").value.trim(),
        password: byId("login-password").value,
      }),
    });
    if (!response.ok) {
      err.textContent = response.status === 401 || response.status === 422
        ? "Usuario o contraseña incorrectos."
        : "El servidor de inicio de sesión no está disponible.";
      err.hidden = false;
      return;
    }
    const auth = await response.json();
    localStorage.setItem(STORAGE_KEY, JSON.stringify(auth));
    byId("login-password").value = "";
    enterApp(auth);
  } catch {
    err.textContent = "No se pudo conectar con el servidor.";
    err.hidden = false;
  } finally {
    button.disabled = false;
  }
});

window.addEventListener("hashchange", showView);
byId("btn-logout").addEventListener("click", () => logout());
byId("btn-refresh").addEventListener("click", () => {
  resetHistory();
  refreshAll();
  if (state.view === "administracion") loadBackups();
});
byId("select-zona").addEventListener("change", (event) => selectZone(event.target.value));

function setHistoryMode(mode) {
  state.historyMode = mode;
  byId("btn-history-charts").setAttribute("aria-pressed", mode === "charts");
  byId("btn-history-table").setAttribute("aria-pressed", mode === "table");
}

for (const mode of ["charts", "table"]) {
  byId(`btn-history-${mode}`).addEventListener("click", () => {
    setHistoryMode(mode);
    renderHistory();
  });
}
for (const id of ["history-order", "history-size"]) {
  byId(id).addEventListener("change", renderHistory);
}
for (const [id, offset] of [["btn-history-prev", -1], ["btn-history-next", 1], ["btn-history-retry", 0]]) {
  byId(id).addEventListener("click", () => {
    if (state.history && !state.editingDates) loadHistoryTable(state.history.filters, state.tablePage + offset);
  });
}

const dateInputs = [byId("input-fecha-inicio"), byId("input-fecha-fin")];
for (const input of dateInputs) {
  input.addEventListener("input", () => {
    state.editingDates = true;
    resetHistory();
    renderHistory();
  });
}
byId("select-periodo").addEventListener("change", (event) => {
  const custom = event.target.value === "custom";
  state.editingDates = custom;
  byId("custom-dates").hidden = !custom;
  byId("history-error").hidden = true;
  for (const input of dateInputs) {
    input.disabled = !custom;
    input.required = custom;
  }
  if (custom) {
    const end = new Date();
    dateInputs[0].value ||= localInputValue(new Date(end.getTime() - 24 * HOUR_MS));
    dateInputs[1].value ||= localInputValue(end);
    resetHistory();
    renderHistory();
    return;
  }
  state.hours = Number(event.target.value);
  state.customRange = null;
  resetHistory();
  refreshAll();
});

byId("history-filters").addEventListener("submit", (event) => {
  event.preventDefault();
  if (byId("select-periodo").value !== "custom") return;
  const [start, end] = dateInputs.map((input) => new Date(input.value));
  const valid = end - start > 0 && end - start <= 168 * HOUR_MS;
  const err = byId("history-error");
  err.hidden = valid;
  if (!valid) {
    err.textContent = "Elige una fecha final posterior a la inicial, con un máximo de 7 días.";
    return;
  }
  state.customRange = { fecha_inicio: start.toISOString(), fecha_fin: end.toISOString() };
  state.editingDates = false;
  resetHistory();
  refreshAll();
});

function clearValueFilters() {
  const variable = byId("select-variable").value;
  state.valueFilters = {};
  byId("history-min").value = "";
  byId("history-max").value = "";
  for (const id of ["history-min", "history-max", "btn-apply-values"]) byId(id).disabled = !variable;
  byId("btn-clear-values").disabled = true;
  byId("values-status").textContent = variable
    ? `Sin límites aplicados · unidad: ${variables[variable][1]}`
    : "Elige una variable para filtrar sus valores.";
  const order = byId("history-order");
  for (const option of order.options) {
    if (option.value.startsWith("valor")) option.disabled = !variable;
  }
  if (order.selectedOptions[0]?.disabled) order.value = "recientes";
}

byId("select-variable").addEventListener("change", () => {
  clearValueFilters();
  resetHistory();
  refreshAll();
});
byId("history-values").addEventListener("submit", (event) => {
  event.preventDefault();
  const min = byId("history-min").value;
  const max = byId("history-max").value;
  if (min !== "" && max !== "" && Number(min) > Number(max)) {
    byId("values-status").textContent = "El mínimo debe ser menor o igual que el máximo.";
    return;
  }
  state.valueFilters = { ...(min !== "" && { valor_min: min }), ...(max !== "" && { valor_max: max }) };
  const unit = variables[byId("select-variable").value][1];
  byId("values-status").textContent = min || max
    ? [min !== "" && `Desde ${min} ${unit}`, max !== "" && `Hasta ${max} ${unit}`].filter(Boolean).join(" · ")
    : `Sin límites aplicados · unidad: ${unit}`;
  byId("btn-clear-values").disabled = !(min || max);
  resetHistory();
  refreshAll();
});
byId("btn-clear-values").addEventListener("click", () => {
  clearValueFilters();
  resetHistory();
  refreshAll();
});

for (const id of ["select-estado-alerta", "select-severidad-alerta", "select-variable-alerta"]) {
  byId(id).addEventListener("change", () => refreshAll());
}
byId("equipment-search").addEventListener("input", () => {
  if (state.equipment) renderPCs(state.equipment);
});
for (const id of ["equipment-origin", "equipment-state", "equipment-order"]) {
  byId(id).addEventListener("change", () => {
    if (state.equipment) renderPCs(state.equipment);
  });
}

byId("alerts-tbody").addEventListener("click", async (event) => {
  const button = event.target.closest("button[data-id]");
  const id = button?.dataset.id;
  if (!id || state.pendingAlerts.has(id)) return;
  state.pendingAlerts.add(id);
  button.disabled = true;
  try {
    await apiFetch(`/api/v1/alertas/${id}/atender`, { method: "PATCH" });
    showToast(`Alerta #${id} marcada como atendida.`);
    await refreshAll();
  } catch {
    showToast("No se pudo atender la alerta.", true);
  } finally {
    state.pendingAlerts.delete(id);
    button.disabled = false;
    const current = byId("alerts-tbody").querySelector(`button[data-id="${id}"]`);
    if (current) current.disabled = false;
  }
});

byId("btn-exportar-csv").addEventListener("click", async () => {
  const filters = state.history?.filters;
  if (!filters) return;
  try {
    const response = await apiFetch(`/api/v1/reportes/exportar-csv?${query(filters)}`);
    const url = URL.createObjectURL(await response.blob());
    const link = document.createElement("a");
    link.href = url;
    link.download = `reporte_lab_ulsa_${filters.zona || "todas"}.csv`;
    document.body.append(link);
    link.click();
    link.remove();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
    showToast("Reporte CSV descargado.");
  } catch {
    showToast("No se pudo descargar el CSV.", true);
  }
});

async function adminAction(button, path, onSuccess, errorMessage) {
  button.disabled = true;
  try {
    const response = await apiFetch(path, { method: "POST" });
    onSuccess(await response.json());
  } catch {
    showToast(errorMessage, true);
  } finally {
    button.disabled = false;
  }
}

const demoDescriptions = {
  temperatura: "Registra 30,8 °C en el Rack y evalúa el umbral de temperatura.",
  humedad: "Registra 78 % de humedad en la fila izquierda y evalúa si se genera una alerta.",
  ocupacion: "Simula tres personas en la isla central durante una hora fuera de jornada.",
  consumo: "Simula un pico nocturno o dos mediciones altas consecutivas en horario operativo.",
  invalida: "Envía 150 % de humedad. Se marca como anomalía y queda fuera del histórico válido.",
  normal: "Registra 23,4 °C en el Rack. Permite observar el ingreso de un dato dentro de rango.",
};
const demoSelect = byId("demo-case");
const updateDemoDescription = () => {
  byId("demo-description").textContent = demoDescriptions[demoSelect.value];
};
demoSelect.addEventListener("change", updateDemoDescription);
updateDemoDescription();

byId("btn-inyectar-demo").addEventListener("click", (event) => adminAction(
  event.currentTarget,
  `/api/v1/admin/escenarios-demo/${demoSelect.value}`,
  (result) => {
    state.demo = result;
    const alertCount = result.lecturas.filter((reading) => reading.alerta_id).length;
    const invalid = result.lecturas.some((reading) => reading.motivo_anomalia);
    const title = demoSelect.querySelector(`option[value="${result.caso}"]`).textContent;
    const expected = invalid ? "Lectura excluida por validación"
      : alertCount ? `${alertCount === 1 ? "1 alerta generada" : `${alertCount} alertas generadas`}`
      : "Sin alerta nueva";
    byId("demo-result-summary").textContent = `${title} · ${expected}`;
    const evidence = byId("demo-readings");
    evidence.replaceChildren(...result.lecturas.map((reading) => {
      const item = document.createElement("li");
      const info = [
        reading.puesto_id, displayValue(reading.variable, reading.valor),
        detailedDateFormat.format(new Date(reading.marca_tiempo)), `Lectura #${reading.lectura_id}`,
        reading.alerta_id && `Alerta #${reading.alerta_id}`, reading.motivo_anomalia,
      ];
      item.textContent = info.filter(Boolean).join(" · ");
      return item;
    }));
    byId("btn-demo-alerts").hidden = !alertCount;
    byId("demo-result").hidden = false;
    refreshAll();
  },
  "No se pudo ejecutar el caso simulado."
));
byId("btn-demo-history").addEventListener("click", () => {
  const reading = state.demo.lecturas.at(-1);
  exploreReading(reading.puesto_id, reading.variable, reading.marca_tiempo);
});
byId("btn-demo-alerts").addEventListener("click", async () => {
  const reading = state.demo.lecturas.findLast((item) => item.alerta_id);
  try {
    const response = await apiFetch(`/api/v1/alertas?alerta_id=${reading.alerta_id}`);
    const [alert] = await response.json();
    if (!alert) throw new Error("Alerta no disponible");
    byId("select-estado-alerta").value = alert.estado;
    byId("select-severidad-alerta").value = "";
    byId("select-variable-alerta").value = alert.variable;
    window.location.hash = "alertas";
    selectZone(alert.puesto_id);
    showAlert(alert);
  } catch {
    showToast("No se pudo abrir la alerta de demostración.", true);
  }
});

async function loadBackups() {
  const list = byId("backup-history");
  const auth = state.auth;
  if (auth?.rol !== "admin") return;
  try {
    const response = await apiFetch("/api/v1/admin/respaldos");
    const backups = await response.json();
    if (state.auth !== auth) return;
    const entries = backups.slice(0, 4).map((backup) =>
      `${formatDate(backup.ejecutado_en)} · ${backup.estado} · ${backup.tamano_kb} KB · ${backup.archivo_sql}`);
    renderBackupList(list, entries.length ? entries : ["Aún no hay respaldos registrados."]);
  } catch {
    if (state.auth === auth) renderBackupList(list, ["No se pudo consultar el registro de respaldos."]);
  }
}

function renderBackupList(list, entries) {
  list.replaceChildren(...entries.map((entry) => {
    const item = document.createElement("li");
    item.textContent = entry;
    return item;
  }));
}

byId("btn-respaldo").addEventListener("click", (event) => adminAction(
  event.currentTarget,
  "/api/v1/admin/respaldo",
  (result) => {
    showToast(`Respaldo creado: ${result.archivo_sql} (${result.tamano_kb} KB).`);
    loadBackups();
  },
  "No se pudo crear el respaldo."
));

try {
  const auth = JSON.parse(localStorage.getItem(STORAGE_KEY));
  if (auth?.access_token) enterApp(auth);
} catch {
  localStorage.removeItem(STORAGE_KEY);
}
