"""
Benchmark ligero de rendimiento para completar Tabla 7 (Seccion 6.2):
Mide latencia promedio, p95 (ms), tasa sostenible (lecturas/min) y % de errores HTTP 5xx
sobre 100 peticiones POST consecutivas a /api/v1/lecturas.
"""
import os
import statistics
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

import requests

ROOT_DIR = Path(__file__).resolve().parent.parent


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


def main() -> None:
    env = _cargar_env()
    api_url = os.getenv("API_BASE_URL", env.get("API_BASE_URL", "http://localhost:8000")).rstrip("/")
    api_key = os.getenv("INGEST_API_KEY", env.get("INGEST_API_KEY", "ulsa-lab-ingest-key-2026-secure-v1"))
    headers = {"X-API-Key": api_key, "Content-Type": "application/json"}

    zonas = ["NODO-RACK", "NODO-FILA-IZQ", "NODO-ISLA-CEN", "NODO-FILA-DER", "NODO-DOCENTE"]
    latencias_ms: list[float] = []
    errores_5xx = 0
    exitos = 0

    n = 100
    base_ts = datetime.now(timezone(timedelta(hours=-6))).replace(microsecond=0)
    session = requests.Session()

    t_global_ini = time.perf_counter()
    for i in range(n):
        payload = {
            "puesto_id": zonas[i % len(zonas)],
            "variable": "temperatura",
            "valor": round(22.5 + (i % 5) * 0.4, 2),
            "unidad": "C",
            "marca_tiempo": (base_ts + timedelta(seconds=i)).isoformat(),
        }
        t0 = time.perf_counter()
        r = session.post(f"{api_url}/api/v1/lecturas", json=payload, headers=headers, timeout=10)
        elapsed_ms = (time.perf_counter() - t0) * 1000.0
        latencias_ms.append(elapsed_ms)
        if r.status_code == 201:
            exitos += 1
        elif r.status_code >= 500:
            errores_5xx += 1
    duracion_total_s = time.perf_counter() - t_global_ini

    lat_sorted = sorted(latencias_ms)
    promedio = statistics.mean(lat_sorted)
    p95_idx = min(len(lat_sorted) - 1, int(0.95 * len(lat_sorted)))
    p95 = lat_sorted[p95_idx]
    tasa_lpm = (exitos / duracion_total_s) * 60.0

    print("=== BENCHMARK DE INGESTA (100 POST /api/v1/lecturas) ===")
    print(f"Exitos HTTP 201      : {exitos}/{n}")
    print(f"Errores HTTP 5xx     : {errores_5xx} ({(errores_5xx / n) * 100:.1f}%)")
    print(f"Latencia promedio    : {promedio:.2f} ms (Meta: < 200 ms)")
    print(f"Latencia p95         : {p95:.2f} ms (Meta: < 350 ms)")
    print(f"Latencia min / max   : {lat_sorted[0]:.2f} ms / {lat_sorted[-1]:.2f} ms")
    print(f"Tasa sostenible      : {tasa_lpm:.1f} lecturas/min (Meta: >= 60 lecturas/min)")


if __name__ == "__main__":
    main()
