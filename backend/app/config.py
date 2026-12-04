import logging
import os
from logging.handlers import TimedRotatingFileHandler
from pathlib import Path
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # PostgreSQL 16
    POSTGRES_DB: str = "lab_ulsa_db"
    POSTGRES_USER: str = "lab_ulsa_user"
    POSTGRES_PASSWORD: str = "UlsaLab2026!PgSecure"
    POSTGRES_HOST: str = "db"
    POSTGRES_PORT: int = 5432

    # Seguridad
    JWT_SECRET_KEY: str = "dev-secret-change-in-env-file-min-32-chars"
    JWT_ALGORITHM: str = "HS256"
    JWT_EXPIRE_MINUTES: int = 60
    INGEST_API_KEY: str = "dev-ingest-key-change-in-env"

    # Usuarios iniciales (seed)
    ADMIN_USERNAME: str = "admin"
    ADMIN_PASSWORD: str = "AdminUlsa2026!"
    MAINT_USERNAME: str = "mantenimiento"
    MAINT_PASSWORD: str = "MantUlsa2026!"

    # Operacion
    TZ: str = "America/Managua"
    LOG_DIR: str = "/app/logs"
    BACKUP_DIR: str = "/app/backups"

    # Umbrales de linea base (Tabla 1 y RF-05)
    TEMP_MIN: float = 18.0
    TEMP_MAX: float = 28.0
    HUM_MIN: float = 40.0
    HUM_MAX: float = 70.0
    CONSUMO_DIURNO_MAX: float = 4500.0
    CONSUMO_NOCTURNO_MAX: float = 500.0

    @property
    def database_url(self) -> str:
        return (
            f"postgresql+psycopg2://{self.POSTGRES_USER}:{self.POSTGRES_PASSWORD}"
            f"@{self.POSTGRES_HOST}:{self.POSTGRES_PORT}/{self.POSTGRES_DB}"
        )


settings = Settings()


def setup_logging() -> logging.Logger:
    """Configura logging estructurado con rotacion diaria en logs/sistema.log."""
    log_dir = Path(settings.LOG_DIR)
    try:
        log_dir.mkdir(parents=True, exist_ok=True)
    except OSError:
        log_dir = Path(os.getcwd()) / "logs"
        log_dir.mkdir(parents=True, exist_ok=True)

    log_file = log_dir / "sistema.log"
    logger = logging.getLogger("lab_ulsa")
    logger.setLevel(logging.INFO)

    if not logger.handlers:
        formatter = logging.Formatter(
            "%(asctime)s | %(levelname)s | %(name)s | %(message)s",
            datefmt="%Y-%m-%dT%H:%M:%S%z",
        )
        file_handler = TimedRotatingFileHandler(
            filename=str(log_file),
            when="midnight",
            interval=1,
            backupCount=30,
            encoding="utf-8",
        )
        file_handler.setFormatter(formatter)

        stream_handler = logging.StreamHandler()
        stream_handler.setFormatter(formatter)

        logger.addHandler(file_handler)
        logger.addHandler(stream_handler)

    return logger


logger = setup_logging()
