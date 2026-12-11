"""S4 · E4 · Lectura de BigQuery (qedge.telemetry de QEdge): temperatura y humedad del sensor y latidos del KNOT.

Solo lectura, con consultas fijas y parametrizadas. Credenciales por ADC (gcloud auth application-default login) y
proyecto en GCP_PROJECT_ID (infra/.env). Si no hay acceso, las funciones levantan BQError y quien las llama muestra
"sin datos" y sigue.

Forma de los mensajes (los manda el KNOT por MQTT y el bridge los guarda en la columna payload, como texto JSON):
  latido: {"device_id":"knot-01","type":"heartbeat","payload":{"status":"online","hb_s":60,...}}
  sensor: {"device_id":"knot-01","type":"data","payload":{"sub_device":"sim-th01","samples":[{"ts","temp","hum"}]}}
  Los ts de las muestras son hora local del KNOT (America/Montevideo), sin zona.
"""
from __future__ import annotations

from datetime import datetime

from agents.db import ENV_FILE, leer_env

TABLA = "qedge.telemetry"
KNOT = "knot-01"
SENSOR = "sim-th01"


class BQError(Exception):
    """Sin acceso a BigQuery o consulta fallida (mensaje en español)."""


def _cliente():
    env = leer_env(ENV_FILE) if ENV_FILE.exists() else {}
    proyecto = env.get("GCP_PROJECT_ID")
    if not proyecto:
        raise BQError("falta GCP_PROJECT_ID en infra/.env")
    try:
        from google.cloud import bigquery
        return bigquery.Client(project=proyecto), f"`{proyecto}.{TABLA}`"
    except Exception as e:  # noqa: BLE001  (sin credenciales ADC, sin librería, etc.)
        raise BQError(f"sin acceso a BigQuery ({e.__class__.__name__})") from None


def _consultar(sql: str, params: dict, timeout: float = 60) -> list[dict]:
    from google.cloud import bigquery
    client, tabla = _cliente()
    tipos = {datetime: "TIMESTAMP", str: "STRING"}
    cfg = bigquery.QueryJobConfig(query_parameters=[
        bigquery.ScalarQueryParameter(k, tipos[type(v)] if type(v) in tipos else "STRING", v)
        for k, v in params.items()])
    try:
        return [dict(r) for r in client.query(sql.replace("{tabla}", tabla), job_config=cfg).result(timeout=timeout)]
    except Exception as e:  # noqa: BLE001
        raise BQError(f"la consulta a BigQuery falló ({e.__class__.__name__})") from None


SQL_SENSOR = """
WITH m AS (
  SELECT SAFE.PARSE_DATETIME('%Y-%m-%dT%H:%M:%S', JSON_VALUE(s, '$.ts')) AS ts,
         SAFE_CAST(JSON_VALUE(s, '$.temp') AS FLOAT64) AS temp,
         SAFE_CAST(JSON_VALUE(s, '$.hum') AS FLOAT64) AS hum
  FROM {tabla}, UNNEST(JSON_QUERY_ARRAY(payload, '$.payload.samples')) AS s
  WHERE type = 'data' AND JSON_VALUE(payload, '$.payload.sub_device') = @sensor
    AND publish_time >= TIMESTAMP_SUB(@desde, INTERVAL 15 MINUTE)
    AND publish_time <  TIMESTAMP_ADD(@hasta, INTERVAL 15 MINUTE))
SELECT count(*) AS muestras,
       min(temp) AS temp_min, max(temp) AS temp_max, round(avg(temp), 1) AS temp_prom,
       min(hum) AS hum_min, max(hum) AS hum_max, round(avg(hum), 1) AS hum_prom
FROM m WHERE ts >= DATETIME(@desde, 'America/Montevideo') AND ts < DATETIME(@hasta, 'America/Montevideo')"""

SQL_LATIDOS = """
SELECT publish_time AS ts, JSON_VALUE(payload, '$.payload.status') AS status,
       SAFE_CAST(JSON_VALUE(payload, '$.payload.hb_s') AS FLOAT64) AS hb_s
FROM {tabla}
WHERE type = 'heartbeat' AND device_id = @equipo AND publish_time >= @desde AND publish_time < @hasta
ORDER BY publish_time"""


def sensor(desde: datetime, hasta: datetime, sub_device: str = SENSOR) -> dict:
    """Mínimo, máximo y promedio de temperatura y humedad del sensor en el período (SQL en BigQuery)."""
    filas = _consultar(SQL_SENSOR, {"sensor": sub_device, "desde": desde, "hasta": hasta})
    r = filas[0] if filas else {"muestras": 0}
    return {"sensor": sub_device, **r, "sin_datos": not r.get("muestras")}


def latidos(desde: datetime, hasta: datetime, equipo: str = KNOT) -> list[dict]:
    """Latidos del equipo en el período: [{ts, status, hb_s}] (hb_s viene en cada latido)."""
    return _consultar(SQL_LATIDOS, {"equipo": equipo, "desde": desde, "hasta": hasta})
