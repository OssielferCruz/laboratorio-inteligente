from decimal import Decimal
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.config import logger
from app.database import get_db
from app.models import TelemetriaEquipo, Usuario, ZonaPuesto
from app.schemas import TelemetriaEquipoCreate, TelemetriaEquipoResponse
from app.security import require_roles, verify_api_key

router = APIRouter(prefix="/api/v1/equipos", tags=["Telemetria de Equipos (PCs)"])


@router.post(
    "/telemetria",
    response_model=TelemetriaEquipoResponse,
    status_code=status.HTTP_201_CREATED,
)
def registrar_telemetria(
    payload: TelemetriaEquipoCreate,
    _api_key: str = Depends(verify_api_key),
    db: Session = Depends(get_db),
) -> TelemetriaEquipoResponse:
    zona = db.query(ZonaPuesto).filter(ZonaPuesto.id == payload.zona_id).first()
    if not zona:
        logger.warning("Telemetria rechazada: zona_id '%s' inexistente", payload.zona_id)
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"Zona '{payload.zona_id}' no existe",
        )

    reg = TelemetriaEquipo(
        zona_id=payload.zona_id,
        equipo_id=payload.equipo_id,
        estado_energia=payload.estado_energia,
        cpu_pct=Decimal(str(round(payload.cpu_pct, 2))),
        ram_pct=Decimal(str(round(payload.ram_pct, 2))),
        uptime_horas=Decimal(str(round(payload.uptime_horas, 2))),
        origen=payload.origen,
        marca_tiempo=payload.marca_tiempo,
    )
    db.add(reg)
    db.commit()
    db.refresh(reg)

    return TelemetriaEquipoResponse(
        id=reg.id,
        zona_id=reg.zona_id,
        equipo_id=reg.equipo_id,
        estado_energia=reg.estado_energia,
        cpu_pct=float(reg.cpu_pct),
        ram_pct=float(reg.ram_pct),
        uptime_horas=float(reg.uptime_horas),
        origen=reg.origen,
        marca_tiempo=reg.marca_tiempo,
    )


@router.get("/estado")
def estado_equipos_por_zona(
    zona: Optional[str] = Query(default=None),
    _user: Usuario = Depends(require_roles("admin", "mantenimiento")),
    db: Session = Depends(get_db),
) -> dict:
    # Obtener el ultimo registro por equipo_id
    subq = (
        db.query(
            TelemetriaEquipo.equipo_id,
            func.max(TelemetriaEquipo.id).label("max_id"),
        )
        .group_by(TelemetriaEquipo.equipo_id)
        .subquery()
    )
    q = db.query(TelemetriaEquipo).join(subq, TelemetriaEquipo.id == subq.c.max_id)
    if zona:
        q = q.filter(TelemetriaEquipo.zona_id == zona.strip().upper())

    rows = q.order_by(TelemetriaEquipo.zona_id.asc(), TelemetriaEquipo.equipo_id.asc()).all()

    agrupado: dict[str, list[dict]] = {}
    encendidas_total = 0
    for r in rows:
        if r.estado_energia == "encendida":
            encendidas_total += 1
        agrupado.setdefault(r.zona_id, []).append(
            {
                "id": r.id,
                "zona_id": r.zona_id,
                "equipo_id": r.equipo_id,
                "estado_energia": r.estado_energia,
                "cpu_pct": float(r.cpu_pct),
                "ram_pct": float(r.ram_pct),
                "uptime_horas": float(r.uptime_horas),
                "origen": r.origen,
                "marca_tiempo": r.marca_tiempo.isoformat(),
            }
        )

    return {
        "total_equipos": len(rows),
        "encendidas": encendidas_total,
        "apagadas": len(rows) - encendidas_total,
        "por_zona": agrupado,
    }
