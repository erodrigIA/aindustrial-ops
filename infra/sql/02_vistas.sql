-- S3 · Vistas de % NOK. Idempotente (CREATE OR REPLACE).
-- pct_nok = nok / (ok + nok) * 100: las vacías (EMPTY) no cuentan, igual que Analytics › Data Producto
-- de QEdge. Null si en el grupo no hubo ninguna OK ni NOK.

-- Por hora, nodo y lote. hora = inicio de la hora en America/Montevideo (hora local, sin zona).
CREATE OR REPLACE VIEW inspeccion.v_nok_por_hora AS
SELECT date_trunc('hour', ts AT TIME ZONE 'America/Montevideo')        AS hora,
       node_id,
       lot,
       count(*)                                                        AS piezas,
       count(*) FILTER (WHERE status = 'OK')                           AS ok,
       count(*) FILTER (WHERE status = 'NOK')                          AS nok,
       count(*) FILTER (WHERE status = 'EMPTY')                        AS vacias,
       round(100.0 * count(*) FILTER (WHERE status = 'NOK')
             / nullif(count(*) FILTER (WHERE status IN ('OK', 'NOK')), 0), 1) AS pct_nok
FROM inspeccion.piezas
GROUP BY 1, 2, 3;

-- Por nodo y lote, con la primera y la última pieza (hora local de Montevideo).
CREATE OR REPLACE VIEW inspeccion.v_nok_por_lote AS
SELECT node_id,
       lot,
       min(ts) AT TIME ZONE 'America/Montevideo'                       AS desde,
       max(ts) AT TIME ZONE 'America/Montevideo'                       AS hasta,
       count(*)                                                        AS piezas,
       count(*) FILTER (WHERE status = 'OK')                           AS ok,
       count(*) FILTER (WHERE status = 'NOK')                          AS nok,
       count(*) FILTER (WHERE status = 'EMPTY')                        AS vacias,
       round(100.0 * count(*) FILTER (WHERE status = 'NOK')
             / nullif(count(*) FILTER (WHERE status IN ('OK', 'NOK')), 0), 1) AS pct_nok
FROM inspeccion.piezas
GROUP BY 1, 2;
