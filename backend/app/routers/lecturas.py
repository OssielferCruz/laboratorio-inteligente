from datetime import datetime
from decimal import Decimal
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.config import logger
from app.database import get_db
from app.models import LecturaLaboratorio, Usuario, ZonaPuesto
from app.rules import evaluar_y_crear_alerta, validar_rango_fisico
from app.schemas import LecturaCreate, LecturaResponse
from app.security import require_roles, verify_api_key

router = APIRouter(prefix="/api/v1/lecturas", tags=["Lecturas del Laboratorio"])


@router.post("", response_model=LecturaResponse, status_code=status.HTTP_201_CREATED)
def registrar_lectura(
    payload: LecturaCreate,
    _api_key: str = Depends(verify_api_key),
    db: Session = Depends(get_db),
) -> LecturaResponse:
    zona = db.query(ZonaPuesto).filter(ZonaPuesto.id == payload.puesto_id).first()
    if not zona:
        logger.warning("Ingesta rechazada (HTTP 422): puesto_id inexistente '%s'", payload.puesto_id)
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"Zona/puesto '{payload.puesto_id}' no existe en el catalogo",
        )

    es_anomalia, motivo = validar_rango_fisico(payload.variable, payload.valor)

    lectura = LecturaLaboratorio(
        puesto_id=payload.puesto_id,
        variable=payload.variable,
        valor=Decimal(str(round(payload.valor, 2))),
        unidad=payload.unidad,
        marca_tiempo=payload.marca_tiempo,
        es_anomalia=es_anomalia,
        motivo_anomalia=motivo,
    )
    db.add(lectura)
    db.flush()

    alerta = None
    if es_anomalia:
        logger.warning(
            "ANOMALIA FISICA DETECTADA (RF-02) | id=%s zona=%s variable=%s valor=%s motivo='%s'",
            lectura.id,
            lectura.puesto_id,
            lectura.variable,
            payload.valor,
            motivo,
        )
    else:
        alerta = evaluar_y_crear_alerta(db, lectura)

    db.commit()
    db.refresh(lectura)

    return LecturaResponse(
        id=lectura.id,
        puesto_id=lectura.puesto_id,
        variable=lectura.variable,
        valor=float(lectura.valor) if lectura.valor is not None else None,
        unidad=lectura.unidad,
        marca_tiempo=lectura.marca_tiempo,
        es_anomalia=lectura.es_anomalia,
        motivo_anomalia=lectura.motivo_anomalia,
        alerta_generada_id=alerta.id if alerta else None,
    )


@router.get("", response_model=list[LecturaResponse])
def consultar_lecturas(
    zona: Optional[str] = Query(default=None, description="ID de zona, ej. NODO-RACK"),
    variable: Optional[str] = Query(
        default=None, description="temperatura | humedad | ocupacion | consumo_w"
    ),
    fecha_inicio: Optional[datetime] = Query(default=None),
    fecha_fin: Optional[datetime] = Query(default=None),
    incluir_anomalias: bool = Query(default=False),
    limit: int = Query(default=1000, ge=1, le=10000),
    _user: Usuario = Depends(require_roles("admin", "mantenimiento")),
    db: Session = Depends(get_db),
) -> list[LecturaResponse]:
    q = db.query(LecturaLaboratorio)
    if not incluir_anomalias:
        q = q.filter(LecturaLaboratorio.es_anomalia.is_(False))
    if zona:
        q = q.filter(LecturaLaboratorio.puesto_id == zona.strip().upper())
    if variable:
        q = q.filter(LecturaLaboratorio.variable == variable.strip().lower())
    if fecha_inicio:
        q = q.filter(LecturaLaboratorio.marca_tiempo >= fecha_inicio)
    if fecha_fin:
        q = q.filter(LecturaLaboratorio.marca_tiempo <= fecha_fin)

    rows = q.order_by(LecturaLaboratorio.marca_tiempo.asc()).limit(limit).all()
    return [
        LecturaResponse(
            id=r.id,
            puesto_id=r.puesto_id,
            variable=r.variable,
            valor=float(r.valor) if r.valor is not None else None,
            unidad=r.unidad,
            marca_tiempo=r.marca_tiempo,
            es_anomalia=r.es_anomalia,
            motivo_anomalia=r.motivo_anomalia,
        )
        for r in rows
    ]
