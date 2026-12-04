"""
Pruebas automatizadas pytest cubriendo CP-01 a CP-05 (Seccion 6.1 del Informe Tecnico).
Ejecuta contra la API levantada en Docker Compose (por defecto http://localhost:8000).
"""
import csv
import io
import json
import os
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

import psutil
import pytest
import requests

ROOT_DIR = Path(__file__).resolve().parent.parent
DATASET_PATH = Path(__file__).resolve().parent / "dataset_pruebas_25.json"


def _cargar_env() -> dict[str, str]:
    env_vars: dict[str, str] = {}
    env_path = ROOT_DIR / ".env"
    if env_path.exists():
        for line in env_path.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                k, v = line.split("=", 1)
                env_vars[k.strip()] = v.strip()
    return env_vars


ENV = _cargar_env()
API_URL = os.getenv("API_BASE_URL", ENV.get("API_BASE_URL", "http://localhost:8000")).rstrip("/")
API_KEY = os.getenv("INGEST_API_KEY", ENV.get("INGEST_API_KEY", "ulsa-lab-ingest-key-2026-secure-v1"))
ADMIN_USER = os.getenv("ADMIN_USERNAME", ENV.get("ADMIN_USERNAME", "admin"))
ADMIN_PASS = os.getenv("ADMIN_PASSWORD", ENV.get("ADMIN_PASSWORD", "AdminUlsa2026!"))
MAINT_USER = os.getenv("MAINT_USERNAME", ENV.get("MAINT_USERNAME", "mantenimiento"))
MAINT_PASS = os.getenv("MAINT_PASSWORD", ENV.get("MAINT_PASSWORD", "MantUlsa2026!"))


@pytest.fixture(scope="session")
def dataset() -> dict:
    return json.loads(DATASET_PATH.read_text(encoding="utf-8"))


@pytest.fixture(scope="session")
def admin_headers() -> dict[str, str]:
    r = requests.post(
        f"{API_URL}/api/v1/auth/login",
        json={"username": ADMIN_USER, "password": ADMIN_PASS},
        timeout=10,
    )
    assert r.status_code == 200, f"Login admin fallo: {r.text}"
    token = r.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture(scope="session")
def maint_headers() -> dict[str, str]:
    r = requests.post(
        f"{API_URL}/api/v1/auth/login",
        json={"username": MAINT_USER, "password": MAINT_PASS},
        timeout=10,
    )
    assert r.status_code == 200, f"Login mantenimiento fallo: {r.text}"
    token = r.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture(scope="session")
def ingest_headers() -> dict[str, str]:
    return {"X-API-Key": API_KEY, "Content-Type": "application/json"}


def test_cp01_ingesta_normal_y_persistencia(dataset, ingest_headers):
    """CP-01: 20 lecturas validas + 1 lectura real psutil; latencia media < 200 ms."""
    latencias_ms: list[float] = []
    for lectura in dataset["lecturas_validas"]:
        t0 = time.perf_counter()
        r = requests.post(f"{API_URL}/api/v1/lecturas", json=lectura, headers=ingest_headers, timeout=10)
        latencias_ms.append((time.perf_counter() - t0) * 1000.0)
        assert r.status_code == 201, f"Esperado 201, obtenido {r.status_code}: {r.text}"
        body = r.json()
        for campo in ("puesto_id", "variable", "valor", "unidad", "marca_tiempo"):
            assert body.get(campo) is not None
        assert body["es_anomalia"] is False

    # 1 lectura real con psutil (PC-DOCENTE)
    pc_payload = {
        "zona_id": "NODO-DOCENTE",
        "equipo_id": "PC-DOCENTE",
        "estado_energia": "encendida",
        "cpu_pct": round(psutil.cpu_percent(interval=0.1), 2),
        "ram_pct": round(psutil.virtual_memory().percent, 2),
        "uptime_horas": round((time.time() - psutil.boot_time()) / 3600.0, 2),
        "origen": "real",
        "marca_tiempo": datetime.now(timezone(timedelta(hours=-6))).replace(microsecond=0).isoformat(),
    }
    r_pc = requests.post(
        f"{API_URL}/api/v1/equipos/telemetria",
        json=pc_payload,
        headers=ingest_headers,
        timeout=10,
    )
    assert r_pc.status_code == 201, f"Fallo telemetria PC real: {r_pc.text}"
    assert r_pc.json()["origen"] == "real"

    latencia_media = sum(latencias_ms) / len(latencias_ms)
    assert latencia_media < 200.0, f"Latencia media {latencia_media:.2f} ms excede 200 ms"


def test_cp02_validacion_anomalias_rf02(dataset, ingest_headers):
    """CP-02: 5 lecturas corruptas rechazadas (422) o marcadas es_anomalia=TRUE y registradas en log."""
    procesadas = 0
    for item in dataset["lecturas_corruptas"]:
        r = requests.post(
            f"{API_URL}/api/v1/lecturas",
            json=item["payload"],
            headers=ingest_headers,
            timeout=10,
        )
        if item["esperado"] == "422":
            assert r.status_code == 422, f"Caso '{item['caso']}': esperado 422, obtenido {r.status_code}"
            procesadas += 1
        else:
            assert r.status_code == 201, f"Caso '{item['caso']}': esperado 201 con es_anomalia=True"
            body = r.json()
            assert body["es_anomalia"] is True
            assert body["motivo_anomalia"]
            procesadas += 1

    assert procesadas == 5

    log_file = ROOT_DIR / "logs" / "sistema.log"
    assert log_file.exists(), "No existe logs/sistema.log"
    log_text = log_file.read_text(encoding="utf-8", errors="ignore")
    assert "Validacion fallida (HTTP 422)" in log_text
    assert "ANOMALIA FISICA DETECTADA" in log_text


def test_cp03_disparo_alertas_por_umbral_rf05(ingest_headers, admin_headers):
    """CP-03: 4/4 alertas generadas en < 5s (temp 30.5 C, hum 75 %, ocup 2 a 22:30, cons 800 W noc)."""
    eventos = [
        {"puesto_id": "NODO-RACK", "variable": "temperatura", "valor": 30.5, "unidad": "C", "marca_tiempo": "2026-12-04T15:10:00-06:00"},
        {"puesto_id": "NODO-FILA-IZQ", "variable": "humedad", "valor": 75.0, "unidad": "%", "marca_tiempo": "2026-12-04T15:11:00-06:00"},
        {"puesto_id": "NODO-ISLA-CEN", "variable": "ocupacion", "valor": 2, "unidad": "personas", "marca_tiempo": "2026-12-04T22:30:00-06:00"},
        {"puesto_id": "NODO-DOCENTE", "variable": "consumo_w", "valor": 800.0, "unidad": "W", "marca_tiempo": "2026-12-04T22:35:00-06:00"},
    ]

    alerta_ids: list[int] = []
    t0 = time.perf_counter()
    for ev in eventos:
        r = requests.post(f"{API_URL}/api/v1/lecturas", json=ev, headers=ingest_headers, timeout=10)
        assert r.status_code == 201, r.text
        aid = r.json().get("alerta_generada_id")
        assert aid is not None, f"No se genero alerta para {ev}"
        alerta_ids.append(aid)
    duracion = time.perf_counter() - t0
    assert duracion < 5.0, f"Tiempo de generacion {duracion:.2f}s >= 5s"
    assert len(alerta_ids) == 4

    # Verificar que aparecen en GET /api/v1/alertas y se puede atender una
    r_list = requests.get(f"{API_URL}/api/v1/alertas", headers=admin_headers, timeout=10)
    assert r_list.status_code == 200
    ids_presentes = {a["id"] for a in r_list.json()}
    for aid in alerta_ids:
        assert aid in ids_presentes

    r_patch = requests.patch(
        f"{API_URL}/api/v1/alertas/{alerta_ids[0]}/atender",
        headers=admin_headers,
        timeout=10,
    )
    assert r_patch.status_code == 200
    assert r_patch.json()["estado"] == "atendida"


def test_cp04_seguridad_roles_y_errores_rnf01(maint_headers, admin_headers):
    """CP-04: HTTP 401 sin X-API-Key, HTTP 403 en admin/* para mantenimiento, HTTP 200 para admin."""
    # Sin X-API-Key -> 401
    r_no_key = requests.post(
        f"{API_URL}/api/v1/lecturas",
        json={
            "puesto_id": "NODO-RACK",
            "variable": "temperatura",
            "valor": 24.0,
            "unidad": "C",
            "marca_tiempo": "2026-12-04T12:00:00-06:00",
        },
        timeout=10,
    )
    assert r_no_key.status_code == 401

    # Sin JWT en endpoint protegido -> 401
    r_no_jwt = requests.get(f"{API_URL}/api/v1/dashboard/resumen", timeout=10)
    assert r_no_jwt.status_code == 401

    # Rol mantenimiento intentando rutas admin -> 403
    r_maint_demo = requests.post(
        f"{API_URL}/api/v1/admin/inyectar-demo", headers=maint_headers, timeout=10
    )
    assert r_maint_demo.status_code == 403

    r_maint_backup = requests.post(
        f"{API_URL}/api/v1/admin/respaldo", headers=maint_headers, timeout=10
    )
    assert r_maint_backup.status_code == 403

    # Rol admin autorizado -> 200 en inyectar-demo
    r_admin_demo = requests.post(
        f"{API_URL}/api/v1/admin/inyectar-demo", headers=admin_headers, timeout=10
    )
    assert r_admin_demo.status_code == 200
    assert r_admin_demo.json()["zona_alerta"] == "NODO-RACK"


def test_cp05_consulta_exportacion_csv_y_respaldo(maint_headers, admin_headers):
    """CP-05: Consulta historica, exportacion CSV sin anomalias y respaldo pg_dump."""
    # Resumen dashboard (7 dias = 168 h)
    r_res = requests.get(
        f"{API_URL}/api/v1/dashboard/resumen?horas=168", headers=maint_headers, timeout=10
    )
    assert r_res.status_code == 200
    data = r_res.json()
    assert len(data["zonas"]) == 5

    # Exportar CSV
    r_csv = requests.get(
        f"{API_URL}/api/v1/reportes/exportar-csv", headers=maint_headers, timeout=15
    )
    assert r_csv.status_code == 200
    assert "text/csv" in r_csv.headers.get("content-type", "")
    rows = list(csv.reader(io.StringIO(r_csv.text)))
    assert rows[0] == ["id", "puesto_id", "variable", "valor", "unidad", "marca_tiempo"]
    assert len(rows) > 100, "CSV historico debe contener las lecturas de 7 dias"

    # Respaldo pg_dump desde endpoint admin
    r_bkp = requests.post(f"{API_URL}/api/v1/admin/respaldo", headers=admin_headers, timeout=30)
    assert r_bkp.status_code == 201, f"Respaldo admin fallo: {r_bkp.text}"
    bkp = r_bkp.json()
    assert bkp["estado"] == "exitoso"
    assert bkp["tamano_kb"] > 0
