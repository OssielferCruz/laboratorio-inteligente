from contextlib import asynccontextmanager

from fastapi import FastAPI, Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy import text
from sqlalchemy.exc import OperationalError, SQLAlchemyError

from app.config import logger
from app.database import Base, SessionLocal, engine
from app.routers import admin, alertas, auth, equipos, lecturas, reportes
from app.seed import run_seed


@asynccontextmanager
async def lifespan(_app: FastAPI):
    logger.info("Iniciando API del Sistema de Monitoreo del Laboratorio ULSA...")
    try:
        Base.metadata.create_all(bind=engine)
        db = SessionLocal()
        try:
            run_seed(db)
        finally:
            db.close()
    except Exception as exc:
        logger.error("Error durante la inicializacion de base de datos: %s", exc)
    yield
    logger.info("Deteniendo API del Sistema de Monitoreo del Laboratorio ULSA.")


app = FastAPI(
    title="Sistema Inteligente de Monitoreo — Laboratorio de Cibernetica Electronica (ULSA)",
    description=(
        "API REST para captura, validacion en dos niveles (RF-02), persistencia normalizada "
        "en PostgreSQL 16 (RF-03), motor de alertas por umbral (RF-05), telemetria de equipos "
        "(RF-07) y Gemelo Digital 3D (RF-08)."
    ),
    version="1.0.0",
    lifespan=lifespan,
    docs_url="/docs",
    redoc_url="/redoc",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.exception_handler(RequestValidationError)
async def validation_exception_handler(request: Request, exc: RequestValidationError):
    logger.warning(
        "Validacion fallida (HTTP 422) en %s %s | errores=%s",
        request.method,
        request.url.path,
        exc.errors(),
    )
    return JSONResponse(
        status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
        content={"detail": exc.errors()},
    )


@app.exception_handler(OperationalError)
@app.exception_handler(SQLAlchemyError)
async def sqlalchemy_exception_handler(request: Request, exc: SQLAlchemyError):
    logger.error(
        "Error controlado de base de datos (HTTP 503) en %s %s | tipo=%s",
        request.method,
        request.url.path,
        type(exc).__name__,
    )
    return JSONResponse(
        status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
        content={"detail": "Servicio de base de datos temporalmente no disponible"},
    )


@app.get("/health", tags=["Salud"])
def health_check():
    db = SessionLocal()
    try:
        db.execute(text("SELECT 1"))
        return {"status": "ok", "database": "connected"}
    finally:
        db.close()


app.include_router(auth.router)
app.include_router(lecturas.router)
app.include_router(alertas.router)
app.include_router(equipos.router)
app.include_router(reportes.router)
app.include_router(admin.router)
