-- S4 · E4 · Usuario de solo lectura para el agente (consultar_inspeccion, estado_equipos) y el informe.
-- Idempotente. No toca las tablas de S3: solo da permiso de lectura sobre el schema inspeccion.
--
-- La clave viene de POSTGRES_LECTURA_PASSWORD (infra/.env): psql la lee con \getenv, nunca queda escrita acá.
-- Base existente (ver infra/README.md):
--   docker compose exec -T -e POSTGRES_LECTURA_PASSWORD postgres psql -U aiops -d aiops -v ON_ERROR_STOP=1 \
--          -f /docker-entrypoint-initdb.d/04_lectura.sql
-- Volumen nuevo: corre solo si el servicio postgres tiene POSTGRES_LECTURA_PASSWORD en su entorno.

\getenv clave_lectura POSTGRES_LECTURA_PASSWORD
\if :{?clave_lectura}
SELECT format('CREATE ROLE aiops_lectura LOGIN PASSWORD %L', :'clave_lectura')
WHERE NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'aiops_lectura') \gexec
SELECT format('ALTER ROLE aiops_lectura LOGIN PASSWORD %L', :'clave_lectura') \gexec

ALTER ROLE aiops_lectura SET default_transaction_read_only = on;
GRANT CONNECT ON DATABASE aiops TO aiops_lectura;
GRANT USAGE ON SCHEMA inspeccion TO aiops_lectura;
GRANT SELECT ON ALL TABLES IN SCHEMA inspeccion TO aiops_lectura;
ALTER DEFAULT PRIVILEGES FOR ROLE aiops IN SCHEMA inspeccion GRANT SELECT ON TABLES TO aiops_lectura;
\else
\echo '04_lectura.sql: sin POSTGRES_LECTURA_PASSWORD, no se crea aiops_lectura'
\endif
