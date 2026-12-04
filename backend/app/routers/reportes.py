import csv
import io
from datetime import datetime, timedelta, timezone
from typing import Optional

from fastapi import APIRouter, Depends, Query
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

            # Tendencia comparando ultimo tercio vs primer tercio
            tendencia = "estable"
            if len(vals) >= 4:
                corte = max(1, len(vals) // 3)
                prom_ini = sum(vals[:corte]) / corte
                prom_fin = sum(vals[-corte:]) / corte
                delta = prom_fin - prom_ini
                umbral_delta = 0.3 if var_name == "temperatura" else (1.0 if var_name == "humedad" else 15.0 if var_name == "consumo_w" else 0.5)
                if delta > umbral_delta:
                    tendencia = "subiendo"
                elif delta < -umbral_delta:
                    tendencia = "bajando"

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
                tendencia=tendencia,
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
    _user: Usuario = Depends(require_roles("admin", "mantenimiento")),
    db: Session = Depends(get_db),
) -> StreamingResponse:
    q = db.query(LecturaLaboratorio).filter(LecturaLaboratorio.es_anomalia.is_(False))
    if zona:
        q = q.filter(LecturaLaboratorio.puesto_id == zona.strip().upper())
    if variable:
        q = q.filter(LecturaLaboratorio.variable == variable.strip().lower())
    if fecha_inicio:
        q = q.filter(LecturaLaboratorio.marca_tiempo >= fecha_inicio)
    if fecha_fin:
        q = q.filter(LecturaLaboratorio.marca_tiempo <= fecha_fin)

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
