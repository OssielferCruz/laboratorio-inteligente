from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.config import logger, settings
from app.database import get_db
from app.models import Usuario
from app.schemas import LoginRequest, TokenResponse
from app.security import create_access_token, verify_password

router = APIRouter(prefix="/api/v1/auth", tags=["Autenticacion"])


@router.post("/login", response_model=TokenResponse)
def login(payload: LoginRequest, db: Session = Depends(get_db)) -> TokenResponse:
    user = (
        db.query(Usuario)
        .filter(Usuario.username == payload.username.strip(), Usuario.activo.is_(True))
        .first()
    )
    if not user or not verify_password(payload.password, user.password_hash):
        logger.warning("Inicio de sesion fallido para usuario='%s'", payload.username)
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Credenciales invalidas",
        )

    token = create_access_token(user)
    logger.info("Inicio de sesion exitoso: usuario=%s rol=%s", user.username, user.rol)
    return TokenResponse(
        access_token=token,
        token_type="bearer",
        rol=user.rol,
        username=user.username,
        expires_in_minutes=settings.JWT_EXPIRE_MINUTES,
    )
