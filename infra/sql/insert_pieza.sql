-- S3 · INSERT de una pieza, como lo usa n8n (W1). Referencia.
--
-- $1 = el JSON de la pieza (el mensaje de planta/linea1/inspeccion, o un elemento de "piezas" del lote).
-- Si la pieza ya está (MQTT qos 1 repetido), ON CONFLICT DO NOTHING la descarta sin error.
--
-- Va como PREPARE porque infra/sql se monta en /docker-entrypoint-initdb.d: al crear el volumen solo se
-- prepara (no inserta nada) y la sentencia se descarta al cerrar la sesión. En n8n (nodo Postgres,
-- "Execute Query") se usa el INSERT de adentro, con el JSON como parámetro de consulta $1.
-- Probar a mano en psql:  \i /docker-entrypoint-initdb.d/insert_pieza.sql
--                          EXECUTE insert_pieza('{"node_id":"pc-01","ts":"...","status":"OK"}');

PREPARE insert_pieza(jsonb) AS
INSERT INTO inspeccion.piezas
    (node_id, ts, piece_id, record_id, lot, session_id, source,
     status, n_screws, n_nok, total_ms, backend, evento)
SELECT e->>'node_id',
       (e->>'ts')::timestamptz,
       e->>'piece_id',
       (e->>'record_id')::bigint,
       e->>'lot',
       e->>'session_id',
       e->>'source',
       e->>'status',
       (e->>'n_screws')::integer,
       (e->>'n_nok')::integer,
       (e->'timing_ms'->>'total')::numeric,
       e->>'backend',
       e
FROM (SELECT $1 AS e) AS m
ON CONFLICT ON CONSTRAINT piezas_sin_duplicados DO NOTHING;
