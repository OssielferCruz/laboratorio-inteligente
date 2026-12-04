"""
Generador de dataset historico correlacionado de 7 dias + 4 incidentes narrativos.
Seccion 5.3 del Informe Tecnico — Laboratorio de Cibernetica Electronica (ULSA).
"""
import argparse
import json
import math
import random
from datetime import datetime, timedelta, timezone
from pathlib import Path

NICARAGUA_TZ = timezone(timedelta(hours=-6))
ZONAS = ["NODO-RACK", "NODO-FILA-IZQ", "NODO-ISLA-CEN", "NODO-FILA-DER", "NODO-DOCENTE"]


def es_horario_operativo(dt_local: datetime) -> bool:
    wd = dt_local.weekday()
    hora = dt_local.hour + dt_local.minute / 60.0
    if 0 <= wd <= 4:
        return 7.0 <= hora < 21.0
    if wd == 5:
        return 8.0 <= hora < 17.0
    return False


def simular_muestra(dt_local: datetime, zona_id: str, rng: random.Random) -> list[dict]:
    en_horario = es_horario_operativo(dt_local)
    hora = dt_local.hour + dt_local.minute / 60.0

    if en_horario:
        factor = 0.75 + 0.25 * math.sin((hora - 8.0) * math.pi / 12.0)
        if zona_id == "NODO-FILA-IZQ":
            ocup = max(0, min(6, round(5 * factor + rng.uniform(-1.2, 1.0))))
        elif zona_id == "NODO-ISLA-CEN":
            ocup = max(0, min(12, round(10 * factor + rng.uniform(-2.0, 1.5))))
        elif zona_id == "NODO-FILA-DER":
            ocup = max(0, min(6, round(5 * factor + rng.uniform(-1.2, 1.0))))
        elif zona_id == "NODO-DOCENTE":
            ocup = 1 if factor > 0.35 else 0
        else:
            ocup = 0
    else:
        ocup = 0

    if zona_id == "NODO-RACK":
        cons = round(300.0 + rng.uniform(-8.0, 12.0), 2)
    elif en_horario:
        if zona_id == "NODO-DOCENTE":
            cons = round(125.0 + (250.0 if ocup > 0 else 15.0) + 80.0 + rng.uniform(-15, 15), 2)
        elif zona_id == "NODO-ISLA-CEN":
            cons = round(ocup * 125.0 + 160.0 + rng.uniform(-35, 35), 2)
        else:
            cons = round(ocup * 125.0 + 80.0 + rng.uniform(-20, 20), 2)
    else:
        cons = round(18.0 + rng.uniform(-3.0, 5.0), 2)

    ciclo = 1.6 * math.sin((hora - 9.0) * math.pi / 12.0)
    solar = (
        2.1 * math.sin((hora - 13.0) * math.pi / 4.0)
        if zona_id in ("NODO-FILA-IZQ", "NODO-FILA-DER") and 13.0 <= hora <= 17.0
        else 0.0
    )
    base_t = 22.8 if en_horario else 21.6
    offset_rack = 2.5 if zona_id == "NODO-RACK" else 0.0
    temp = round(base_t + ciclo + ocup * 0.14 + solar + offset_rack + rng.uniform(-0.35, 0.35), 2)
    hum = round(max(42.0, min(68.0, 58.0 - (temp - 23.0) * 1.1 + rng.uniform(-2.0, 2.0))), 2)

    ts = dt_local.isoformat()
    return [
        {"puesto_id": zona_id, "variable": "temperatura", "valor": temp, "unidad": "C", "marca_tiempo": ts},
        {"puesto_id": zona_id, "variable": "humedad", "valor": hum, "unidad": "%", "marca_tiempo": ts},
        {"puesto_id": zona_id, "variable": "ocupacion", "valor": float(ocup), "unidad": "personas", "marca_tiempo": ts},
        {"puesto_id": zona_id, "variable": "consumo_w", "valor": cons, "unidad": "W", "marca_tiempo": ts},
    ]


def generar_historico(dias: int = 7, paso_min: int = 15, seed: int = 20261204) -> list[dict]:
    rng = random.Random(seed)
    now_local = datetime.now(NICARAGUA_TZ).replace(second=0, microsecond=0)
    now_local = now_local.replace(minute=(now_local.minute // paso_min) * paso_min)
    start_local = now_local - timedelta(days=dias)

    dia3_2300 = (start_local + timedelta(days=2)).replace(hour=23, minute=0)
    dia4_2215 = (start_local + timedelta(days=3)).replace(hour=22, minute=15)
    dia5_1500 = (start_local + timedelta(days=4)).replace(hour=15, minute=0)
    dia6_1600 = (start_local + timedelta(days=5)).replace(hour=16, minute=0)

    registros: list[dict] = []
    cur = start_local
    while cur <= now_local:
        for zid in ZONAS:
            muestra = simular_muestra(cur, zid, rng)
            if cur == dia3_2300 and zid == "NODO-DOCENTE":
                muestra[3]["valor"] = 885.0
            elif cur == dia4_2215 and zid == "NODO-ISLA-CEN":
                muestra[2]["valor"] = 2.0
            elif cur == dia5_1500 and zid == "NODO-RACK":
                muestra[0]["valor"] = 30.8
            elif cur == dia6_1600 and zid == "NODO-FILA-IZQ":
                muestra[1]["valor"] = 74.5
            registros.extend(muestra)
        cur += timedelta(minutes=paso_min)
    return registros


def main() -> None:
    parser = argparse.ArgumentParser(description="Generador historico de 7 dias ULSA")
    parser.add_argument("--dias", type=int, default=7)
    parser.add_argument("--paso-min", type=int, default=15)
    parser.add_argument("--output", type=str, default="historico_7_dias.json")
    args = parser.parse_args()

    datos = generar_historico(dias=args.dias, paso_min=args.paso_min)
    out = Path(args.output)
    out.write_text(json.dumps(datos, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"Generados {len(datos)} registros en {out.resolve()}")


if __name__ == "__main__":
    main()
