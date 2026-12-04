import os
import subprocess
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.config import logger, settings
from app.database import get_db
from app.models import BitacoraRespaldo, LecturaLaboratorio, Usuario
from app.rules import evaluar_y_crear_alerta, validar_rango_fisico
from app.schemas import RespaldoResponse
from app.security import require_roles

router = APIRouter(prefix="/api/v1/admin", tags=["Administracion (Solo Admin)"])


@router.post("/inyectar-demo")
def inyectar_demo(
    user: Usuario = Depends(require_roles("admin")),
    db: Session = Depends(get_db),
) -> dict:
    """
    Endpoint exclusivo para rol admin durante la demostracion de 5 minutos:
    Inyecta al instante:
      1) 1 lectura valida normal (23.4 C en NODO-ISLA-CEN)
      2) 1 lectura corrupta/anomala (humedad 150 % en NODO-FILA-IZQ -> es_anomalia=TRUE)
      3) 1 alerta critica (30.8 C en NODO-RACK -> alerta severidad alta)
    """
    ahora = datetime.now(timezone.utc)

    # 1. Lectura valida normal
    lec_valida = LecturaLaboratorio(
        puesto_id="NODO-ISLA-CEN",
        variable="temperatura",
        valor=Decimal("23.40"),
        unidad="C",
        marca_tiempo=ahora,
        es_anomalia=False,
        motivo_anomalia=None,
    )
    db.add(lec_valida)

    # 2. Lectura corrupta / fuera de rango fisico
    es_anom, motivo = validar_rango_fisico("humedad", 150.0)
    lec_corrupta = LecturaLaboratorio(
        puesto_id="NODO-FILA-IZQ",
        variable="humedad",
        valor=Decimal("150.00"),
        unidad="%",
        marca_tiempo=ahora,
        es_anomalia=es_anom,
        motivo_anomalia=motivo,
    )
    db.add(lec_corrupta)

    # 3. Lectura critica (30.8 C en NODO-RACK)
    lec_critica = LecturaLaboratorio(
        puesto_id="NODO-RACK",
        variable="temperatura",
        valor=Decimal("30.80"),
        unidad="C",
        marca_tiempo=ahora,
        es_anomalia=False,
        motivo_anomalia=None,
    )
    db.add(lec_critica)
    db.flush()

    alerta = evaluar_y_crear_alerta(db, lec_critica)
    db.commit()

    logger.warning(
        "INYECCION DEMO ejecutada por admin=%s | valida_id=%s anomalia_id=%s alerta_id=%s",
        user.username,
        lec_valida.id,
        lec_corrupta.id,
        alerta.id if alerta else None,
    )

    return {
        "mensaje": "Escenario de demostracion inyectado exitosamente",
        "lectura_valida_id": lec_valida.id,
        "lectura_anomala_id": lec_corrupta.id,
        "motivo_anomalia": motivo,
        "alerta_critica_id": alerta.id if alerta else None,
        "zona_alerta": "NODO-RACK",
        "valor_alerta": 30.8,
    }


@router.post("/respaldo", response_model=RespaldoResponse, status_code=status.HTTP_201_CREATED)
def ejecutar_respaldo(
    user: Usuario = Depends(require_roles("admin")),
    db: Session = Depends(get_db),
) -> RespaldoResponse:
    """Ejecuta respaldo logico pg_dump y registra evidencia en bitacora_respaldos."""
    backup_dir = Path(settings.BACKUP_DIR)
    try:
        backup_dir.mkdir(parents=True, exist_ok=True)
    except OSError:
        backup_dir = Path(os.getcwd()) / "backups"
        backup_dir.mkdir(parents=True, exist_ok=True)

    ts = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
    filename = f"backup_lab_ulsa_{ts}.sql"
    filepath = backup_dir / filename

    env = os.environ.copy()
    env["PGPASSWORD"] = settings.POSTGRES_PASSWORD

    cmd = [
        "pg_dump",
        "-h",
        settings.POSTGRES_HOST,
        "-p",
        str(settings.POSTGRES_PORT),
        "-U",
        settings.POSTGRES_USER,
        "-d",
        settings.POSTGRES_DB,
        "-f",
        str(filepath),
    ]

    try:
        result = subprocess.run(cmd, env=env, capture_output=True, text=True, timeout=60)
        if result.returncode != 0:
            raise RuntimeError(result.stderr.strip() or "pg_dump retorno codigo de error")
        tamano_kb = max(1, filepath.stat().st_size // 1024)
        reg = BitacoraRespaldo(
            usuario_id=user.id,
            archivo_sql=filename,
            tamano_kb=tamano_kb,
            estado="exitoso",
        )
        db.add(reg)
        db.commit()
        db.refresh(reg)
        logger.info(
            "Respaldo pg_dump exitoso: archivo=%s tamano_kb=%d usuario=%s",
            filename,
            tamano_kb,
            user.username,
        )
        return RespaldoResponse.model_validate(reg)
    except Exception as exc:
        logger.error("Error ejecutando respaldo pg_dump: %s", exc)
        reg = BitacoraRespaldo(
            usuario_id=user.id,
            archivo_sql=filename,
            tamano_kb=0,
            estado="fallido",
        )
        db.add(reg)
        db.commit()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="No se pudo completar el respaldo de base de datos",
        )


@router.get("/respaldos", response_model=list[RespaldoResponse])
def listar_respaldos(
    _user: Usuario = Depends(require_roles("admin")),
    db: Session = Depends(get_db),
) -> list[RespaldoResponse]:
    rows = db.query(BitacoraRespaldo).order_by(BitacoraRespaldo.ejecutado_en.desc()).limit(50).all()
    return [RespaldoResponse.model_validate(r) for r in rows]
