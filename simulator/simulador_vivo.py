"""
Simulador en vivo de lecturas correlacionadas del Laboratorio ULSA.
Envia lecturas cada 60 segundos (configurable por --interval) y reintenta ante errores de red.
"""
import argparse
import logging
import os
import random
import sys
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

import requests

# Permitir importar generador_historico desde la misma carpeta
sys.path.insert(0, str(Path(__file__).resolve().parent))
from generador_historico import NICARAGUA_TZ, ZONAS, es_horario_operativo, simular_muestra

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | simulador_vivo | %(message)s",
)
logger = logging.getLogger("simulador_vivo")

PCS_SIMULADAS: list[tuple[str, str]] = (
    [("NODO-FILA-IZQ", f"PC-IZQ-{i:02d}") for i in range(1, 7)]
    + [("NODO-ISLA-CEN", f"PC-CEN-{i:02d}") for i in range(1, 13)]
    + [("NODO-FILA-DER", f"PC-DER-{i:02d}") for i in range(1, 7)]
)


def cargar_env_local() -> dict[str, str]:
    env_vars: dict[str, str] = {}
    env_path = Path(__file__).resolve().parent.parent / ".env"
    if env_path.exists():
        for line in env_path.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                k, v = line.split("=", 1)
                env_vars[k.strip()] = v.strip()
    return env_vars


def enviar_ciclo(api_url: str, api_key: str, rng: random.Random, ciclo: int) -> None:
    headers = {"X-API-Key": api_key, "Content-Type": "application/json"}
    ahora = datetime.now(NICARAGUA_TZ).replace(microsecond=0)

    enviadas = 0
    for zid in ZONAS:
        for lectura in simular_muestra(ahora, zid, rng):
            try:
                resp = requests.post(
                    f"{api_url.rstrip('/')}/api/v1/lecturas",
                    json=lectura,
                    headers=headers,
                    timeout=10,
                )
                if resp.status_code == 201:
                    enviadas += 1
                else:
                    logger.warning(
                        "Respuesta inesperada HTTP %s al enviar %s/%s: %s",
                        resp.status_code,
                        zid,
                        lectura["variable"],
                        resp.text[:160],
                    )
            except requests.RequestException as exc:
                logger.warning("Error de red enviando %s/%s: %s (reintentara en el proximo ciclo)", zid, lectura["variable"], exc)
                return

    logger.info("Ciclo #%d completado: %d/20 lecturas enviadas (%s)", ciclo, enviadas, ahora.isoformat())

    # Cada 5 ciclos actualizar una muestra de PCs simuladas (sin tocar PC-DOCENTE que usa agente real)
    if ciclo % 5 == 1:
        en_horario = es_horario_operativo(ahora)
        for zona_id, equipo_id in rng.sample(PCS_SIMULADAS, k=6):
            encendida = en_horario and rng.random() < 0.82
            payload = {
                "zona_id": zona_id,
                "equipo_id": equipo_id,
                "estado_energia": "encendida" if encendida else "apagada",
                "cpu_pct": round(rng.uniform(10.0, 62.0), 2) if encendida else 0.0,
                "ram_pct": round(rng.uniform(28.0, 74.0), 2) if encendida else 0.0,
                "uptime_horas": round(rng.uniform(0.5, 9.0), 2) if encendida else 0.0,
                "origen": "simulado",
                "marca_tiempo": ahora.isoformat(),
            }
            try:
                requests.post(
                    f"{api_url.rstrip('/')}/api/v1/equipos/telemetria",
                    json=payload,
                    headers=headers,
                    timeout=10,
                )
            except requests.RequestException as exc:
                logger.warning("Error de red enviando telemetria de %s: %s", equipo_id, exc)
                break


def main() -> None:
    env_file = cargar_env_local()
    default_url = os.getenv("API_BASE_URL", env_file.get("API_BASE_URL", "http://localhost:8000"))
    default_key = os.getenv("INGEST_API_KEY", env_file.get("INGEST_API_KEY", ""))

    parser = argparse.ArgumentParser(description="Simulador en vivo del Laboratorio ULSA")
    parser.add_argument("--api-url", default=default_url, help="URL base de la API FastAPI")
    parser.add_argument("--api-key", default=default_key, help="Clave X-API-Key de ingesta")
    parser.add_argument("--interval", type=int, default=60, help="Intervalo en segundos (default: 60)")
    parser.add_argument("--once", action="store_true", help="Ejecutar un solo ciclo y salir")
    args = parser.parse_args()

    if not args.api_key:
        logger.error("Falta INGEST_API_KEY (pasa --api-key o configura .env)")
        sys.exit(1)

    rng = random.Random()
    ciclo = 0
    logger.info("Iniciando simulador_vivo hacia %s cada %ds", args.api_url, args.interval)
    while True:
        ciclo += 1
        enviar_ciclo(args.api_url, args.api_key, rng, ciclo)
        if args.once:
            break
        time.sleep(max(1, args.interval))


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        logger.info("Simulador detenido por el usuario.")
