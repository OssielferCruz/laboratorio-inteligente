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
        this.loadingEl.textContent = "No se pudo cargar lab_ulsa.glb. Use las píldoras de zona inferiores.";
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
    // Corrige los artefactos tipicos de la exportacion SketchUp -> glTF/GLB:
    // 1) SketchUp exporta los 96 materiales opacos con metallicFactor=0.5 y roughness=0.5,
    //    lo que convierte plasticos negros, marcos y patas de mesas en gris metalico lavado.
    // 2) Material-81..84 (paneles negros de los gabinetes de PC) traen emissiveFactor=0.2
    //    (lavando el negro a gris) y sus planos de imagen apuntan hacia adentro, por lo que
    //    requieren doubleSided=true mientras la caja interior blanca mantiene doubleSided=false.
    const model = this.viewer?.model;
    if (!model || !model.materials) return;

    const pcPanelMats = new Set(["Material-81", "Material-82", "Material-83", "Material-84"]);

    for (const mat of model.materials) {
      try {
        const isTransparent = mat.getAlphaMode() === "BLEND";
        const name = mat.name || "";

        if (!isTransparent) {
          mat.setAlphaMode("OPAQUE");
          // Mantener visibles los paneles texturizados de los gabinetes de PC
          mat.setDoubleSided(pcPanelMats.has(name));
        }

        // Quitar brillo emisivo grisaceo que lava las texturas negras de los gabinetes
        if (typeof mat.setEmissiveFactor === "function") {
          mat.setEmissiveFactor([0, 0, 0]);
        }

        // Corregir acabado metalico artificial (0.5 -> mate 0.05) para fidelidad con SketchUp
        if (mat.pbrMetallicRoughness && !isTransparent) {
          mat.pbrMetallicRoughness.setMetallicFactor(0.05);
          mat.pbrMetallicRoughness.setRoughnessFactor(0.88);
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
      });
    }

    this._renderZonePills(zonas);
  }

  setSelectedZone(zoneId) {
    this.selectedZone = zoneId || "";

    if (this.viewer) {
      const hotspots = this.viewer.querySelectorAll(".hotspot");
      hotspots.forEach((btn) => {
        btn.classList.toggle("hotspot-selected", btn.dataset.zone === this.selectedZone);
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
        pill.classList.toggle("active", (pill.dataset.zone || "") === this.selectedZone);
      });
    }
  }

  _renderZonePills(zonas) {
    if (!this.pillsEl) return;
    this.pillsEl.innerHTML = "";

    const allBtn = document.createElement("button");
    allBtn.type = "button";
    allBtn.className = `zone-pill ${this.selectedZone === "" ? "active" : ""}`;
    allBtn.dataset.zone = "";
    allBtn.textContent = "Todas las zonas";
    allBtn.addEventListener("click", () => {
      this.setSelectedZone("");
      if (this.onZoneSelect) this.onZoneSelect("");
    });
    this.pillsEl.appendChild(allBtn);

    zonas.forEach((z) => {
      const btn = document.createElement("button");
      btn.type = "button";
      btn.className = `zone-pill ${z.en_alerta ? "pill-alert" : ""} ${this.selectedZone === z.id ? "active" : ""}`;
      btn.dataset.zone = z.id;
      btn.textContent = z.en_alerta ? `${z.id} (${z.alertas_activas})` : z.id;
      btn.addEventListener("click", () => {
        const next = this.selectedZone === z.id ? "" : z.id;
        this.setSelectedZone(next);
        if (this.onZoneSelect) this.onZoneSelect(next);
      });
      this.pillsEl.appendChild(btn);
    });
  }
}
