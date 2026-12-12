-- S5 · E1 · T02 · Acciones propuestas por el agente y decididas por una persona. Idempotente.
-- Tabla nueva: no toca las tablas de S3 (piezas, latidos, resumen_hora, alertas) ni la de S4 (informes).
-- Base existente (ver infra/README.md):
--   docker compose exec -T postgres psql -U aiops -d aiops -v ON_ERROR_STOP=1 -f /docker-entrypoint-initdb.d/06_acciones.sql

CREATE TABLE IF NOT EXISTS inspeccion.acciones (
    id              bigserial PRIMARY KEY,
    creada          timestamptz NOT NULL DEFAULT now(),
    alerta_id       bigint REFERENCES inspeccion.alertas (id),  -- null si se propuso por lote
    lote            text,
    version_manual  text        NOT NULL,     -- versión del manual de referencia usada (aaaammdd_hhmmss)
    propuesta       jsonb       NOT NULL,     -- agente 1: id de acción, motivo, números, citas
    revision        jsonb,                    -- agente 2: veredicto (de acuerdo | objeta) y motivo
    estado          text        NOT NULL DEFAULT 'pendiente'
                    CHECK (estado IN ('pendiente', 'aprobada', 'rechazada')),
    decidido_por    text,
    decidido_en     timestamptz,
    comentario      text,
    modelo          text,
    costo_usd       numeric(10, 6)
);

-- Una sola propuesta por alerta (las propuestas por lote, sin alerta, no tienen límite).
CREATE UNIQUE INDEX IF NOT EXISTS acciones_alerta_uq ON inspeccion.acciones (alerta_id) WHERE alerta_id IS NOT NULL;
CREATE INDEX IF NOT EXISTS acciones_estado_idx ON inspeccion.acciones (estado, creada);

-- El usuario de solo lectura (04_lectura.sql) puede leerlas, no escribirlas.
DO $$ BEGIN
  IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'aiops_lectura') THEN
    GRANT SELECT ON inspeccion.acciones TO aiops_lectura;
  END IF;
END $$;
