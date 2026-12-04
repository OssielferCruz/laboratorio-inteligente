import math
import random
from datetime import datetime, timedelta
from decimal import Decimal

from sqlalchemy.orm import Session

from app.config import logger, settings
from app.models import Alerta, LecturaLaboratorio, TelemetriaEquipo, Usuario, ZonaPuesto
from app.rules import NICARAGUA_TZ, es_horario_operativo
from app.security import hash_password

# Coordenadas 3D calibradas a los nodos reales de lab_ulsa.glb:
# Frente (Pizarras/Docente): x~16.7..18.0 | Posterior (Rack2): x~23.31
# Puerta y Fila Izquierda (+Z): z~-62.43 | Isla Central: z~-64.92 | Fila Derecha (-Z): z~-67.42
ZONAS_INICIALES = [
    {
        "id": "NODO-RACK",
        "nombre": "Rack de Red y Servidores",
        "tipo_zona": "infraestructura_critica",
        "descripcion": "Rack posterior con switches y servidores (carga base 300 W 24/7, +2.5 C).",
        "coords_3d_json": {
            "position": "23.31m 1.55m -64.39m",
            "normal": "0m 1m 0m",
            "orbit": "-65deg 50deg 8.5m",
        },
    },
    {
        "id": "NODO-FILA-IZQ",
        "nombre": "Fila Lateral Izquierda",
        "tipo_zona": "estaciones_estudiantes",
        "descripcion": "6 puestos junto a ventanales izquierdos y puerta de acceso (carga solar 13:00-17:00).",
        "coords_3d_json": {
            "position": "21.30m 1.35m -62.43m",
            "normal": "0m 1m 0m",
            "orbit": "55deg 56deg 9.5m",
        },
    },
    {
        "id": "NODO-ISLA-CEN",
        "nombre": "Isla Central Doble",
        "tipo_zona": "estaciones_estudiantes",
        "descripcion": "12 puestos en isla central doble con alta densidad termica.",
        "coords_3d_json": {
            "position": "21.10m 1.35m -64.92m",
            "normal": "0m 1m 0m",
            "orbit": "85deg 52deg 9.5m",
        },
    },
    {
        "id": "NODO-FILA-DER",
        "nombre": "Fila Lateral Derecha",
        "tipo_zona": "estaciones_estudiantes",
        "descripcion": "6 puestos junto a ventanales derechos con ganancia solar vespertina (13:00-17:00).",
        "coords_3d_json": {
            "position": "21.30m 1.35m -67.42m",
            "normal": "0m 1m 0m",
            "orbit": "115deg 56deg 9.5m",
        },
    },
    {
        "id": "NODO-DOCENTE",
        "nombre": "Puesto Docente y Proyector",
        "tipo_zona": "docente",
        "descripcion": "Puesto frontal del docente (PC-DOCENTE con agente real psutil) y proyector de techo.",
        "coords_3d_json": {
            "position": "17.95m 1.35m -65.00m",
            "normal": "0m 1m 0m",
            "orbit": "75deg 58deg 8.5m",
        },
    },
]

INVENTARIO_PCS: list[tuple[str, str]] = (
    [("NODO-FILA-IZQ", f"PC-IZQ-{i:02d}") for i in range(1, 7)]
    + [("NODO-ISLA-CEN", f"PC-CEN-{i:02d}") for i in range(1, 13)]
    + [("NODO-FILA-DER", f"PC-DER-{i:02d}") for i in range(1, 7)]
    + [("NODO-DOCENTE", "PC-DOCENTE")]
)


def _simular_punto_fisico(
    dt_local: datetime, zona_id: str, rng: random.Random
) -> tuple[float, float, int, float]:
    """
    Genera (temperatura, humedad, ocupacion, consumo_w) con correlacion fisica real:
    - Horario L-V 07:00-21:00, S 08:00-17:00
    - Ganancia solar vespertina 13:00-17:00 en NODO-FILA-IZQ y NODO-FILA-DER
    - NODO-RACK +2.5 C mas caliente y 300 W continuos 24/7
    """
    en_horario = es_horario_operativo(dt_local)
    hora = dt_local.hour + dt_local.minute / 60.0

    # Ocupacion por bloque horario y zona
    if en_horario:
        # Picos de clase entre 08-12 y 14-18
        factor_clase = 0.75 + 0.25 * math.sin((hora - 8.0) * math.pi / 12.0)
        if zona_id == "NODO-FILA-IZQ":
            ocupacion = max(0, min(6, round(5 * factor_clase + rng.uniform(-1.2, 1.0))))
        elif zona_id == "NODO-ISLA-CEN":
            ocupacion = max(0, min(12, round(10 * factor_clase + rng.uniform(-2.0, 1.5))))
        elif zona_id == "NODO-FILA-DER":
            ocupacion = max(0, min(6, round(5 * factor_clase + rng.uniform(-1.2, 1.0))))
        elif zona_id == "NODO-DOCENTE":
            ocupacion = 1 if factor_clase > 0.35 else 0
        else:  # NODO-RACK
            ocupacion = 0
    else:
        ocupacion = 0

    # Consumo electrico correlacionado con ocupacion / equipos encendidos
    if zona_id == "NODO-RACK":
        consumo_w = round(300.0 + rng.uniform(-8.0, 12.0), 2)
    elif en_horario:
        if zona_id == "NODO-DOCENTE":
            # PC docente (~125 W) + proyector (250 W) + parte iluminacion
            consumo_w = round(125.0 + (250.0 if ocupacion > 0 else 15.0) + 80.0 + rng.uniform(-15, 15), 2)
        elif zona_id == "NODO-ISLA-CEN":
            # 12 puestos + iluminacion central
            consumo_w = round(ocupacion * 125.0 + 160.0 + rng.uniform(-35, 35), 2)
        else:
            # Filas laterales (6 puestos + iluminacion lateral)
            consumo_w = round(ocupacion * 125.0 + 80.0 + rng.uniform(-20, 20), 2)
    else:
        # Carga fantasma / standby nocturno (total ~75 W repartido + 300 W del rack)
        consumo_w = round(18.0 + rng.uniform(-3.0, 5.0), 2)

    # Temperatura correlacionada con hora del dia, ocupacion, consumo y carga solar
    ciclo_diurno = 1.6 * math.sin((hora - 9.0) * math.pi / 12.0)
    carga_termica_ocup = ocupacion * 0.14
    carga_solar = 0.0
    if zona_id in ("NODO-FILA-IZQ", "NODO-FILA-DER") and 13.0 <= hora <= 17.0:
        carga_solar = 2.1 * math.sin((hora - 13.0) * math.pi / 4.0)

    base_temp = 22.8 if en_horario else 21.6
    offset_rack = 2.5 if zona_id == "NODO-RACK" else 0.0
    temperatura = round(
        base_temp + ciclo_diurno + carga_termica_ocup + carga_solar + offset_rack + rng.uniform(-0.35, 0.35),
        2,
    )

    # Humedad relativa (inversamente correlacionada con temperatura en Leon, Nicaragua)
    humedad = round(
        max(42.0, min(68.0, 58.0 - (temperatura - 23.0) * 1.1 + rng.uniform(-2.0, 2.0))),
        2,
    )

    return temperatura, humedad, ocupacion, consumo_w


def run_seed(db: Session) -> None:
    """
    Inicializacion automatica reproducible (RNF-06 y Anexo D):
    Si zonas_puestos esta vacia, crea las 5 zonas, los 2 usuarios, el historico de 7 dias
    con los 4 incidentes narrativos y el estado inicial de las 25 PCs.
    """
    if db.query(ZonaPuesto).count() > 0:
        logger.info("Base de datos ya inicializada; se omite seed automatico.")
        return

    logger.info("Iniciando auto-seed de base de datos (5 zonas, 2 usuarios, 7 dias historicos)...")

    # 1. Poblar las 5 zonas
    for z in ZONAS_INICIALES:
        db.add(ZonaPuesto(**z, activo=True))
    db.flush()

    # 2. Poblar los 2 usuarios por defecto desde .env (bcrypt)
    usuarios = [
        Usuario(
            username=settings.ADMIN_USERNAME,
            password_hash=hash_password(settings.ADMIN_PASSWORD),
            rol="admin",
            activo=True,
        ),
        Usuario(
            username=settings.MAINT_USERNAME,
            password_hash=hash_password(settings.MAINT_PASSWORD),
            rol="mantenimiento",
            activo=True,
        ),
    ]
    db.add_all(usuarios)
    db.flush()

    # 3. Generar historico correlacionado de 7 dias (paso de 15 min -> 672 muestras por zona)
    rng = random.Random(20261204)
    now_local = datetime.now(NICARAGUA_TZ).replace(second=0, microsecond=0)
    # Redondear al multiplo de 15 min mas cercano hacia abajo
    now_local = now_local.replace(minute=(now_local.minute // 15) * 15)
    start_local = now_local - timedelta(days=7)

    # Fechas exactas de los 4 incidentes narrativos (Seccion 5.3)
    dia3_2300 = (start_local + timedelta(days=2)).replace(hour=23, minute=0)
    dia4_2215 = (start_local + timedelta(days=3)).replace(hour=22, minute=15)
    dia5_1500 = (start_local + timedelta(days=4)).replace(hour=15, minute=0)
    dia6_1600 = (start_local + timedelta(days=5)).replace(hour=16, minute=0)

    lecturas_batch: list[dict] = []
    incidentes_pendientes: list[tuple[str, str, float, str, str, datetime]] = []

    current = start_local
    while current <= now_local:
        for z in ZONAS_INICIALES:
            zid = z["id"]
            temp, hum, ocup, cons = _simular_punto_fisico(current, zid, rng)

            # Inyectar los 4 incidentes narrativos exactos
            if current == dia3_2300 and zid == "NODO-DOCENTE":
                cons = 885.0
                incidentes_pendientes.append(
                    (zid, "consumo_w", cons, "> 500 W (nocturno)", "alta", current)
                )
            elif current == dia4_2215 and zid == "NODO-ISLA-CEN":
                ocup = 2
                incidentes_pendientes.append(
                    (zid, "ocupacion", float(ocup), "Presencia > 0 fuera de horario", "alta", current)
                )
            elif current == dia5_1500 and zid == "NODO-RACK":
                temp = 30.8
                incidentes_pendientes.append(
                    (zid, "temperatura", temp, "> 28.0 C", "alta", current)
                )
            elif current == dia6_1600 and zid == "NODO-FILA-IZQ":
                hum = 74.5
                incidentes_pendientes.append(
                    (zid, "humedad", hum, "> 70.0 %", "alta", current)
                )

            lecturas_batch.extend(
                [
                    {
                        "puesto_id": zid,
                        "variable": "temperatura",
                        "valor": Decimal(str(temp)),
                        "unidad": "C",
                        "marca_tiempo": current,
                        "es_anomalia": False,
                        "motivo_anomalia": None,
                    },
                    {
                        "puesto_id": zid,
                        "variable": "humedad",
                        "valor": Decimal(str(hum)),
                        "unidad": "%",
                        "marca_tiempo": current,
                        "es_anomalia": False,
                        "motivo_anomalia": None,
                    },
                    {
                        "puesto_id": zid,
                        "variable": "ocupacion",
                        "valor": Decimal(str(ocup)),
                        "unidad": "personas",
                        "marca_tiempo": current,
                        "es_anomalia": False,
                        "motivo_anomalia": None,
                    },
                    {
                        "puesto_id": zid,
                        "variable": "consumo_w",
                        "valor": Decimal(str(cons)),
                        "unidad": "W",
                        "marca_tiempo": current,
                        "es_anomalia": False,
                        "motivo_anomalia": None,
                    },
                ]
            )
        current += timedelta(minutes=15)

    db.bulk_insert_mappings(LecturaLaboratorio, lecturas_batch)
    db.flush()

    # 4. Persistir las 4 alertas narrativas vinculadas a sus lecturas
    for zid, var, val, umbral, sev, ts in incidentes_pendientes:
        lec = (
            db.query(LecturaLaboratorio)
            .filter(
                LecturaLaboratorio.puesto_id == zid,
                LecturaLaboratorio.variable == var,
                LecturaLaboratorio.marca_tiempo == ts,
            )
            .first()
        )
        db.add(
            Alerta(
                puesto_id=zid,
                lectura_id=lec.id if lec else None,
                variable=var,
                valor_detectado=Decimal(str(val)),
                umbral_ref=umbral,
                severidad=sev,
                estado="activa",
                creada_en=ts,
            )
        )

    # 5. Estado inicial de las 25 PCs en telemetria_equipos
    en_horario_actual = es_horario_operativo(now_local)
    equipos_batch: list[dict] = []
    for zona_id, equipo_id in INVENTARIO_PCS:
        encendida = True if equipo_id == "PC-DOCENTE" else (en_horario_actual and rng.random() < 0.8)
        equipos_batch.append(
            {
                "zona_id": zona_id,
                "equipo_id": equipo_id,
                "estado_energia": "encendida" if encendida else "apagada",
                "cpu_pct": Decimal(str(round(rng.uniform(12.0, 58.0), 2))) if encendida else Decimal("0.00"),
                "ram_pct": Decimal(str(round(rng.uniform(30.0, 72.0), 2))) if encendida else Decimal("0.00"),
                "uptime_horas": Decimal(str(round(rng.uniform(1.0, 8.5), 2))) if encendida else Decimal("0.00"),
                "origen": "simulado",
                "marca_tiempo": now_local,
            }
        )
    db.bulk_insert_mappings(TelemetriaEquipo, equipos_batch)

    db.commit()
    logger.info(
        "Auto-seed completado: 5 zonas, 2 usuarios, %d lecturas historicas, %d alertas narrativas, 25 PCs.",
        len(lecturas_batch),
        len(incidentes_pendientes),
    )
