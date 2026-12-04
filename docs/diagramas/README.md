# Diagramas Técnicos Editables — Laboratorio de Cibernética Electrónica (ULSA)

Esta carpeta contiene los **5 diagramas oficiales en formato `.drawio`** (XML plano sin comprimir, versionables en Git y 100 % editables) alineados a las Secciones 1, 4, 5 y Anexo C del Informe Técnico.

## 1. Catálogo de archivos `.drawio`

| Archivo | Contenido | Referencia en el Informe |
| :--- | :--- | :--- |
| `01_plano_espacial_laboratorio.drawio` | Vista de planta del aula, 5 zonas (`NODO-DOCENTE`, `NODO-FILA-IZQ`, `NODO-ISLA-CEN`, `NODO-FILA-DER`, `NODO-RACK`), ventanales con carga solar, sensores `3x SHT31-D`, `2x VL53L1X`, `HLK-LD2410C` y subtablero `ESP32 + RS485 Modbus`. | Sección 1.3 · Figura 1 |
| `02_arquitectura_capas.drawio` | Arquitectura modular de 6 capas: 5 capas funcionales apiladas (Captura, Conectividad, Procesamiento, Datos, Aplicación) y barra transversal derecha de Seguridad y Despliegue (RBAC, JWT, `bcrypt`, `X-API-Key`, logs, `pg_dump`, privacidad sin cámaras, Docker Compose). | Sección 4.1 · Figura 2 |
| `03_flujo_datos.drawio` | Tubería de datos de extremo a extremo: Captura → Validación 2 niveles (RF-02) → Persistencia PostgreSQL (RF-03) → Evaluación de umbrales, con ramas de Gestión de Anomalías (`HTTP 422` / `es_anomalia = TRUE`), Motor de Alertas (RF-05) y Dashboard + Gemelo 3D. | Sección 4.2 · Figura 3 |
| `04_modelo_er_postgresql.drawio` | Modelo Entidad-Relación completo de las 6 tablas en PostgreSQL 16 (`zonas_puestos`, `lecturas_laboratorio`, `alertas`, `telemetria_equipos`, `usuarios`, `bitacora_respaldos`) con tipos de datos, marcas `PK`/`FK`/`UK` y relaciones `1:N`. | Sección 5.2 · Figura 4 · Anexo C |
| `05_bloques_hardware_referencia.drawio` | Diagrama lógico de bloques para despliegue físico futuro: 3 tipos de nodos ESP32 (Ambiental x3, Ocupación x1, Eléctrico x1) comunicándose por `Wi-Fi / JSON (X-API-Key)` hacia la API FastAPI. | Sección 4.3 · Figura 5 · Anexo A |

> También se incluyen diagramas complementarios en Mermaid (`.mmd`) y la tabla pin a pin de referencia para trazado eléctrico en EasyEDA en `README_diagramas.md`.

---

## 2. Cómo abrir y editar los archivos `.drawio`

### Opción A — En el navegador (`app.diagrams.net`)
1. Abre https://app.diagrams.net (no requiere cuenta).
2. Selecciona **Archivo → Abrir desde → Dispositivo...** (o arrastra el archivo `.drawio` directamente a la ventana).
3. Edita textos, colores o conectores libremente y guarda con `Ctrl + S`.

### Opción B — Directamente en VS Code
1. Instala la extensión **Draw.io Integration** (`hediet.vscode-drawio`).
2. Haz clic sobre cualquier archivo `.drawio` en el explorador de archivos para abrir el editor visual integrado.

---

## 3. Cómo exportar a PNG en alta resolución (300 DPI) para el Informe Técnico

1. Abre el archivo `.drawio` en https://app.diagrams.net.
2. Ve a **Archivo → Exportar como → PNG...**
3. Configura los parámetros de exportación así:
   - **Zoom:** `300%` (equivale a ~300 DPI nítidos para impresión y Word/PDF).
   - **Borde:** `16` px.
   - **DPI:** selecciona **`300 dpi`** en el desplegable (si aparece en tu versión de diagrams.net).
   - **Fondo transparente:** desmarcado (fondo blanco limpio) o marcado según el estilo del documento.
   - **Incluir una copia de mi diagrama:** opcional (permite volver a abrir el PNG en draw.io).
4. Haz clic en **Exportar** y guarda el archivo en tu dispositivo para insertarlo en el informe.
