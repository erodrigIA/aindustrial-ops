"""S3 · Pruebas de E3 y E4: MQTT -> n8n (W1, W2, W3) -> PostgreSQL.

Sin opciones (E3): publica piezas de prueba con node_id "prueba-s3" y verifica que n8n las cargó sin duplicados:
  - planta/linea1/inspeccion:      P1, P1 repetida y P2      -> 2 filas
  - planta/linea1/inspeccion/lote: un lote con L1 y L2       -> 2 filas
  Total esperado: 4. Si la API del nodo está corriendo (http://localhost:8000), verifica además que llegan
  latidos nuevos de pc-01.

--resumen (E4): inserta directo en piezas 13 piezas de prueba-s3 en la hora anterior (8 OK, 4 NOK, 1 EMPTY),
  corre W3 con "n8n execute" y verifica resumen_hora (13 | 8 | 4 | 1 | 33.3) y que hay 1 alerta, también
  después de correr W3 otra vez.

--comparar DESDE HASTA (E5): cuenta las piezas de pc-01 por status en data/node.db (solo lectura) y en
  inspeccion.piezas para [DESDE, HASTA). Tienen que coincidir; si no, lista las que faltan. Muestra además
  v_nok_por_lote de los lotes del período. Fechas ISO; sin zona = hora local (ej. 2026-12-09T14:20:03).

Al final borra todo lo de prueba-s3 (también si falla). --comparar no borra nada de pc-01.
Uso (con infra levantada y los workflows activos):
  .venv\\Scripts\\python tools\\s3_check.py [--resumen | --comparar DESDE HASTA]
Sale con 0 si pasa y 1 si falla. Sin dependencias nuevas: paho-mqtt, sqlite3 y "docker compose exec".
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import sqlite3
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
W3_ID = "s3W3resumen00001"
# En el contenedor ya corre n8n con su task broker en 5679: "n8n execute" necesita otro puerto.
W3_BROKER_PORT = "5690"
RESUMEN_ESPERADO = "13|8|4|1|33.3"   # piezas | ok | nok | vacias | pct_nok
NODE_DB = ROOT / "data" / "node.db"
STATUS = ("OK", "NOK", "EMPTY")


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


def correr_w3() -> None:
    cmd = [DOCKER, "compose", "-f", str(COMPOSE), "exec", "-T", "-e", f"N8N_RUNNERS_BROKER_PORT={W3_BROKER_PORT}",
           "n8n", "n8n", "execute", f"--id={W3_ID}"]
    t = time.monotonic()
    r = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
    if r.returncode != 0 or '"status": "success"' not in r.stdout:
        ultimas = "\n".join((r.stdout + r.stderr).strip().splitlines()[-5:])
        raise RuntimeError(f"W3 no terminó bien (código {r.returncode}):\n{ultimas}")
    print(f"  W3 ejecutado ({time.monotonic() - t:.0f} s)")


def contar_alertas() -> int:
    return int(psql(f"SELECT count(*) FROM inspeccion.alertas WHERE node_id = '{NODO}'"))


def probar_resumen() -> bool:
    # Si falta menos de un minuto para cambiar de hora, espero: la "hora anterior" cambiaría en medio de la prueba.
    ahora = datetime.now()
    if ahora.minute == 59:
        espera = 65 - ahora.second
        print(f"  (son las {ahora:%H:%M}: espero {espera} s a que cambie la hora)")
        time.sleep(espera)
    borrar_todo()

    hora = psql("SELECT date_trunc('hour', now(), 'America/Montevideo') - interval '1 hour'")
    psql(f"""INSERT INTO inspeccion.piezas (node_id, ts, piece_id, lot, session_id, source, status, evento)
             SELECT '{NODO}', '{hora}'::timestamptz + i * interval '4 minutes', 'R' || i, 'L-PRUEBA-S3',
                    's3-check', 'replay',
                    CASE WHEN i <= 8 THEN 'OK' WHEN i <= 12 THEN 'NOK' ELSE 'EMPTY' END, '{{}}'::jsonb
             FROM generate_series(1, 13) AS i""")
    print(f"  insertadas 13 piezas en la hora {hora}: 8 OK, 4 NOK, 1 EMPTY")

    correr_w3()
    resumen = psql(f"SELECT piezas || '|' || ok || '|' || nok || '|' || vacias || '|' || pct_nok "
                   f"FROM inspeccion.resumen_hora WHERE node_id = '{NODO}'")
    ok_resumen = resumen == RESUMEN_ESPERADO
    print(f"  {'OK' if ok_resumen else 'FALLA'}: resumen_hora = {resumen or '(vacío)'} "
          f"(esperado {RESUMEN_ESPERADO}: piezas|ok|nok|vacias|pct_nok)")

    alerta = psql(f"SELECT pct_nok || ' % > umbral ' || umbral_pct || ' %, ' || piezas || ' piezas' "
                  f"FROM inspeccion.alertas WHERE node_id = '{NODO}'")
    n1 = contar_alertas()
    print(f"  {'OK' if n1 == 1 else 'FALLA'}: {n1} alerta(s) {('(' + alerta + ')') if alerta else ''}")

    correr_w3()
    n2 = contar_alertas()
    print(f"  {'OK' if n2 == 1 else 'FALLA'}: después de correr W3 otra vez sigue habiendo {n2} alerta(s)")
    return ok_resumen and n1 == 1 and n2 == 1


def fecha(texto: str) -> datetime:
    """ISO a datetime con zona; sin zona = hora local del PC."""
    t = datetime.fromisoformat(texto)
    return t if t.tzinfo else t.astimezone()


def clave(piece_id: str | None, ts: datetime) -> tuple[str, int]:
    """Identifica una pieza en las dos bases: piece_id + ts en milisegundos."""
    return (piece_id or "", round(ts.timestamp() * 1000))


def probar_comparar(desde: datetime, hasta: datetime) -> bool:
    print(f"  período: {desde.isoformat()} -> {hasta.isoformat()}")

    # node.db: solo lectura. No tiene node_id: todas las piezas son del nodo (pc-01).
    db = sqlite3.connect(f"file:{NODE_DB.as_posix()}?mode=ro", uri=True)
    try:
        filas = db.execute("SELECT piece_id, ts, status, mqtt_status, json FROM pieces").fetchall()
    finally:
        db.close()
    nodo = {}
    for piece_id, ts, status, mqtt_status, evento in filas:
        t = fecha(ts)
        if desde <= t < hasta:
            lot = (json.loads(evento) or {}).get("lot")
            nodo[clave(piece_id, t)] = (piece_id, ts, status, mqtt_status, lot)

    salida = psql(f"""SELECT coalesce(piece_id, '') || '|' || round(extract(epoch FROM ts) * 1000)::bigint
                             || '|' || status
                      FROM inspeccion.piezas
                      WHERE node_id = '{NODO_REAL}' AND ts >= '{desde.isoformat()}' AND ts < '{hasta.isoformat()}'""")
    pg = {}
    for linea in salida.splitlines():
        piece_id, ms, status = linea.rsplit("|", 2)
        pg[(piece_id, int(ms))] = status

    c_nodo = {s: sum(1 for v in nodo.values() if v[2] == s) for s in STATUS}
    c_pg = {s: sum(1 for v in pg.values() if v == s) for s in STATUS}
    print(f"  {'':10} {'OK':>5} {'NOK':>5} {'EMPTY':>6} {'total':>6}")
    print(f"  {'node.db':10} {c_nodo['OK']:>5} {c_nodo['NOK']:>5} {c_nodo['EMPTY']:>6} {len(nodo):>6}")
    print(f"  {'PostgreSQL':10} {c_pg['OK']:>5} {c_pg['NOK']:>5} {c_pg['EMPTY']:>6} {len(pg):>6}")
    envio = {}
    for v in nodo.values():
        envio[v[3]] = envio.get(v[3], 0) + 1
    print(f"  mqtt_status en node.db: {envio or '-'}")

    faltan = sorted(set(nodo) - set(pg), key=lambda k: k[1])
    sobran = sorted(set(pg) - set(nodo), key=lambda k: k[1])
    if faltan:
        print(f"  faltan en PostgreSQL: {len(faltan)}")
        for k in faltan[:40]:
            piece_id, ts, status, mqtt_status, _ = nodo[k]
            print(f"    {piece_id or '(sin id)'}  {ts}  {status}  mqtt={mqtt_status}")
        if len(faltan) > 40:
            print(f"    ... y {len(faltan) - 40} más")
    if sobran:
        print(f"  en PostgreSQL pero no en node.db: {len(sobran)} (ej. {sobran[:3]})")

    lotes = sorted({v[4] for v in nodo.values() if v[4]})
    if lotes:
        lista = ", ".join(f"'{lot}'" for lot in lotes)
        print("  v_nok_por_lote (lote completo, no solo el período):")
        for linea in psql(f"SELECT lot || ' | piezas ' || piezas || ' | ok ' || ok || ' | nok ' || nok || "
                          f"' | vacias ' || vacias || ' | % NOK ' || coalesce(pct_nok::text, '-') "
                          f"FROM inspeccion.v_nok_por_lote WHERE node_id = '{NODO_REAL}' AND lot IN ({lista}) "
                          f"ORDER BY lot").splitlines():
            print(f"    {linea}")

    ok = bool(nodo) and c_nodo == c_pg and not faltan and not sobran
    if not nodo:
        print("  FALLA: no hay piezas de node.db en ese período")
    else:
        print(f"  {'OK: coinciden' if ok else 'FALLA: no coinciden'} ({len(nodo)} en node.db, {len(pg)} en PostgreSQL)")
    return ok


def borrar_todo() -> str:
    """Borra todo lo de prueba-s3: piezas, resumen_hora y alertas. Devuelve 'piezas/resumen/alertas'."""
    cuentas = []
    for tabla in ("piezas", "resumen_hora", "alertas"):
        cuentas.append(psql(f"WITH d AS (DELETE FROM inspeccion.{tabla} WHERE node_id = '{NODO}' RETURNING 1) "
                            "SELECT count(*) FROM d"))
    return "/".join(cuentas)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    modo = ap.add_mutually_exclusive_group()
    modo.add_argument("--resumen", action="store_true", help="probar W3: resumen_hora y alerta de %% NOK (E4)")
    modo.add_argument("--comparar", nargs=2, metavar=("DESDE", "HASTA"),
                      help="comparar piezas de pc-01 en node.db y PostgreSQL (E5)")
    args = ap.parse_args()

    print(f"S3 check · MQTT {MQTT_HOST}:{MQTT_PORT} -> n8n -> PostgreSQL")
    resultado = True
    try:
        if args.comparar:
            print("Comparar node.db con PostgreSQL:")
            resultado &= probar_comparar(fecha(args.comparar[0]), fecha(args.comparar[1]))
        elif args.resumen:
            print("Resumen y alerta (W3):")
            resultado &= probar_resumen()
        else:
            print("Piezas (W1):")
            resultado &= probar_piezas()
            print("Latidos (W2):")
            resultado &= probar_latidos()
    except Exception as e:  # noqa: BLE001
        print(f"  FALLA: {e}")
        resultado = False
    finally:
        try:
            print(f"Limpieza: borradas de {NODO} (piezas/resumen_hora/alertas): {borrar_todo()}")
        except Exception as e:  # noqa: BLE001
            print(f"Limpieza: FALLA ({e})")
            resultado = False
    print("RESULTADO:", "PASA" if resultado else "FALLA")
    return 0 if resultado else 1


if __name__ == "__main__":
    sys.exit(main())
