-- S3 · Datos de inspección en el schema "inspeccion" (n8n usa "public").
-- Idempotente: se puede correr de nuevo sobre una base que ya lo tiene.
-- Corre solo al crear el volumen (/docker-entrypoint-initdb.d); para una base existente ver infra/README.md.
--
-- Campos del evento: api/main.py (inspect_and_record, _record) y api/mqtt.py (_send_batch).
--   planta/linea1/inspeccion       una pieza por mensaje (sin record_id)
--   planta/linea1/inspeccion/lote  {node_id, ts, n, piezas: [pieza + record_id]}
--   planta/linea1/nodos/+/estado   latido {node_id, status, ts, ...}

CREATE SCHEMA IF NOT EXISTS inspeccion;

-- Una fila por pieza inspeccionada.
CREATE TABLE IF NOT EXISTS inspeccion.piezas (
    id           bigserial PRIMARY KEY,
    node_id      text        NOT NULL,
    ts           timestamptz NOT NULL,            -- hora de la inspección en el nodo
    piece_id     text,                            -- puede venir vacío (modo auto)
    record_id    bigint,                          -- id en node.db; null en modo inmediato
    lot          text,
    session_id   text,
    source       text,                            -- explorer | replay | webcam
    status       text        NOT NULL CHECK (status IN ('OK', 'NOK', 'EMPTY')),
    n_screws     integer,
    n_nok        integer,
    total_ms     numeric(10, 1),                  -- timing_ms.total
    backend      text,
    evento       jsonb       NOT NULL,            -- el mensaje completo de la pieza
    recibido_en  timestamptz NOT NULL DEFAULT now(),
    -- MQTT qos 1 puede repetir un mensaje: la misma pieza (nodo, hora, id) entra una sola vez.
    -- NULLS NOT DISTINCT: dos piezas sin piece_id con el mismo nodo y ts también cuentan como repetidas.
    CONSTRAINT piezas_sin_duplicados UNIQUE NULLS NOT DISTINCT (node_id, ts, piece_id)
);
CREATE INDEX IF NOT EXISTS piezas_ts_idx       ON inspeccion.piezas (ts);
CREATE INDEX IF NOT EXISTS piezas_node_lot_idx ON inspeccion.piezas (node_id, lot, ts);

-- Latidos del nodo (online / offline y estado).
CREATE TABLE IF NOT EXISTS inspeccion.latidos (
    id           bigserial PRIMARY KEY,
    node_id      text        NOT NULL,
    ts           timestamptz NOT NULL,
    status       text        NOT NULL,            -- online, offline
    evento       jsonb       NOT NULL,
    recibido_en  timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS latidos_node_ts_idx ON inspeccion.latidos (node_id, ts);

-- Resumen por hora (lo llena W3). hora = inicio de la hora en America/Montevideo.
-- Sin lote se guarda lot = '' (la clave primaria no admite null).
CREATE TABLE IF NOT EXISTS inspeccion.resumen_hora (
    hora     timestamptz NOT NULL,
    node_id  text        NOT NULL,
    lot      text        NOT NULL DEFAULT '',
    piezas   integer     NOT NULL,
    ok       integer     NOT NULL,
    nok      integer     NOT NULL,
    vacias   integer     NOT NULL,
    pct_nok  numeric(5, 1),                       -- nok / (ok + nok) * 100; null si no hubo OK ni NOK
    PRIMARY KEY (hora, node_id, lot)
);

-- Alertas de % NOK alto: una por nodo, lote y hora.
CREATE TABLE IF NOT EXISTS inspeccion.alertas (
    id          bigserial PRIMARY KEY,
    creada_en   timestamptz NOT NULL DEFAULT now(),
    node_id     text        NOT NULL,
    lot         text,
    hora        timestamptz NOT NULL,
    piezas      integer     NOT NULL,
    pct_nok     numeric(5, 1) NOT NULL,
    umbral_pct  numeric(5, 1) NOT NULL,
    CONSTRAINT alertas_unica UNIQUE NULLS NOT DISTINCT (node_id, lot, hora)
);
