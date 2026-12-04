# Sistema Inteligente de Monitoreo — Laboratorio de Cibernética Electrónica (ULSA)

Prototipo funcional y reproducible de monitoreo ambiental, energético, de ocupación y telemetría de equipos con **Gemelo Digital 3D offline**, desarrollado para la asignatura **Tecnología de la Información** (Universidad Tecnológica La Salle — ULSA, León, Nicaragua).

## 1. Arquitectura y Stack

- **Backend:** Python 3.11+, FastAPI, SQLAlchemy 2.0, Pydantic v2, Passlib (`bcrypt`), PyJWT, Uvicorn.
- **Base de datos:** PostgreSQL 16 (6 tablas normalizadas: `zonas_puestos`, `lecturas_laboratorio`, `alertas`, `telemetria_equipos`, `usuarios`, `bitacora_respaldos`).
- **Frontend:** HTML5, CSS3 (contraste WCAG AA >= 4.5:1) y JavaScript modular puro con **Chart.js** y **`<model-viewer>`** servidos **100 % localmente** (cero CDNs externos).
- **Orquestación:** Docker Compose (`db`, `api`, `web` con Nginx).

## 2. Despliegue rápido reproducible (RNF-06)

```bash
# 1. Copiar plantilla de variables de entorno
cp .env.example .env

# 2. (Opcional) Editar contraseñas y claves en .env

# 3. Construir y levantar los 3 contenedores (PostgreSQL + FastAPI + Nginx)
docker compose up --build -d
```

Al arrancar por primera vez, `backend/app/seed.py` detecta que `zonas_puestos` está vacía y pobla automáticamente:
- Las **5 zonas** (`NODO-RACK`, `NODO-FILA-IZQ`, `NODO-ISLA-CEN`, `NODO-FILA-DER`, `NODO-DOCENTE`) con coordenadas 3D calibradas a `lab_ulsa.glb`.
- Los **2 usuarios** configurados en `.env` (`admin` y `mantenimiento`, hasheados con `bcrypt`).
- Un **histórico de 7 días** con correlación física realista y los **4 incidentes narrativos** de la Sección 5.3.
- El estado inicial de las **25 PCs** en `telemetria_equipos`.

### Accesos locales
- **Dashboard + Gemelo Digital 3D:** `http://localhost:8080`
- **Documentación OpenAPI / Swagger:** `http://localhost:8000/docs` (o `http://localhost:8080/docs`)
- **Healthcheck API:** `http://localhost:8000/health`

## 3. Simulador en vivo y Agente real de PC (`psutil`)

Instala las dependencias cliente en tu equipo (solo si correrás los scripts fuera de Docker):
```bash
pip install requests psutil pytest
```

### Simulador en vivo (cada 60 s, configurable con `--interval`)
```bash
python simulator/simulador_vivo.py --interval 60
```

### Agente real de PC (`PC-DOCENTE`, `origen="real"`, sin cálculo de Watts)
```bash
python simulator/agente_pc_real.py --interval 60
```

Para prueba rápida durante la demo (envío cada 10 segundos):
```bash
python simulator/agente_pc_real.py --interval 10
```

## 4. Pruebas automatizadas (`CP-01` a `CP-05`) y Benchmark (Tabla 7)

Con los contenedores levantados:
```bash
pytest -v tests/test_api.py
python tests/benchmark.py
```

## 5. Respaldo y restauración (`pg_dump` / `psql`)

```bash
# Crear respaldo lógico con marca de tiempo en backups/
bash scripts/backup.sh

# Restaurar y verificar conteo de registros en una BD temporal
bash scripts/restore.sh backups/backup_lab_ulsa_YYYYMMDD_HHMMSS.sql lab_ulsa_verify
```

## 6. Estructura del repositorio

```text
├── docker-compose.yml
├── .env.example
├── .gitignore
├── README.md
├── CHANGELOG.md
├── backend/
│   ├── Dockerfile
│   ├── requirements.txt
│   ├── db/init.sql
│   └── app/
│       ├── main.py, config.py, database.py, models.py, schemas.py, security.py, rules.py, seed.py
│       └── routers/ (auth.py, lecturas.py, alertas.py, equipos.py, reportes.py, admin.py)
├── simulator/ (generador_historico.py, simulador_vivo.py, agente_pc_real.py)
├── frontend/ (index.html, nginx.conf, css/styles.css, js/, assets/lab_ulsa.glb)
├── scripts/ (backup.sh, restore.sh)
├── tests/ (dataset_pruebas_25.json, test_api.py, benchmark.py)
└── docs/diagramas/
```
