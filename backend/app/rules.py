from datetime import datetime, timedelta, timezone
from decimal import Decimal
from typing import Optional

from sqlalchemy.orm import Session

from app.config import logger, settings
from app.models import Alerta, LecturaLaboratorio

# Nicaragua (America/Managua) opera permanentemente en UTC-6 sin horario de verano
NICARAGUA_TZ = timezone(timedelta(hours=-6))

# Limites fisicos plausibles (Nivel 2 de RF-02)
RANGOS_FISICOS: dict[str, tuple[float, float]] = {
    "temperatura": (-10.0, 80.0),
    "humedad": (0.0, 100.0),
    "ocupacion": (0.0, 100.0),
    "consumo_w": (0.0, 50000.0),
}


def validar_rango_fisico(variable: str, valor: float) -> tuple[bool, Optional[str]]:
    """Evalua si una lectura esta fuera de rango fisico plausible (RF-02 Nivel 2)."""
    min_val, max_val = RANGOS_FISICOS[variable]
    if valor < min_val or valor > max_val:
        motivo = (
            f"Valor fuera de rango fisico plausible para {variable}: "
            f"{valor} (esperado [{min_val}, {max_val}])"
        )
        return True, motivo
    return False, None


def es_horario_operativo(marca_tiempo: datetime) -> bool:
    """
    Horario operativo oficial del Laboratorio ULSA:
    - Lunes a Viernes (0..4): 07:00 a 21:00
    - Sabados (5): 08:00 a 17:00
    - Domingos (6): fuera de horario
    """
    if marca_tiempo.tzinfo is None:
        local_dt = marca_tiempo.replace(tzinfo=NICARAGUA_TZ)
    else:
        local_dt = marca_tiempo.astimezone(NICARAGUA_TZ)

    wd = local_dt.weekday()
    hora = local_dt.hour + (local_dt.minute / 60.0)
    if 0 <= wd <= 4:
        return 7.0 <= hora < 21.0
    if wd == 5:
        return 8.0 <= hora < 17.0
    return False


def evaluar_y_crear_alerta(db: Session, lectura: LecturaLaboratorio) -> Optional[Alerta]:
    """
    Motor de alertas por umbral (RF-05).
    No genera alertas sobre lecturas marcadas como anomalia fisica.
    """
    if lectura.es_anomalia or lectura.valor is None:
        return None

    valor = float(lectura.valor)
    variable = lectura.variable
    alerta_spec: Optional[tuple[str, str]] = None  # (umbral_ref, severidad)

    if variable == "temperatura":
        if valor < settings.TEMP_MIN:
            sev = "alta" if valor < 16.0 else "media"
            alerta_spec = (f"< {settings.TEMP_MIN} C", sev)
        elif valor > settings.TEMP_MAX:
            sev = "alta" if valor >= 29.5 else "media"
            alerta_spec = (f"> {settings.TEMP_MAX} C", sev)

    elif variable == "humedad":
        if valor < settings.HUM_MIN:
            sev = "alta" if valor < 35.0 else "media"
            alerta_spec = (f"< {settings.HUM_MIN} %", sev)
        elif valor > settings.HUM_MAX:
            sev = "alta" if valor >= 73.0 else "media"
            alerta_spec = (f"> {settings.HUM_MAX} %", sev)

    elif variable == "ocupacion":
        if valor > 0 and not es_horario_operativo(lectura.marca_tiempo):
            alerta_spec = ("Presencia > 0 fuera de horario", "alta")

    elif variable == "consumo_w":
        en_horario = es_horario_operativo(lectura.marca_tiempo)
        if not en_horario and valor > settings.CONSUMO_NOCTURNO_MAX:
            alerta_spec = (f"> {int(settings.CONSUMO_NOCTURNO_MAX)} W (nocturno)", "alta")
        elif en_horario and valor > settings.CONSUMO_DIURNO_MAX:
            # Regla RF-05: > 4,500 W en horario operativo (2 lecturas consecutivas)
            prev = (
                db.query(LecturaLaboratorio)
                .filter(
                    LecturaLaboratorio.puesto_id == lectura.puesto_id,
                    LecturaLaboratorio.variable == "consumo_w",
                    LecturaLaboratorio.es_anomalia.is_(False),
                    LecturaLaboratorio.id != lectura.id,
                    LecturaLaboratorio.marca_tiempo <= lectura.marca_tiempo,
                )
                .order_by(LecturaLaboratorio.marca_tiempo.desc(), LecturaLaboratorio.id.desc())
                .first()
            )
            if prev is not None and prev.valor is not None and float(prev.valor) > settings.CONSUMO_DIURNO_MAX:
                alerta_spec = (
                    f"> {int(settings.CONSUMO_DIURNO_MAX)} W (2 lecturas consecutivas)",
                    "alta",
                )

    if alerta_spec is None:
        return None

    umbral_ref, severidad = alerta_spec
    alerta = Alerta(
        puesto_id=lectura.puesto_id,
        lectura_id=lectura.id,
        variable=variable,
        valor_detectado=Decimal(str(round(valor, 2))),
        umbral_ref=umbral_ref,
        severidad=severidad,
        estado="activa",
        creada_en=lectura.marca_tiempo,
    )
    db.add(alerta)
    db.flush()
    logger.warning(
        "ALERTA GENERADA | id=%s zona=%s variable=%s valor=%s umbral='%s' severidad=%s",
        alerta.id,
        alerta.puesto_id,
        alerta.variable,
        valor,
        umbral_ref,
        severidad,
    )
    return alerta
