# Changelog

Todos los cambios relevantes del **Sistema Inteligente de Monitoreo del Laboratorio de Cibernética Electrónica (ULSA)** se documentan en este archivo.

## [1.0.0] - 2026-12-04

### Agregado
- **Infraestructura y Base de Datos:** Orquestación Docker Compose (`db` PostgreSQL 16, `api` FastAPI, `web` Nginx), esquema relacional del Anexo C (`zonas_puestos`, `lecturas_laboratorio`, `alertas`, `telemetria_equipos`, `usuarios`, `bitacora_respaldos`) y plantilla `.env.example`.
- **Backend FastAPI y Seguridad:**
  - Autenticación JWT (60 min) con contraseñas `bcrypt`, RBAC estricto (`admin` vs `mantenimiento`) y validación `X-API-Key` en tiempo constante para ingesta.
  - Validación en dos niveles (RF-02): rechazo HTTP 422 en Pydantic v2 y marcado `es_anomalia = TRUE` en rangos físicos imposibles con logging rotativo diario en `logs/sistema.log`.
  - Motor de alertas (RF-05) para temperatura (`18–28 °C`), humedad (`40–70 %`), ocupación fuera de horario y consumo diurno (`> 4,500 W`, 2 lecturas seguidas) / nocturno (`> 500 W`).
  - Auto-inicialización (`seed.py`) de 5 zonas, 2 usuarios, 7 días históricos correlacionados con 4 incidentes narrativos y 25 PCs.
  - Endpoints completos del Anexo B + Swagger en `/docs`, manejo controlado de caídas de BD (HTTP 503).
- **Simulador, Agente PC y Pruebas:**
  - `generador_historico.py`, `simulador_vivo.py` y `agente_pc_real.py` (`psutil` como `PC-DOCENTE`, sin cálculo de Watts).
  - `scripts/backup.sh` y `scripts/restore.sh` con `pg_dump`/`psql`.
  - `tests/dataset_pruebas_25.json`, `tests/test_api.py` (`CP-01` a `CP-05`) y `tests/benchmark.py` (100 peticiones POST).
- **Frontend y Gemelo Digital 3D Offline:**
  - Tablero modular HTML5/CSS3/JS de alto contraste WCAG AA en español con `Chart.js` y `<model-viewer>` 100 % locales (cero CDNs).
  - Integración de `frontend/assets/lab_ulsa.glb` con 5 hotspots interactivos (rojo pulsante ante alerta, filtro de gráficas/alertas/PCs), exportación CSV y controles `admin` (`inyectar-demo` y respaldo).
- **Documentación y Diagramas:** `README.md`, `CHANGELOG.md` y diagramas técnicos en `docs/diagramas/`.
