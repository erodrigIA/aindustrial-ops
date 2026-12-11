-- S4 · E4 · T12 · Informes de inspección generados por tools/informe.py. Idempotente.
-- Tabla nueva: no toca las tablas de S3 (piezas, latidos, resumen_hora, alertas).
-- Base existente (ver infra/README.md):
--   docker compose exec -T postgres psql -U aiops -d aiops -v ON_ERROR_STOP=1 -f /docker-entrypoint-initdb.d/05_informes.sql

CREATE TABLE IF NOT EXISTS inspeccion.informes (
    id         bigserial PRIMARY KEY,
    creado     timestamptz NOT NULL DEFAULT now(),
    lote       text,                         -- null si el informe es de un período
    desde      timestamptz NOT NULL,
    hasta      timestamptz NOT NULL,
    resumen    jsonb       NOT NULL,         -- los campos de la tabla Resumen (% NOK, umbral, alertas, caídas, ...)
    texto_md   text        NOT NULL,         -- el informe completo en Markdown
    ruta_pdf   text,                         -- data/informes/... (fuera de git)
    idioma     text        NOT NULL DEFAULT 'es',
    modelo     text,
    costo_usd  numeric(10, 6)
);
CREATE INDEX IF NOT EXISTS informes_lote_idx ON inspeccion.informes (lote, creado);

-- El usuario de solo lectura (04_lectura.sql) puede leerlos.
DO $$ BEGIN
  IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'aiops_lectura') THEN
    GRANT SELECT ON inspeccion.informes TO aiops_lectura;
  END IF;
END $$;
