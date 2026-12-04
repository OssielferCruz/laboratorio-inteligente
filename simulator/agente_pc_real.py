"""
Agente real de telemetria de PC (RF-07) usando psutil.
Envia UNICAMENTE estado_energia, cpu_pct, ram_pct y uptime_horas como PC-DOCENTE (origen='real').
No calcula ni simula consumo electrico (Watts) por PC.
"""
import argparse
import logging
import os
import sys
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

import psutil
import requests

NICARAGUA_TZ = timezone(timedelta(hours=-6))

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | agente_pc_real | %(message)s",
)
logger = logging.getLogger("agente_pc_real")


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


def capturar_metricas_reales(zona_id: str, equipo_id: str) -> dict:
    cpu_pct = round(psutil.cpu_percent(interval=0.5), 2)
    ram_pct = round(psutil.virtual_memory().percent, 2)
    uptime_segundos = max(0.0, time.time() - psutil.boot_time())
    uptime_horas = round(uptime_segundos / 3600.0, 2)

    return {
        "zona_id": zona_id,
        "equipo_id": equipo_id,
        "estado_energia": "encendida",
        "cpu_pct": cpu_pct,
        "ram_pct": ram_pct,
        "uptime_horas": uptime_horas,
        "origen": "real",
        "marca_tiempo": datetime.now(NICARAGUA_TZ).replace(microsecond=0).isoformat(),
    }


def enviar_telemetria(api_url: str, api_key: str, zona_id: str, equipo_id: str) -> bool:
    payload = capturar_metricas_reales(zona_id, equipo_id)
    headers = {"X-API-Key": api_key, "Content-Type": "application/json"}
    try:
        resp = requests.post(
            f"{api_url.rstrip('/')}/api/v1/equipos/telemetria",
            json=payload,
            headers=headers,
            timeout=10,
        )
        if resp.status_code == 201:
            logger.info(
                "Telemetria real enviada | equipo=%s CPU=%.1f%% RAM=%.1f%% uptime=%.2fh",
                equipo_id,
                payload["cpu_pct"],
                payload["ram_pct"],
                payload["uptime_horas"],
            )
            return True
        logger.warning("HTTP %s al enviar telemetria real: %s", resp.status_code, resp.text[:160])
        return False
    except requests.RequestException as exc:
        logger.warning("Error de red al enviar telemetria real: %s (reintentara en el proximo ciclo)", exc)
        return False


def main() -> None:
    env_file = cargar_env_local()
    default_url = os.getenv("API_BASE_URL", env_file.get("API_BASE_URL", "http://localhost:8000"))
    default_key = os.getenv("INGEST_API_KEY", env_file.get("INGEST_API_KEY", ""))

    parser = argparse.ArgumentParser(description="Agente real de telemetria de PC (psutil) ULSA")
    parser.add_argument("--api-url", default=default_url, help="URL base de la API FastAPI")
    parser.add_argument("--api-key", default=default_key, help="Clave X-API-Key de ingesta")
    parser.add_argument("--zona-id", default="NODO-DOCENTE", help="Zona asignada (default: NODO-DOCENTE)")
    parser.add_argument("--equipo-id", default="PC-DOCENTE", help="ID de equipo (default: PC-DOCENTE)")
    parser.add_argument("--interval", type=int, default=60, help="Intervalo en segundos (default: 60)")
    parser.add_argument("--once", action="store_true", help="Enviar una sola muestra y salir")
    args = parser.parse_args()

    if not args.api_key:
        logger.error("Falta INGEST_API_KEY (pasa --api-key o configura .env)")
        sys.exit(1)

    logger.info(
        "Iniciando agente_pc_real (%s en %s) -> %s cada %ds",
        args.equipo_id,
        args.zona_id,
        args.api_url,
        args.interval,
    )
    while True:
        enviar_telemetria(args.api_url, args.api_key, args.zona_id, args.equipo_id)
        if args.once:
            break
        time.sleep(max(1, args.interval))


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        logger.info("Agente de PC detenido por el usuario.")
