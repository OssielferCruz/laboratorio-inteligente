-- ============================================================================
-- Anexo C: Esquema SQL de inicializacion en PostgreSQL 16
-- Sistema Inteligente de Monitoreo del Laboratorio de Cibernetica Electronica (ULSA)
-- ============================================================================

CREATE TABLE IF NOT EXISTS zonas_puestos (
    id VARCHAR(20) PRIMARY KEY,
    nombre VARCHAR(80) NOT NULL,
    tipo_zona VARCHAR(30) NOT NULL,
    descripcion TEXT,
    coords_3d_json JSONB NOT NULL,
    activo BOOLEAN NOT NULL DEFAULT TRUE
);

CREATE TABLE IF NOT EXISTS lecturas_laboratorio (
    id BIGSERIAL PRIMARY KEY,
    puesto_id VARCHAR(20) NOT NULL REFERENCES zonas_puestos(id),
    variable VARCHAR(25) NOT NULL CHECK (variable IN ('temperatura','humedad','ocupacion','consumo_w')),
    valor NUMERIC(10,2),
    unidad VARCHAR(10) NOT NULL,
    marca_tiempo TIMESTAMPTZ NOT NULL,
    es_anomalia BOOLEAN NOT NULL DEFAULT FALSE,
    motivo_anomalia VARCHAR(120)
);

CREATE INDEX IF NOT EXISTS idx_lecturas_tiempo
    ON lecturas_laboratorio (puesto_id, variable, marca_tiempo DESC);

CREATE TABLE IF NOT EXISTS alertas (
    id BIGSERIAL PRIMARY KEY,
    puesto_id VARCHAR(20) NOT NULL REFERENCES zonas_puestos(id),
    lectura_id BIGINT REFERENCES lecturas_laboratorio(id),
    variable VARCHAR(25) NOT NULL,
    valor_detectado NUMERIC(10,2) NOT NULL,
    umbral_ref VARCHAR(50) NOT NULL,
    severidad VARCHAR(15) NOT NULL CHECK (severidad IN ('media','alta')),
    estado VARCHAR(20) NOT NULL DEFAULT 'activa' CHECK (estado IN ('activa','atendida')),
    creada_en TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_alertas_estado_fecha
    ON alertas (estado, creada_en DESC);

CREATE TABLE IF NOT EXISTS telemetria_equipos (
    id BIGSERIAL PRIMARY KEY,
    zona_id VARCHAR(20) NOT NULL REFERENCES zonas_puestos(id),
    equipo_id VARCHAR(20) NOT NULL,
    estado_energia VARCHAR(15) NOT NULL CHECK (estado_energia IN ('encendida','apagada')),
    cpu_pct NUMERIC(5,2) NOT NULL DEFAULT 0,
    ram_pct NUMERIC(5,2) NOT NULL DEFAULT 0,
    uptime_horas NUMERIC(8,2) NOT NULL DEFAULT 0,
    origen VARCHAR(15) NOT NULL CHECK (origen IN ('real','simulado')),
    marca_tiempo TIMESTAMPTZ NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_telemetria_equipo_tiempo
    ON telemetria_equipos (zona_id, equipo_id, marca_tiempo DESC);

CREATE TABLE IF NOT EXISTS usuarios (
    id SERIAL PRIMARY KEY,
    username VARCHAR(40) UNIQUE NOT NULL,
    password_hash VARCHAR(255) NOT NULL,
    rol VARCHAR(20) NOT NULL CHECK (rol IN ('admin','mantenimiento')),
    activo BOOLEAN NOT NULL DEFAULT TRUE,
    creado_en TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS bitacora_respaldos (
    id SERIAL PRIMARY KEY,
    usuario_id INT REFERENCES usuarios(id),
    archivo_sql VARCHAR(120) NOT NULL,
    tamano_kb INTEGER NOT NULL DEFAULT 0,
    estado VARCHAR(20) NOT NULL CHECK (estado IN ('exitoso','fallido')),
    ejecutado_en TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
