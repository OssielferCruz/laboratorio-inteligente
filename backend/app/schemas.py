from datetime import datetime
from typing import Any, Literal, Optional
from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


UNIDAD_POR_VARIABLE: dict[str, str] = {
    "temperatura": "C",
    "humedad": "%",
    "ocupacion": "personas",
    "consumo_w": "W",
}


class LoginRequest(BaseModel):
    username: str = Field(..., min_length=2, max_length=40)
    password: str = Field(..., min_length=4, max_length=128)


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    rol: Literal["admin", "mantenimiento"]
    username: str
    expires_in_minutes: int


class LecturaCreate(BaseModel):
    puesto_id: str = Field(..., min_length=2, max_length=20)
    variable: Literal["temperatura", "humedad", "ocupacion", "consumo_w"]
    valor: float
    unidad: Literal["C", "%", "personas", "W"]
    marca_tiempo: datetime

    @field_validator("puesto_id")
    @classmethod
    def normalizar_puesto(cls, v: str) -> str:
        val = v.strip().upper()
        if not val:
            raise ValueError("puesto_id no puede estar vacio")
        return val

    @model_validator(mode="after")
    def validar_correspondencia_unidad(self) -> "LecturaCreate":
        esperada = UNIDAD_POR_VARIABLE.get(self.variable)
        if esperada and self.unidad != esperada:
            raise ValueError(
                f"Unidad '{self.unidad}' invalida para variable '{self.variable}'; se esperaba '{esperada}'"
            )
        return self


class LecturaResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    puesto_id: str
    variable: str
    valor: Optional[float]
    unidad: str
    marca_tiempo: datetime
    es_anomalia: bool
    motivo_anomalia: Optional[str] = None
    alerta_generada_id: Optional[int] = None


class TelemetriaEquipoCreate(BaseModel):
    zona_id: str = Field(..., min_length=2, max_length=20)
    equipo_id: str = Field(..., min_length=2, max_length=20)
    estado_energia: Literal["encendida", "apagada"]
    cpu_pct: float = Field(..., ge=0.0, le=100.0)
    ram_pct: float = Field(..., ge=0.0, le=100.0)
    uptime_horas: float = Field(..., ge=0.0)
    origen: Literal["real", "simulado"]
    marca_tiempo: datetime

    @field_validator("zona_id", "equipo_id")
    @classmethod
    def limpiar_id(cls, v: str) -> str:
        return v.strip().upper()


class TelemetriaEquipoResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    zona_id: str
    equipo_id: str
    estado_energia: str
    cpu_pct: float
    ram_pct: float
    uptime_horas: float
    origen: str
    marca_tiempo: datetime


class AlertaResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    puesto_id: str
    lectura_id: Optional[int]
    variable: str
    valor_detectado: float
    umbral_ref: str
    severidad: str
    estado: str
    creada_en: datetime


class VariableStats(BaseModel):
    ultimo_valor: Optional[float] = None
    unidad: str
    ultima_fecha: Optional[datetime] = None
    promedio: Optional[float] = None
    maximo: Optional[float] = None
    minimo: Optional[float] = None
    tendencia: Literal["subiendo", "bajando", "estable"] = "estable"
    energia_kwh_periodo: Optional[float] = None


class ZonaResumen(BaseModel):
    id: str
    nombre: str
    tipo_zona: str
    descripcion: Optional[str]
    coords_3d_json: dict[str, Any]
    en_alerta: bool
    alertas_activas: int
    variables: dict[str, VariableStats]
    pcs_encendidas: int
    pcs_total: int


class DashboardResumenResponse(BaseModel):
    generado_en: datetime
    periodo_horas: int
    total_alertas_activas: int
    energia_total_kwh: float
    zonas: list[ZonaResumen]


class RespaldoResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    usuario_id: Optional[int]
    archivo_sql: str
    tamano_kb: int
    estado: str
    ejecutado_en: datetime
