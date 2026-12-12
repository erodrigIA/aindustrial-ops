-- S5 · E4 · T08 · Cuándo se publicó por MQTT (planta/linea1/acciones) una acción aprobada. Idempotente.
-- null = todavía no publicada (sin broker o sin PUBACK): `tools/acciones.py publicar` la reintenta.
-- Base existente (ver infra/README.md):
--   docker compose exec -T postgres psql -U aiops -d aiops -v ON_ERROR_STOP=1 -f /docker-entrypoint-initdb.d/07_acciones_mqtt.sql

ALTER TABLE inspeccion.acciones ADD COLUMN IF NOT EXISTS publicado_en timestamptz;
