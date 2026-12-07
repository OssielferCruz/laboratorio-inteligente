from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.config import logger
from app.database import get_db
from app.models import Alerta, Usuario
from app.schemas import AlertaResponse
from app.security import require_roles

router = APIRouter(prefix="/api/v1/alertas", tags=["Alertas"])


@router.get("", response_model=list[AlertaResponse])
def listar_alertas(
    zona: Optional[str] = Query(default=None),
    estado: Optional[str] = Query(default=None, description="activa | atendida"),
    severidad: Optional[str] = Query(default=None, description="media | alta"),
    variable: Optional[str] = Query(default=None),
    alerta_id: Optional[int] = Query(default=None, ge=1),
    limit: int = Query(default=200, ge=1, le=1000),
    _user: Usuario = Depends(require_roles("admin", "mantenimiento")),
    db: Session = Depends(get_db),
) -> list[AlertaResponse]:
    q = db.query(Alerta)
    if zona:
        q = q.filter(Alerta.puesto_id == zona.strip().upper())
    if estado:
        q = q.filter(Alerta.estado == estado.strip().lower())
    if severidad:
        q = q.filter(Alerta.severidad == severidad.strip().lower())
    if variable:
        q = q.filter(Alerta.variable == variable.strip().lower())
    if alerta_id is not None:
        q = q.filter(Alerta.id == alerta_id)

    rows = q.order_by((Alerta.estado == "activa").desc(), Alerta.creada_en.desc(), Alerta.id.desc()).limit(limit).all()
    return [
        AlertaResponse(
            id=a.id,
            puesto_id=a.puesto_id,
            lectura_id=a.lectura_id,
            variable=a.variable,
            valor_detectado=float(a.valor_detectado),
            umbral_ref=a.umbral_ref,
            severidad=a.severidad,
            estado=a.estado,
            creada_en=a.creada_en,
        )
        for a in rows
    ]


@router.patch("/{alerta_id}/atender", response_model=AlertaResponse)
def atender_alerta(
    alerta_id: int,
    user: Usuario = Depends(require_roles("admin", "mantenimiento")),
    db: Session = Depends(get_db),
) -> AlertaResponse:
    alerta = db.query(Alerta).filter(Alerta.id == alerta_id).first()
    if not alerta:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Alerta id={alerta_id} no encontrada",
        )
    alerta.estado = "atendida"
    db.commit()
    db.refresh(alerta)
    logger.info("Alerta id=%s marcada como atendida por usuario=%s", alerta.id, user.username)
    return AlertaResponse(
        id=alerta.id,
        puesto_id=alerta.puesto_id,
        lectura_id=alerta.lectura_id,
        variable=alerta.variable,
        valor_detectado=float(alerta.valor_detectado),
        umbral_ref=alerta.umbral_ref,
        severidad=alerta.severidad,
        estado=alerta.estado,
        creada_en=alerta.creada_en,
    )
