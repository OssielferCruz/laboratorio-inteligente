import csv
import io
from collections import defaultdict
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from typing import Literal, Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import StreamingResponse
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import Alerta, LecturaLaboratorio, TelemetriaEquipo, Usuario, ZonaPuesto
from app.schemas import (
    UNIDAD_POR_VARIABLE,
    DashboardResumenResponse,
    VariableStats,
    ZonaResumen,
)
from app.security import require_roles

router = APIRouter(tags=["Dashboard y Reportes"])

UMBRALES_TENDENCIA = {"temperatura": 0.3, "humedad": 1.0, "ocupacion": 0.5, "consumo_w": 15.0}
VARIABLES_ACUMULADAS = {"ocupacion", "consumo_w"}


def lecturas_validas(db, zona, variable, fecha_inicio, fecha_fin, valor_min=None, valor_max=None):
    q = db.query(LecturaLaboratorio).filter(LecturaLaboratorio.es_anomalia.is_(False))
    if zona:
        q = q.filter(LecturaLaboratorio.puesto_id == zona.strip().upper())
    if variable:
        q = q.filter(LecturaLaboratorio.variable == variable.strip().lower())
    if fecha_inicio:
        q = q.filter(LecturaLaboratorio.marca_tiempo >= fecha_inicio)
    if fecha_fin:
        q = q.filter(LecturaLaboratorio.marca_tiempo <= fecha_fin)
    if (valor_min is not None or valor_max is not None) and not variable:
        raise HTTPException(422, "Selecciona una variable para filtrar por valor.")
    if valor_min is not None and valor_max is not None and valor_min > valor_max:
        raise HTTPException(422, "El valor mínimo supera al máximo.")
    if valor_min is not None:
        q = q.filter(LecturaLaboratorio.valor >= valor_min)
    if valor_max is not None:
        q = q.filter(LecturaLaboratorio.valor <= valor_max)
    return q


def calcular_tendencia(valores, variable):
    if len(valores) >= 4:
        corte = len(valores) // 3
        delta = (sum(valores[-corte:]) - sum(valores[:corte])) / corte
        umbral = UMBRALES_TENDENCIA.get(variable, 0.5)
        if delta > umbral:
            return "subiendo"
        if delta < -umbral:
            return "bajando"
    return "estable"


def estimar_energia(marcas, valores):
    kwh = 0.0
    hay_cobertura = False
    for anterior, actual, potencia_anterior, potencia_actual in zip(
        marcas, marcas[1:], valores, valores[1:],
    ):
        horas = (actual - anterior).total_seconds() / 3600
        if 0 < horas <= 0.5:
            hay_cobertura = True
            kwh += (potencia_anterior + potencia_actual) / 2 * horas / 1000
    return round(kwh, 3) if hay_cobertura else None


def validar_periodo(fecha_inicio: datetime, fecha_fin: datetime) -> timedelta:
    if fecha_inicio.utcoffset() is None or fecha_fin.utcoffset() is None:
        raise HTTPException(422, "Indica la zona horaria de las fechas.")
    duracion = fecha_fin - fecha_inicio
    if not timedelta(0) < duracion <= timedelta(days=7):
        raise HTTPException(422, "Selecciona un intervalo válido de hasta 7 días.")
    return duracion


@router.get("/api/v1/reportes/historico")
def obtener_historico(
    fecha_inicio: datetime,
    fecha_fin: datetime,
    zona: Optional[str] = Query(default=None),
    variable: Optional[str] = Query(default=None),
    valor_min: Optional[Decimal] = Query(default=None, allow_inf_nan=False),
    valor_max: Optional[Decimal] = Query(default=None, allow_inf_nan=False),
    _user: Usuario = Depends(require_roles("admin", "mantenimiento")),
    db: Session = Depends(get_db),
) -> dict:
    duracion = validar_periodo(fecha_inicio, fecha_fin)

    minuto = func.date_trunc("minute", LecturaLaboratorio.marca_tiempo)
    filas = (
        lecturas_validas(db, zona, variable, fecha_inicio, fecha_fin, valor_min, valor_max)
        .with_entities(
            minuto, LecturaLaboratorio.variable, func.avg(LecturaLaboratorio.valor),
        )
        .group_by(minuto, LecturaLaboratorio.variable, LecturaLaboratorio.puesto_id)
        .order_by(minuto)
        .all()
    )
    promedios_por_minuto = defaultdict(lambda: defaultdict(list))
    for marca, nombre, promedio_zona in filas:
        if promedio_zona is not None:
            promedios_por_minuto[nombre][marca].append(float(promedio_zona))

    intervalo = 1 if duracion <= timedelta(hours=6) else 5 if duracion <= timedelta(days=1) else 15
    series, estadisticas = {}, {}
    for nombre, minutos in promedios_por_minuto.items():
        bloques = defaultdict(list)
        valores = []
        for marca, zonas in minutos.items():
            valor = sum(zonas) if nombre in VARIABLES_ACUMULADAS else sum(zonas) / len(zonas)
            valores.append(valor)
            bloque = marca.replace(minute=marca.minute - marca.minute % intervalo)
            bloques[bloque].append(valor)
        series[nombre] = [
            {"fecha": max(marca, fecha_inicio), "valor": round(sum(muestras) / len(muestras), 2)}
            for marca, muestras in bloques.items()
        ]
        promedio = sum(valores) / len(valores)
        estadisticas[nombre] = {
            "promedio": round(promedio, 2),
            "minimo": round(min(valores), 2),
            "maximo": round(max(valores), 2),
            "tendencia": calcular_tendencia(valores, nombre),
            "energia_kwh_periodo": estimar_energia(list(minutos), valores) if nombre == "consumo_w" else None,
        }

    return {"intervalo_minutos": intervalo, "series": series, "estadisticas": estadisticas}


@router.get("/api/v1/reportes/historico/lecturas")
def obtener_lecturas_historicas(
    fecha_inicio: datetime,
    fecha_fin: datetime,
    zona: Optional[str] = Query(default=None),
    variable: Optional[str] = Query(default=None),
    pagina: int = Query(default=1, ge=1),
    por_pagina: int = Query(default=20, ge=10, le=50),
    orden: Literal["recientes", "antiguas", "valor_asc", "valor_desc"] = Query(default="recientes"),
    valor_min: Optional[Decimal] = Query(default=None, allow_inf_nan=False),
    valor_max: Optional[Decimal] = Query(default=None, allow_inf_nan=False),
    _user: Usuario = Depends(require_roles("admin", "mantenimiento")),
    db: Session = Depends(get_db),
) -> dict:
    validar_periodo(fecha_inicio, fecha_fin)
    consulta = lecturas_validas(db, zona, variable, fecha_inicio, fecha_fin, valor_min, valor_max)
    fecha = LecturaLaboratorio.marca_tiempo
    valor = LecturaLaboratorio.valor
    identificador = LecturaLaboratorio.id
    ordenes = {
        "recientes": (fecha.desc(), identificador.desc()),
        "antiguas": (fecha.asc(), identificador.asc()),
        "valor_asc": (valor.asc().nulls_last(), fecha.desc(), identificador.desc()),
        "valor_desc": (valor.desc().nulls_last(), fecha.desc(), identificador.desc()),
    }
    if orden.startswith("valor") and not variable:
        raise HTTPException(422, "Selecciona una variable para ordenar por valor.")
    total = consulta.count()
    pagina = min(pagina, max(1, (total + por_pagina - 1) // por_pagina))
    lecturas = (
        consulta.order_by(*ordenes[orden])
        .offset((pagina - 1) * por_pagina)
        .limit(por_pagina)
        .all()
    )
    return {
        "pagina": pagina,
        "por_pagina": por_pagina,
        "total": total,
        "lecturas": [
            {
                "id": lectura.id,
                "puesto_id": lectura.puesto_id,
                "variable": lectura.variable,
                "valor": float(lectura.valor) if lectura.valor is not None else None,
                "unidad": lectura.unidad,
                "marca_tiempo": lectura.marca_tiempo,
            }
            for lectura in lecturas
        ],
    }


@router.get("/api/v1/dashboard/resumen", response_model=DashboardResumenResponse)
def obtener_resumen_dashboard(
    horas: int = Query(default=24, ge=1, le=168),
    _user: Usuario = Depends(require_roles("admin", "mantenimiento")),
    db: Session = Depends(get_db),
) -> DashboardResumenResponse:
    ahora = datetime.now(timezone.utc)
    desde = ahora - timedelta(hours=horas)

    zonas = db.query(ZonaPuesto).filter(ZonaPuesto.activo.is_(True)).order_by(ZonaPuesto.id).all()

    # Conteo de alertas activas por zona
    alertas_por_zona = dict(
        db.query(Alerta.puesto_id, func.count(Alerta.id))
        .filter(Alerta.estado == "activa")
        .group_by(Alerta.puesto_id)
        .all()
    )

    # Ultimo estado de cada PC
    sub_pc = (
        db.query(TelemetriaEquipo.equipo_id, func.max(TelemetriaEquipo.id).label("max_id"))
        .group_by(TelemetriaEquipo.equipo_id)
        .subquery()
    )
    pcs = db.query(TelemetriaEquipo).join(sub_pc, TelemetriaEquipo.id == sub_pc.c.max_id).all()
    pcs_por_zona: dict[str, list[TelemetriaEquipo]] = {}
    for pc in pcs:
        pcs_por_zona.setdefault(pc.zona_id, []).append(pc)

    zonas_resumen: list[ZonaResumen] = []
    energia_total_kwh = 0.0
    total_alertas_activas = sum(alertas_por_zona.values())

    for z in zonas:
        variables_stats: dict[str, VariableStats] = {}
        for var_name, unidad in UNIDAD_POR_VARIABLE.items():
            lecturas = (
                db.query(LecturaLaboratorio)
                .filter(
                    LecturaLaboratorio.puesto_id == z.id,
                    LecturaLaboratorio.variable == var_name,
                    LecturaLaboratorio.es_anomalia.is_(False),
                    LecturaLaboratorio.marca_tiempo >= desde,
                )
                .order_by(LecturaLaboratorio.marca_tiempo.asc())
                .all()
            )
            # Fallback al ultimo registro historico si no hubo lecturas en la ventana
            if not lecturas:
                ultima = (
                    db.query(LecturaLaboratorio)
                    .filter(
                        LecturaLaboratorio.puesto_id == z.id,
                        LecturaLaboratorio.variable == var_name,
                        LecturaLaboratorio.es_anomalia.is_(False),
                    )
                    .order_by(LecturaLaboratorio.marca_tiempo.desc())
                    .first()
                )
                if ultima and ultima.valor is not None:
                    val = float(ultima.valor)
                    variables_stats[var_name] = VariableStats(
                        ultimo_valor=val,
                        unidad=unidad,
                        ultima_fecha=ultima.marca_tiempo,
                        promedio=val,
                        maximo=val,
                        minimo=val,
                        tendencia="estable",
                    )
                else:
                    variables_stats[var_name] = VariableStats(unidad=unidad)
                continue

            vals = [float(l.valor) for l in lecturas if l.valor is not None]
            ultimo = vals[-1]
            promedio = round(sum(vals) / len(vals), 2)
            maximo = round(max(vals), 2)
            minimo = round(min(vals), 2)

            kwh_periodo = None
            if var_name == "consumo_w":
                # E = (P_promedio * horas) / 1000
                kwh_periodo = round((promedio * horas) / 1000.0, 3)
                energia_total_kwh += kwh_periodo

            variables_stats[var_name] = VariableStats(
                ultimo_valor=round(ultimo, 2),
                unidad=unidad,
                ultima_fecha=lecturas[-1].marca_tiempo,
                promedio=promedio,
                maximo=maximo,
                minimo=minimo,
                tendencia=calcular_tendencia(vals, var_name),
                energia_kwh_periodo=kwh_periodo,
            )

        pcs_zona = pcs_por_zona.get(z.id, [])
        pcs_enc = sum(1 for p in pcs_zona if p.estado_energia == "encendida")
        cnt_alertas = alertas_por_zona.get(z.id, 0)

        zonas_resumen.append(
            ZonaResumen(
                id=z.id,
                nombre=z.nombre,
                tipo_zona=z.tipo_zona,
                descripcion=z.descripcion,
                coords_3d_json=z.coords_3d_json,
                en_alerta=cnt_alertas > 0,
                alertas_activas=cnt_alertas,
                variables=variables_stats,
                pcs_encendidas=pcs_enc,
                pcs_total=len(pcs_zona),
            )
        )

    return DashboardResumenResponse(
        generado_en=ahora,
        periodo_horas=horas,
        total_alertas_activas=total_alertas_activas,
        energia_total_kwh=round(energia_total_kwh, 3),
        zonas=zonas_resumen,
    )


@router.get("/api/v1/reportes/exportar-csv")
def exportar_csv(
    zona: Optional[str] = Query(default=None),
    variable: Optional[str] = Query(default=None),
    fecha_inicio: Optional[datetime] = Query(default=None),
    fecha_fin: Optional[datetime] = Query(default=None),
    valor_min: Optional[Decimal] = Query(default=None, allow_inf_nan=False),
    valor_max: Optional[Decimal] = Query(default=None, allow_inf_nan=False),
    _user: Usuario = Depends(require_roles("admin", "mantenimiento")),
    db: Session = Depends(get_db),
) -> StreamingResponse:
    q = lecturas_validas(db, zona, variable, fecha_inicio, fecha_fin, valor_min, valor_max)
    rows = q.order_by(LecturaLaboratorio.marca_tiempo.asc()).all()

    buffer = io.StringIO()
    writer = csv.writer(buffer)
    writer.writerow(["id", "puesto_id", "variable", "valor", "unidad", "marca_tiempo"])
    for r in rows:
        writer.writerow(
            [
                r.id,
                r.puesto_id,
                r.variable,
                f"{float(r.valor):.2f}" if r.valor is not None else "",
                r.unidad,
                r.marca_tiempo.isoformat(),
            ]
        )

    buffer.seek(0)
    ts = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
    filename = f"reporte_lab_ulsa_{ts}.csv"
    return StreamingResponse(
        iter([buffer.getvalue()]),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )
