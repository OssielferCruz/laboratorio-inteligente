from datetime import datetime
from decimal import Decimal
from typing import Any, Optional

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    Text,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base


class ZonaPuesto(Base):
    __tablename__ = "zonas_puestos"

    id: Mapped[str] = mapped_column(String(20), primary_key=True)
    nombre: Mapped[str] = mapped_column(String(80), nullable=False)
    tipo_zona: Mapped[str] = mapped_column(String(30), nullable=False)
    descripcion: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    coords_3d_json: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
    activo: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)

    lecturas: Mapped[list["LecturaLaboratorio"]] = relationship(back_populates="zona")
    alertas: Mapped[list["Alerta"]] = relationship(back_populates="zona")
    equipos: Mapped[list["TelemetriaEquipo"]] = relationship(back_populates="zona")


class LecturaLaboratorio(Base):
    __tablename__ = "lecturas_laboratorio"
    __table_args__ = (
        CheckConstraint(
            "variable IN ('temperatura','humedad','ocupacion','consumo_w')",
            name="ck_lecturas_variable",
        ),
        Index("idx_lecturas_tiempo", "puesto_id", "variable", "marca_tiempo"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    puesto_id: Mapped[str] = mapped_column(
        String(20), ForeignKey("zonas_puestos.id"), nullable=False
    )
    variable: Mapped[str] = mapped_column(String(25), nullable=False)
    valor: Mapped[Optional[Decimal]] = mapped_column(Numeric(10, 2), nullable=True)
    unidad: Mapped[str] = mapped_column(String(10), nullable=False)
    marca_tiempo: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    es_anomalia: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    motivo_anomalia: Mapped[Optional[str]] = mapped_column(String(120), nullable=True)

    zona: Mapped["ZonaPuesto"] = relationship(back_populates="lecturas")


class Alerta(Base):
    __tablename__ = "alertas"
    __table_args__ = (
        CheckConstraint("severidad IN ('media','alta')", name="ck_alertas_severidad"),
        CheckConstraint("estado IN ('activa','atendida')", name="ck_alertas_estado"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    puesto_id: Mapped[str] = mapped_column(
        String(20), ForeignKey("zonas_puestos.id"), nullable=False
    )
    lectura_id: Mapped[Optional[int]] = mapped_column(
        BigInteger, ForeignKey("lecturas_laboratorio.id"), nullable=True
    )
    variable: Mapped[str] = mapped_column(String(25), nullable=False)
    valor_detectado: Mapped[Decimal] = mapped_column(Numeric(10, 2), nullable=False)
    umbral_ref: Mapped[str] = mapped_column(String(50), nullable=False)
    severidad: Mapped[str] = mapped_column(String(15), nullable=False)
    estado: Mapped[str] = mapped_column(String(20), nullable=False, default="activa")
    creada_en: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )

    zona: Mapped["ZonaPuesto"] = relationship(back_populates="alertas")


class TelemetriaEquipo(Base):
    __tablename__ = "telemetria_equipos"
    __table_args__ = (
        CheckConstraint(
            "estado_energia IN ('encendida','apagada')", name="ck_telemetria_estado"
        ),
        CheckConstraint("origen IN ('real','simulado')", name="ck_telemetria_origen"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    zona_id: Mapped[str] = mapped_column(
        String(20), ForeignKey("zonas_puestos.id"), nullable=False
    )
    equipo_id: Mapped[str] = mapped_column(String(20), nullable=False)
    estado_energia: Mapped[str] = mapped_column(String(15), nullable=False)
    cpu_pct: Mapped[Decimal] = mapped_column(Numeric(5, 2), nullable=False, default=0)
    ram_pct: Mapped[Decimal] = mapped_column(Numeric(5, 2), nullable=False, default=0)
    uptime_horas: Mapped[Decimal] = mapped_column(Numeric(8, 2), nullable=False, default=0)
    origen: Mapped[str] = mapped_column(String(15), nullable=False)
    marca_tiempo: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)

    zona: Mapped["ZonaPuesto"] = relationship(back_populates="equipos")


class Usuario(Base):
    __tablename__ = "usuarios"
    __table_args__ = (
        CheckConstraint("rol IN ('admin','mantenimiento')", name="ck_usuarios_rol"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    username: Mapped[str] = mapped_column(String(40), unique=True, nullable=False)
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    rol: Mapped[str] = mapped_column(String(20), nullable=False)
    activo: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    creado_en: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class BitacoraRespaldo(Base):
    __tablename__ = "bitacora_respaldos"
    __table_args__ = (
        CheckConstraint(
            "estado IN ('exitoso','fallido')", name="ck_bitacora_respaldo_estado"
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    usuario_id: Mapped[Optional[int]] = mapped_column(
        Integer, ForeignKey("usuarios.id"), nullable=True
    )
    archivo_sql: Mapped[str] = mapped_column(String(120), nullable=False)
    tamano_kb: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    estado: Mapped[str] = mapped_column(String(20), nullable=False)
    ejecutado_en: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
