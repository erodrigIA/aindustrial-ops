-- S3 · Resumen por hora y alerta de % NOK, como los usa n8n (W3, cada hora en el minuto 5). Referencia.
--
-- Va como PREPARE (igual que insert_pieza.sql) porque infra/sql se monta en /docker-entrypoint-initdb.d:
-- al crear el volumen solo se preparan, no calculan nada. En n8n se usan los SQL de adentro.
-- Probar a mano en psql:  \i /docker-entrypoint-initdb.d/resumen_hora.sql
--                          EXECUTE resumen_hora;  EXECUTE alerta_nok(20, 10);
--
-- Horas en America/Montevideo, igual que las vistas. pct_nok = nok / (ok + nok) * 100: las vacías no cuentan.

-- T12 · Recalcula las 2 últimas horas cerradas (por si llegan piezas tarde) y hace UPSERT.
PREPARE resumen_hora AS
INSERT INTO inspeccion.resumen_hora AS r (hora, node_id, lot, piezas, ok, nok, vacias, pct_nok)
SELECT date_trunc('hour', ts, 'America/Montevideo')                       AS hora,
       node_id,
       coalesce(lot, '')                                                  AS lot,
       count(*)                                                           AS piezas,
       count(*) FILTER (WHERE status = 'OK')                              AS ok,
       count(*) FILTER (WHERE status = 'NOK')                             AS nok,
       count(*) FILTER (WHERE status = 'EMPTY')                           AS vacias,
       round(100.0 * count(*) FILTER (WHERE status = 'NOK')
             / nullif(count(*) FILTER (WHERE status IN ('OK', 'NOK')), 0), 1) AS pct_nok
FROM inspeccion.piezas
WHERE ts >= date_trunc('hour', now(), 'America/Montevideo') - interval '2 hours'
  AND ts <  date_trunc('hour', now(), 'America/Montevideo')
GROUP BY 1, 2, 3
ON CONFLICT (hora, node_id, lot) DO UPDATE
   SET piezas = EXCLUDED.piezas, ok = EXCLUDED.ok, nok = EXCLUDED.nok,
       vacias = EXCLUDED.vacias, pct_nok = EXCLUDED.pct_nok;

-- T13 · Alerta para la última hora cerrada. $1 = NOK_ALERTA_PCT, $2 = NOK_ALERTA_MIN (de infra/.env).
-- Una sola alerta por nodo, lote y hora: correr W3 de nuevo no la repite.
PREPARE alerta_nok(numeric, integer) AS
INSERT INTO inspeccion.alertas (node_id, lot, hora, piezas, pct_nok, umbral_pct)
SELECT node_id, lot, hora, piezas, pct_nok, $1
FROM inspeccion.resumen_hora
WHERE hora = date_trunc('hour', now(), 'America/Montevideo') - interval '1 hour'
  AND ok + nok >= $2
  AND pct_nok > $1
ON CONFLICT ON CONSTRAINT alertas_unica DO NOTHING;
