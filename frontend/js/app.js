import { ChartsController } from "./charts.js";
import { Twin3DController } from "./twin3d.js";

const API_BASE = ""; // Servido por el mismo origen via proxy Nginx (/api/v1/...)
const STORAGE_KEY = "ulsa_lab_auth";

const state = {
  token: null,
  username: null,
  rol: null,
  zona: "",
  horas: 168,
  fechaInicio: "",
  fechaFin: "",
  estadoAlerta: "activa",
  resumen: null,
  refreshTimer: null,
};

const charts = new ChartsController();
const twin3d = new Twin3DController("lab-model-viewer", (zoneId) => {
  state.zona = zoneId;
  document.getElementById("select-zona").value = zoneId;
  refreshAll();
});

// === Utilidades ===
function showToast(message, isError = false) {
  const el = document.getElementById("toast-banner");
  el.textContent = message;
  el.classList.toggle("toast-error", isError);
  el.hidden = false;
  setTimeout(() => {
    el.hidden = true;
  }, 5500);
}

function setSyncStatus(ok, text) {
  const el = document.getElementById("sync-status");
  el.textContent = text;
  el.classList.toggle("status-ok", ok);
  el.classList.toggle("status-err", !ok);
}

function formatDate(iso) {
  if (!iso) return "--";
  return new Date(iso).toLocaleString("es-NI", {
    year: "2-digit",
    month: "2-digit",
    day: "2-digit",
    hour: "2-digit",
    minute: "2-digit",
    hour12: false,
  });
}

function trendBadge(tend) {
  if (tend === "subiendo") return "↑ Subiendo";
  if (tend === "bajando") return "↓ Bajando";
  return "→ Estable";
}

async function apiFetch(path, options = {}) {
  const headers = { ...(options.headers || {}) };
  if (state.token) {
    headers["Authorization"] = `Bearer ${state.token}`;
  }
  const resp = await fetch(`${API_BASE}${path}`, { ...options, headers });
  if (resp.status === 401) {
    logout("Sesión expirada. Inicia sesión nuevamente.");
    throw new Error("Unauthorized");
  }
  return resp;
}

// === Autenticacion ===
function saveAuth(auth) {
  localStorage.setItem(STORAGE_KEY, JSON.stringify(auth));
  state.token = auth.access_token;
  state.username = auth.username;
  state.rol = auth.rol;
}

function loadAuth() {
  try {
    const raw = localStorage.getItem(STORAGE_KEY);
    if (!raw) return false;
    const parsed = JSON.parse(raw);
    if (parsed && parsed.access_token) {
      state.token = parsed.access_token;
      state.username = parsed.username;
      state.rol = parsed.rol;
      return true;
    }
  } catch {
    return false;
  }
  return false;
}

function logout(msg = "") {
  localStorage.removeItem(STORAGE_KEY);
  state.token = null;
  state.username = null;
  state.rol = null;
  if (state.refreshTimer) clearInterval(state.refreshTimer);
  document.getElementById("app-shell").hidden = true;
  document.getElementById("login-screen").hidden = false;
  const errEl = document.getElementById("login-error");
  if (msg) {
    errEl.textContent = msg;
    errEl.hidden = false;
  } else {
    errEl.hidden = true;
  }
}

function enterApp() {
  document.getElementById("login-screen").hidden = true;
  document.getElementById("app-shell").hidden = false;
  document.getElementById("user-badge").textContent = `${state.username} (${state.rol})`;
  document.getElementById("admin-controls").hidden = state.rol !== "admin";
  window.scrollTo({ top: 0, behavior: "instant" });

  refreshAll();
  if (state.refreshTimer) clearInterval(state.refreshTimer);
  state.refreshTimer = setInterval(() => refreshAll(true), 15000);
}

// === Renderizado de KPIs, Alertas y PCs ===
function renderKPIs(resumen) {
  const zonas = state.zona
    ? resumen.zonas.filter((z) => z.id === state.zona)
    : resumen.zonas;

  const labelEl = document.getElementById("chart-zone-label");
  if (labelEl) {
    labelEl.textContent = state.zona
      ? `${state.zona} (${zonas[0]?.nombre || ""})`
      : "Todas las zonas (5)";
  }

  const vars = ["temperatura", "humedad", "ocupacion", "consumo_w"];
  vars.forEach((v) => {
    const card = document.getElementById(`kpi-${v}`);
    if (!card) return;
    const statsList = zonas.map((z) => z.variables?.[v]).filter((s) => s && s.ultimo_valor !== null);

    if (statsList.length === 0) {
      card.querySelector('[data-field="actual"]').textContent = "--";
      return;
    }

    const isSum = v === "ocupacion" || v === "consumo_w";
    const actual = isSum
      ? statsList.reduce((acc, s) => acc + s.ultimo_valor, 0)
      : statsList.reduce((acc, s) => acc + s.ultimo_valor, 0) / statsList.length;
    const prom = isSum
      ? statsList.reduce((acc, s) => acc + (s.promedio || 0), 0)
      : statsList.reduce((acc, s) => acc + (s.promedio || 0), 0) / statsList.length;
    const minVal = Math.min(...statsList.map((s) => s.minimo ?? s.ultimo_valor));
    const maxVal = Math.max(...statsList.map((s) => s.maximo ?? s.ultimo_valor));
    const unidad = statsList[0].unidad;

    const actualStr =
      v === "ocupacion"
        ? `${Math.round(actual)} personas`
        : `${actual.toFixed(1)} ${unidad === "C" ? "°C" : unidad}`;

    card.querySelector('[data-field="actual"]').textContent = actualStr;
    card.querySelector('[data-field="tendencia"]').textContent = trendBadge(statsList[0].tendencia);
    card.querySelector('[data-field="minmax"]').textContent = `${minVal.toFixed(1)} / ${maxVal.toFixed(1)}`;

    if (v === "consumo_w") {
      const kwh = statsList.reduce((acc, s) => acc + (s.energia_kwh_periodo || 0), 0);
      card.querySelector('[data-field="kwh"]').textContent = `${kwh.toFixed(2)} kWh`;
    } else {
      card.querySelector('[data-field="promedio"]').textContent = `${prom.toFixed(1)} ${unidad === "C" ? "°C" : unidad}`;
    }
  });
}

function renderAlerts(alertas) {
  const tbody = document.getElementById("alerts-tbody");
  if (!alertas.length) {
    tbody.innerHTML = `<tr><td colspan="8" class="empty-cell">Sin alertas para el filtro actual.</td></tr>`;
    return;
  }

  tbody.innerHTML = alertas
    .map((a) => {
      const sevClass = a.severidad === "alta" ? "badge-alta" : "badge-media";
      const estClass = a.estado === "activa" ? "badge-alta" : "badge-ok";
      const btn =
        a.estado === "activa"
          ? `<button class="btn btn-outline btn-sm btn-atender" data-id="${a.id}">Atender</button>`
          : `<span class="badge badge-ok">OK</span>`;
      return `
        <tr>
          <td>${formatDate(a.creada_en)}</td>
          <td><strong>${a.puesto_id}</strong></td>
          <td>${a.variable}</td>
          <td><strong>${Number(a.valor_detectado).toFixed(2)}</strong></td>
          <td>${a.umbral_ref}</td>
          <td><span class="badge ${sevClass}">${a.severidad.toUpperCase()}</span></td>
          <td><span class="badge ${estClass}">${a.estado}</span></td>
          <td>${btn}</td>
        </tr>
      `;
    })
    .join("");

  tbody.querySelectorAll(".btn-atender").forEach((btn) => {
    btn.addEventListener("click", async () => {
      const id = btn.dataset.id;
      try {
        const r = await apiFetch(`/api/v1/alertas/${id}/atender`, { method: "PATCH" });
        if (r.ok) {
          showToast(`Alerta #${id} marcada como atendida.`);
          refreshAll();
        }
      } catch {
        showToast("Error al atender la alerta.", true);
      }
    });
  });
}

function renderPCs(equiposResp) {
  const badge = document.getElementById("pcs-summary-badge");
  badge.textContent = `${equiposResp.encendidas} / ${equiposResp.total_equipos} activas`;

  const tbody = document.getElementById("pcs-tbody");
  const rows = [];
  Object.values(equiposResp.por_zona || {}).forEach((list) => rows.push(...list));

  // Ordenar: origen real primero, luego por equipo_id
  rows.sort((a, b) => (a.origen === "real" ? -1 : b.origen === "real" ? 1 : a.equipo_id.localeCompare(b.equipo_id)));

  if (!rows.length) {
    tbody.innerHTML = `<tr><td colspan="7" class="empty-cell">No hay estaciones registradas en esta zona.</td></tr>`;
    return;
  }

  tbody.innerHTML = rows
    .map((pc) => {
      const estBadge = pc.estado_energia === "encendida" ? "badge-ok" : "badge-sim";
      const origBadge = pc.origen === "real" ? "badge-real" : "badge-sim";
      return `
        <tr>
          <td><strong>${pc.equipo_id}</strong></td>
          <td>${pc.zona_id}</td>
          <td><span class="badge ${estBadge}">${pc.estado_energia}</span></td>
          <td>${pc.cpu_pct.toFixed(1)}%</td>
          <td>${pc.ram_pct.toFixed(1)}%</td>
          <td>${pc.uptime_horas.toFixed(2)} h</td>
          <td><span class="badge ${origBadge}">${pc.origen.toUpperCase()}</span></td>
        </tr>
      `;
    })
    .join("");
}

// === Carga de datos ===
function buildLecturasQuery() {
  const params = new URLSearchParams();
  if (state.zona) params.set("zona", state.zona);
  if (state.fechaInicio) {
    params.set("fecha_inicio", new Date(state.fechaInicio).toISOString());
  } else {
    const d = new Date(Date.now() - state.horas * 3600 * 1000);
    params.set("fecha_inicio", d.toISOString());
  }
  if (state.fechaFin) {
    params.set("fecha_fin", new Date(state.fechaFin).toISOString());
  }
  params.set("limit", "4000");
  return params.toString();
}

async function refreshAll(silent = false) {
  try {
    const qLecturas = buildLecturasQuery();
    const qAlertas = new URLSearchParams();
    if (state.zona) qAlertas.set("zona", state.zona);
    if (state.estadoAlerta) qAlertas.set("estado", state.estadoAlerta);

    const qEquipos = state.zona ? `?zona=${encodeURIComponent(state.zona)}` : "";

    const [rResumen, rLecturas, rAlertas, rEquipos] = await Promise.all([
      apiFetch(`/api/v1/dashboard/resumen?horas=${state.horas}`),
      apiFetch(`/api/v1/lecturas?${qLecturas}`),
      apiFetch(`/api/v1/alertas?${qAlertas.toString()}`),
      apiFetch(`/api/v1/equipos/estado${qEquipos}`),
    ]);

    if (!rResumen.ok || !rLecturas.ok || !rAlertas.ok || !rEquipos.ok) {
      throw new Error("Error consultando la API");
    }

    const [resumen, lecturas, alertas, equipos] = await Promise.all([
      rResumen.json(),
      rLecturas.json(),
      rAlertas.json(),
      rEquipos.json(),
    ]);

    state.resumen = resumen;
    twin3d.updateZones(resumen.zonas);
    twin3d.setSelectedZone(state.zona);
    renderKPIs(resumen);
    charts.render(lecturas);
    renderAlerts(alertas);
    renderPCs(equipos);

    const hora = new Date().toLocaleTimeString("es-NI", { hour12: false });
    setSyncStatus(true, `En línea · ${hora}`);
  } catch (err) {
    setSyncStatus(false, "Sin conexión con API");
    if (!silent) showToast("No se pudo actualizar el tablero desde el servidor.", true);
  }
}

// === Eventos UI ===
document.getElementById("login-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  const username = document.getElementById("login-username").value.trim();
  const password = document.getElementById("login-password").value;
  const errEl = document.getElementById("login-error");
  errEl.hidden = true;

  try {
    const r = await fetch(`${API_BASE}/api/v1/auth/login`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ username, password }),
    });
    if (!r.ok) {
      errEl.textContent = "Usuario o contraseña incorrectos.";
      errEl.hidden = false;
      return;
    }
    const data = await r.json();
    saveAuth(data);
    enterApp();
  } catch {
    errEl.textContent = "No se pudo conectar con la API de autenticación.";
    errEl.hidden = false;
  }
});

document.getElementById("btn-logout").addEventListener("click", () => logout());

document.getElementById("select-zona").addEventListener("change", (e) => {
  state.zona = e.target.value;
  twin3d.setSelectedZone(state.zona);
  refreshAll();
});

document.getElementById("select-periodo").addEventListener("change", (e) => {
  state.horas = Number(e.target.value);
  state.fechaInicio = "";
  state.fechaFin = "";
  document.getElementById("input-fecha-inicio").value = "";
  document.getElementById("input-fecha-fin").value = "";
  refreshAll();
});

document.getElementById("btn-aplicar-filtros").addEventListener("click", () => {
  state.fechaInicio = document.getElementById("input-fecha-inicio").value;
  state.fechaFin = document.getElementById("input-fecha-fin").value;
  refreshAll();
});

document.getElementById("select-estado-alerta").addEventListener("change", (e) => {
  state.estadoAlerta = e.target.value;
  refreshAll();
});

document.getElementById("btn-exportar-csv").addEventListener("click", async () => {
  try {
    const params = new URLSearchParams();
    if (state.zona) params.set("zona", state.zona);
    if (state.fechaInicio) params.set("fecha_inicio", new Date(state.fechaInicio).toISOString());
    if (state.fechaFin) params.set("fecha_fin", new Date(state.fechaFin).toISOString());

    const r = await apiFetch(`/api/v1/reportes/exportar-csv?${params.toString()}`);
    if (!r.ok) throw new Error("Error exportando CSV");
    const blob = await r.blob();
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `reporte_lab_ulsa_${state.zona || "todas"}.csv`;
    document.body.appendChild(a);
    a.click();
    a.remove();
    URL.revokeObjectURL(url);
    showToast("Reporte CSV descargado correctamente.");
  } catch {
    showToast("Error al exportar el archivo CSV.", true);
  }
});

document.getElementById("btn-inyectar-demo").addEventListener("click", async () => {
  try {
    const r = await apiFetch("/api/v1/admin/inyectar-demo", { method: "POST" });
    if (!r.ok) {
      const body = await r.json().catch(() => ({}));
      showToast(body.detail || "No autorizado para inyectar demo.", true);
      return;
    }
    const res = await r.json();
    showToast(
      `Demo inyectada: lectura válida (#${res.lectura_valida_id}), anomalía (#${res.lectura_anomala_id}) y alerta crítica 30.8 °C en ${res.zona_alerta}.`
    );
    refreshAll();
  } catch {
    showToast("Error de red al inyectar demo.", true);
  }
});

document.getElementById("btn-respaldo").addEventListener("click", async () => {
  try {
    const r = await apiFetch("/api/v1/admin/respaldo", { method: "POST" });
    if (!r.ok) {
      showToast("Error al ejecutar respaldo pg_dump.", true);
      return;
    }
    const bkp = await r.json();
    showToast(`Respaldo completado: ${bkp.archivo_sql} (${bkp.tamano_kb} KB).`);
  } catch {
    showToast("Error de red al solicitar respaldo.", true);
  }
});

// Arranque inicial
if (loadAuth()) {
  enterApp();
}
