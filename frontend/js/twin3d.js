/**
 * Modulo Gemelo Digital 3D (<model-viewer> local con lab_ulsa.glb y 5 hotspots).
 */
export class Twin3DController {
  constructor(viewerId, onZoneSelect) {
    this.viewer = document.getElementById(viewerId);
    this.loadingEl = document.getElementById("viewer-loading");
    this.pillsEl = document.getElementById("zone-pills");
    this.onZoneSelect = onZoneSelect;
    this.selectedZone = "";
    this.zonasMeta = new Map();
    this.zoneButtons = new Map();

    this._initEvents();
  }

  _initEvents() {
    if (!this.viewer) return;

    this.viewer.addEventListener("load", () => {
      if (this.loadingEl) this.loadingEl.classList.add("hidden");
      this._fixSketchUpMaterials();
    });

    this.viewer.addEventListener("error", () => {
      if (this.loadingEl) {
        this.loadingEl.textContent = "No se pudo cargar el modelo 3D. Usa el selector de zonas.";
      }
    });

    const hotspots = this.viewer.querySelectorAll(".hotspot");
    hotspots.forEach((btn) => {
      btn.addEventListener("click", () => {
        const zone = btn.dataset.zone || "";
        const nextZone = this.selectedZone === zone ? "" : zone;
        this.setSelectedZone(nextZone);
        if (this.onZoneSelect) this.onZoneSelect(nextZone);
      });
    });
  }

  _fixSketchUpMaterials() {
    // Corrige Z-fighting de exportacion SketchUp:
    // Los 96 materiales opacos vienen con doubleSided=true y alphaMode=MASK sobre caras
    // frontales/traseras coplanares (gabinetes de PC y mesas). Activar front-face culling
    // (doubleSided=false) y OPAQUE elimina las rayas diagonales sin modificar el .glb.
    const model = this.viewer?.model;
    if (!model || !model.materials) return;
    for (const mat of model.materials) {
      try {
        if (mat.getAlphaMode() !== "BLEND") {
          mat.setAlphaMode("OPAQUE");
          mat.setDoubleSided(false);
        }
      } catch {
        // Ignorar materiales no compatibles
      }
    }
  }

  updateZones(zonas) {
    this.zonasMeta.clear();
    zonas.forEach((z) => this.zonasMeta.set(z.id, z));

    // Actualizar posicion, tooltip y estado visual de los 5 hotspots
    if (this.viewer) {
      const hotspots = this.viewer.querySelectorAll(".hotspot");
      hotspots.forEach((btn) => {
        const zid = btn.dataset.zone;
        const z = this.zonasMeta.get(zid);
        if (!z) return;

        if (z.coords_3d_json && z.coords_3d_json.position) {
          btn.dataset.position = z.coords_3d_json.position;
          if (typeof this.viewer.updateHotspot === "function") {
            this.viewer.updateHotspot({
              name: btn.slot,
              position: z.coords_3d_json.position,
              normal: z.coords_3d_json.normal || "0m 1m 0m",
            });
          }
        }
        if (z.coords_3d_json && z.coords_3d_json.normal) {
          btn.dataset.normal = z.coords_3d_json.normal;
        }

        btn.classList.toggle("hotspot-alert", Boolean(z.en_alerta));
        btn.classList.toggle("hotspot-ok", !z.en_alerta);

        const temp = z.variables?.temperatura?.ultimo_valor;
        const hum = z.variables?.humedad?.ultimo_valor;
        btn.title = `${z.nombre} | Temp: ${temp ?? "--"} °C | Hum: ${hum ?? "--"} % | Alertas: ${z.alertas_activas}`;
        btn.setAttribute("aria-label", `${z.nombre}. Alertas activas: ${z.alertas_activas}`);
      });
    }

    this._renderZonePills(zonas);
  }

  setSelectedZone(zoneId) {
    this.selectedZone = zoneId || "";

    if (this.viewer) {
      const hotspots = this.viewer.querySelectorAll(".hotspot");
      hotspots.forEach((btn) => {
        const selected = btn.dataset.zone === this.selectedZone;
        btn.classList.toggle("hotspot-selected", selected);
        btn.setAttribute("aria-pressed", selected);
      });

      const meta = this.zonasMeta.get(this.selectedZone);
      if (meta && meta.coords_3d_json && meta.coords_3d_json.orbit) {
        this.viewer.cameraOrbit = meta.coords_3d_json.orbit;
      } else if (!this.selectedZone) {
        this.viewer.cameraOrbit = "-45deg 46deg 11.2m";
      }
    }

    if (this.pillsEl) {
      this.pillsEl.querySelectorAll(".zone-pill").forEach((pill) => {
        const selected = pill.dataset.zone === this.selectedZone;
        pill.classList.toggle("active", selected);
        pill.setAttribute("aria-pressed", selected);
      });
    }
  }

  _renderZonePills(zonas) {
    if (!this.pillsEl) return;
    const options = [{ id: "", nombre: "Todas las zonas" }, ...zonas];
    const activeIds = new Set(options.map((zone) => zone.id));
    for (const [id, button] of this.zoneButtons) {
      if (activeIds.has(id)) continue;
      button.remove();
      this.zoneButtons.delete(id);
    }
    for (const zone of options) {
      let button = this.zoneButtons.get(zone.id);
      if (!button) {
        button = document.createElement("button");
        button.type = "button";
        button.className = "zone-pill";
        button.dataset.zone = zone.id;
        button.addEventListener("click", () => {
          const next = this.selectedZone === zone.id ? "" : zone.id;
          this.onZoneSelect?.(next);
        });
        this.zoneButtons.set(zone.id, button);
        this.pillsEl.append(button);
      }
      const selected = zone.id === this.selectedZone;
      button.classList.toggle("active", selected);
      button.classList.toggle("pill-alert", Boolean(zone.en_alerta));
      button.setAttribute("aria-pressed", selected);
      button.textContent = zone.en_alerta ? `${zone.nombre} (${zone.alertas_activas})` : zone.nombre;
    }
  }
}
