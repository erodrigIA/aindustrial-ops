"""S3 · Prueba de E3: MQTT -> n8n (W1, W2) -> PostgreSQL.

Publica piezas de prueba con node_id "prueba-s3" y verifica en PostgreSQL que n8n las cargó sin duplicados:
  - planta/linea1/inspeccion:      P1, P1 repetida y P2      -> 2 filas
  - planta/linea1/inspeccion/lote: un lote con L1 y L2       -> 2 filas
  Total esperado: 4. Al final borra las filas de prueba-s3 (también si falla).
Si la API del nodo está corriendo (http://localhost:8000), verifica además que llegan latidos nuevos de pc-01.

Uso (con infra levantada y W1/W2 activos):  .venv\\Scripts\\python tools\\s3_check.py
Sale con 0 si pasa y 1 si falla. Sin dependencias nuevas: paho-mqtt y "docker compose exec psql".
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import time
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

import paho.mqtt.client as mqtt

ROOT = Path(__file__).resolve().parents[1]
COMPOSE = ROOT / "infra" / "docker-compose.yml"
ENV_FILE = ROOT / "infra" / ".env"

MQTT_HOST = os.environ.get("MQTT_HOST", "localhost")
MQTT_PORT = int(os.environ.get("MQTT_PORT", "1883"))
API_URL = os.environ.get("API_URL", "http://localhost:8000")
T_PIEZA = "planta/linea1/inspeccion"
T_LOTE = "planta/linea1/inspeccion/lote"
NODO = "prueba-s3"
NODO_REAL = "pc-01"
ESPERADAS = 4
ESPERA_PIEZAS_S = 20
ESPERA_LATIDO_S = 30


def env_value(key: str, default: str) -> str:
    if ENV_FILE.exists():
        for line in ENV_FILE.read_text(encoding="utf-8").splitlines():
            if line.startswith(f"{key}="):
                return line.split("=", 1)[1].strip()
    return default


def docker_exe() -> str:
    exe = shutil.which("docker")
    if exe:
        return exe
    desktop = Path(os.environ.get("LOCALAPPDATA", "")) / "Programs/DockerDesktop/resources/bin/docker.exe"
    if desktop.exists():
        return str(desktop)
    sys.exit("FALLA: no encuentro docker (ni en el PATH ni en Docker Desktop)")


DOCKER = docker_exe()
PG_USER = env_value("POSTGRES_USER", "aiops")
PG_DB = env_value("POSTGRES_DB", "aiops")


def psql(sql: str) -> str:
    cmd = [DOCKER, "compose", "-f", str(COMPOSE), "exec", "-T", "postgres",
           "psql", "-U", PG_USER, "-d", PG_DB, "-v", "ON_ERROR_STOP=1", "-tAc", sql]
    r = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8")
    if r.returncode != 0:
        raise RuntimeError(f"psql falló: {r.stderr.strip()}")
    return r.stdout.strip()


def contar() -> int:
    return int(psql(f"SELECT count(*) FROM inspeccion.piezas WHERE node_id = '{NODO}'"))


def iso(t: datetime) -> str:
    return t.isoformat(timespec="milliseconds")


def pieza(piece_id: str, ts: datetime, status: str, **extra) -> dict:
    return {"node_id": NODO, "ts": iso(ts), "piece_id": piece_id, "lot": "L-PRUEBA-S3",
            "session_id": "s3-check", "source": "replay", "status": status,
            "n_screws": 4, "n_nok": 1 if status == "NOK" else 0,
            "timing_ms": {"total": 100.0}, "backend": "prueba", **extra}


def publicar(mensajes: list[tuple[str, dict]]) -> None:
    c = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id=f"s3-check-{os.getpid()}")
    c.connect(MQTT_HOST, MQTT_PORT, keepalive=30)
    c.loop_start()
    try:
        for topic, msg in mensajes:
            info = c.publish(topic, json.dumps(msg), qos=1)
            info.wait_for_publish(timeout=5)
            if not info.is_published():
                raise RuntimeError(f"no se pudo publicar en {topic}")
    finally:
        c.loop_stop()
        c.disconnect()


def api_corriendo() -> bool:
    try:
        with urllib.request.urlopen(f"{API_URL}/health", timeout=3):
            return True
    except Exception:  # noqa: BLE001  cualquier error = no está
        return False


def probar_piezas() -> bool:
    previas = contar()
    if previas:
        print(f"  (había {previas} filas viejas de {NODO}: las borro antes de empezar)")
        psql(f"DELETE FROM inspeccion.piezas WHERE node_id = '{NODO}'")

    t0 = datetime.now(timezone.utc)
    p1 = pieza("P1", t0, "OK")
    mensajes = [
        (T_PIEZA, p1),
        (T_PIEZA, p1),                                              # repetida (qos 1 puede repetir)
        (T_PIEZA, pieza("P2", t0 + timedelta(seconds=1), "NOK")),
        (T_LOTE, {"node_id": NODO, "ts": iso(t0 + timedelta(seconds=3)), "n": 2, "piezas": [
            {**pieza("L1", t0 + timedelta(seconds=2), "OK"), "record_id": 1001},
            {**pieza("L2", t0 + timedelta(seconds=2, milliseconds=500), "EMPTY"), "record_id": 1002},
        ]}),
    ]
    publicar(mensajes)
    print(f"  publicados: 3 en {T_PIEZA} (P1, P1 repetida, P2) y 1 lote con 2 piezas en {T_LOTE}")

    fin = time.monotonic() + ESPERA_PIEZAS_S
    n = 0
    while time.monotonic() < fin:
        n = contar()
        if n >= ESPERADAS:
            break
        time.sleep(1)
    time.sleep(2)  # margen: si la repetida entrara, aparecería ahora
    n = contar()

    filas = psql(f"SELECT piece_id || ' ' || status || ' record_id=' || coalesce(record_id::text, '-') "
                 f"FROM inspeccion.piezas WHERE node_id = '{NODO}' ORDER BY ts")
    for f in filas.splitlines():
        print(f"    {f}")
    ok = n == ESPERADAS
    print(f"  {'OK' if ok else 'FALLA'}: {n} filas de {NODO} (esperadas {ESPERADAS})")
    return ok


def probar_latidos() -> bool:
    if not api_corriendo():
        print(f"  AVISO: la API no responde en {API_URL}; no verifico latidos de {NODO_REAL}")
        return True
    desde = psql("SELECT now()")
    fin = time.monotonic() + ESPERA_LATIDO_S
    while time.monotonic() < fin:
        n = int(psql(f"SELECT count(*) FROM inspeccion.latidos "
                     f"WHERE node_id = '{NODO_REAL}' AND recibido_en > '{desde}'"))
        if n:
            print(f"  OK: {n} latido(s) nuevo(s) de {NODO_REAL}")
            return True
        time.sleep(2)
    print(f"  FALLA: la API corre pero no llegó ningún latido de {NODO_REAL} en {ESPERA_LATIDO_S} s")
    return False


def main() -> int:
    print(f"S3 check · MQTT {MQTT_HOST}:{MQTT_PORT} -> n8n -> PostgreSQL")
    resultado = True
    try:
        print("Piezas (W1):")
        resultado &= probar_piezas()
        print("Latidos (W2):")
        resultado &= probar_latidos()
    except Exception as e:  # noqa: BLE001
        print(f"  FALLA: {e}")
        resultado = False
    finally:
        try:
            borradas = psql(f"WITH d AS (DELETE FROM inspeccion.piezas WHERE node_id = '{NODO}' RETURNING 1) "
                            "SELECT count(*) FROM d")
            print(f"Limpieza: {borradas} filas de {NODO} borradas")
        except Exception as e:  # noqa: BLE001
            print(f"Limpieza: FALLA ({e})")
            resultado = False
    print("RESULTADO:", "PASA" if resultado else "FALLA")
    return 0 if resultado else 1


if __name__ == "__main__":
    sys.exit(main())
