"""S5 · Acciones propuestas por el agente (inspeccion.acciones).

Uso:
  .venv\\Scripts\\python tools\\acciones.py proponer                 alertas sin propuesta (hasta 5; --max N)
  .venv\\Scripts\\python tools\\acciones.py proponer --alerta ID     una alerta
  .venv\\Scripts\\python tools\\acciones.py proponer --lote X        un lote sin alerta (alerta_id null)
  .venv\\Scripts\\python tools\\acciones.py revisar [--id N [--forzar]]   pendientes sin revisión, o una fila
  .venv\\Scripts\\python tools\\acciones.py listar
  .venv\\Scripts\\python tools\\acciones.py ver ID
  .venv\\Scripts\\python tools\\acciones.py aprobar ID --por NOMBRE [--comentario "..."] [--si]
  .venv\\Scripts\\python tools\\acciones.py rechazar ID --por NOMBRE --motivo "..." [--si]
  .venv\\Scripts\\python tools\\acciones.py publicar [--id N]       reintenta las aprobadas sin publicar

Cada propuesta queda en una fila 'pendiente' y el revisor (agents/revisor.py) la revisa enseguida: su veredicto va
en el jsonb revision y su costo se suma a costo_usd. Si objeta, la fila sigue pendiente: decide una persona (E4).
Una alerta que ya tiene fila se saltea sin llamar a Claude; el índice único de alerta_id evita duplicados.

E4: solo una persona aprueba o rechaza (ningún agente llama a aprobar/rechazar, no hay aprobación automática), una
sola vez y con la fila ya revisada. Aprobar = registrar + publicar en {MQTT_PREFIX}/acciones (qos 1, no retained);
si no hay broker la decisión queda guardada y publicado_en queda null. Rechazar solo registra. Sin Claude.
Langfuse: propuesta, revisión y decisión en la sesión accion-<alerta_id> o accion-lote-<lote>.
Necesita infra levantada (PostgreSQL en localhost:5433) e infra/sql/06_acciones.sql aplicado.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from psycopg.types.json import Jsonb  # noqa: E402

from agents import db, proponer as agente, referencia, revisor, trazas  # noqa: E402
from agents.datos import DatosError  # noqa: E402
from agents.rag import RagError  # noqa: E402

MAX_POR_DEFECTO = 5
PUBACK_S = 10

SQL_SIN_PROPUESTA = """
SELECT a.id FROM inspeccion.alertas a
WHERE NOT EXISTS (SELECT 1 FROM inspeccion.acciones x WHERE x.alerta_id = a.id)
ORDER BY a.id LIMIT %s"""

SQL_YA_TIENE = "SELECT id FROM inspeccion.acciones WHERE alerta_id = %s"

SQL_GUARDAR = """
INSERT INTO inspeccion.acciones (alerta_id, lote, version_manual, propuesta, modelo, costo_usd)
VALUES (%s, %s, %s, %s, %s, %s)
ON CONFLICT (alerta_id) WHERE alerta_id IS NOT NULL DO NOTHING
RETURNING id"""


def alertas_sin_propuesta(conn, maximo: int) -> list[int]:
    return [i for (i,) in conn.execute(SQL_SIN_PROPUESTA, (maximo,)).fetchall()]


def ya_tiene(conn, alerta_id: int) -> int | None:
    fila = conn.execute(SQL_YA_TIENE, (alerta_id,)).fetchone()
    return fila[0] if fila else None


def guardar(conn, p: dict) -> int | None:
    """Fila 'pendiente' con la propuesta (todo menos los trozos). None si la alerta ya tenía fila."""
    propuesta = {k: v for k, v in p.items() if k != "trozos"}
    fila = conn.execute(SQL_GUARDAR, (p["alerta_id"], p["lote"], p["version_manual"], Jsonb(propuesta),
                                      p["modelo"], p["costo_usd"])).fetchone()
    return fila[0] if fila else None


SQL_PARA_REVISAR = """
SELECT id, propuesta, revision FROM inspeccion.acciones
WHERE estado = 'pendiente' AND revision IS NULL ORDER BY id"""

SQL_FILA = "SELECT id, propuesta, revision FROM inspeccion.acciones WHERE id = %s"

SQL_GUARDAR_REVISION = """
UPDATE inspeccion.acciones SET revision = %s, costo_usd = coalesce(costo_usd, 0) + %s WHERE id = %s"""

SQL_LISTAR = """
SELECT id, lote, propuesta->>'accion', revision->>'veredicto', revision->>'accion_sugerida', estado, costo_usd,
       publicado_en
FROM inspeccion.acciones ORDER BY id"""

COLUMNAS = ["id", "creada", "alerta_id", "lote", "version_manual", "propuesta", "revision", "estado", "decidido_por",
            "decidido_en", "comentario", "modelo", "costo_usd", "publicado_en", "alerta_hora", "alerta_piezas",
            "alerta_pct_nok", "alerta_umbral"]
SQL_COMPLETA = """
SELECT x.id, x.creada, x.alerta_id, x.lote, x.version_manual, x.propuesta, x.revision, x.estado, x.decidido_por,
       x.decidido_en, x.comentario, x.modelo, x.costo_usd, x.publicado_en,
       a.hora, a.piezas, a.pct_nok, a.umbral_pct
FROM inspeccion.acciones x LEFT JOIN inspeccion.alertas a ON a.id = x.alerta_id
WHERE x.id = %s"""

SQL_DECIDIR = """
UPDATE inspeccion.acciones SET estado = %s, decidido_por = %s, decidido_en = now(), comentario = %s
WHERE id = %s AND estado = 'pendiente' AND revision IS NOT NULL
RETURNING id"""

SQL_PUBLICADA = "UPDATE inspeccion.acciones SET publicado_en = now() WHERE id = %s AND publicado_en IS NULL"

SQL_SIN_PUBLICAR = """
SELECT id FROM inspeccion.acciones WHERE estado = 'aprobada' AND publicado_en IS NULL ORDER BY id"""


def sesion_de(alerta_id, lote) -> str:
    """Sesión de Langfuse que agrupa propuesta, revisión y decisión de una acción."""
    return f"accion-{alerta_id}" if alerta_id is not None else f"accion-lote-{lote}"


def guardar_revision(conn, fila_id: int, rev: dict) -> None:
    conn.execute(SQL_GUARDAR_REVISION, (Jsonb(rev), rev.get("costo_usd") or 0, fila_id))


def linea_revision(fila_id: int, rev: dict) -> str:
    v = rev["veredicto"] + (f" (sugerida {rev['accion_sugerida']})" if rev.get("accion_sugerida") else "")
    avisos = rev["controles"].get("avisos") or []
    return (f"#{fila_id} · revisión: {v} · llamó a Claude: {'sí' if rev['llamo_a_claude'] else 'no'} · "
            f"US$ {rev.get('costo_usd') or 0:.5f}" + (f" · avisos: {'; '.join(avisos)}" if avisos else "")
            + f"\n      {rev.get('motivo')}")


def revisar_fila(conn, fila_id: int, propuesta: dict, revisar_fn) -> bool:
    try:
        with trazas.sesion(sesion_de(propuesta.get("alerta_id"), propuesta.get("lote"))):
            rev = revisar_fn(propuesta)
    except (DatosError, RagError) as e:
        print(f"#{fila_id}: no se pudo revisar: {e}")
        return False
    guardar_revision(conn, fila_id, rev)
    print(linea_revision(fila_id, rev))
    return True


def linea(fila_id: int, p: dict) -> str:
    n = p.get("numeros") or {}
    ctl = p["controles"]
    estado = "controles ok" if ctl["ok"] else "controles: " + "; ".join(ctl["errores"])
    costo = f"US$ {p['costo_usd']:.5f}" if p.get("costo_usd") is not None else "US$ ?"
    return (f"#{fila_id} · {p['lote']} · {p['accion']} · {n.get('pct_nok')} % NOK vs {n.get('umbral_pct')} % · "
            f"{estado} · {costo}")


def cmd_proponer(args, conn, proponer_fn, revisar_fn) -> int:
    if args.lote:
        objetivos = [(None, args.lote)]
    elif args.alerta is not None:
        objetivos = [(args.alerta, None)]
    else:
        ids = alertas_sin_propuesta(conn, args.max)
        if not ids:
            print("no hay alertas sin propuesta")
            return 0
        objetivos = [(i, None) for i in ids]

    errores = 0
    for alerta_id, lote in objetivos:
        if alerta_id is not None:
            previa = ya_tiene(conn, alerta_id)
            if previa is not None:
                print(f"alerta {alerta_id}: ya tiene propuesta (#{previa}); no se llama a Claude")
                continue
        try:
            with trazas.sesion(sesion_de(alerta_id, lote)):
                p = proponer_fn(alerta_id=alerta_id, lote=lote)
        except (agente.PropuestaError, RagError) as e:
            print(f"{'alerta ' + str(alerta_id) if alerta_id is not None else 'lote ' + lote}: {e}")
            errores += 1
            continue
        fila_id = guardar(conn, p)
        if fila_id is None:  # otra consola la guardó mientras tanto
            print(f"alerta {alerta_id}: ya tiene propuesta; esta no se guardó")
            continue
        print(linea(fila_id, p))
        if not revisar_fila(conn, fila_id, {k: v for k, v in p.items() if k != "trozos"}, revisar_fn):
            errores += 1
    return 1 if errores else 0


def cmd_revisar(args, conn, revisar_fn) -> int:
    if args.id is not None:
        fila = conn.execute(SQL_FILA, (args.id,)).fetchone()
        if fila is None:
            print(f"no existe la fila #{args.id}")
            return 1
        if fila[2] is not None and not args.forzar:
            print(f"#{args.id}: ya tiene revisión ({fila[2].get('veredicto')}); usá --forzar para revisarla de nuevo")
            return 0
        filas = [fila]
    else:
        if args.forzar:
            print("--forzar va con --id N")
            return 1
        filas = conn.execute(SQL_PARA_REVISAR).fetchall()
        if not filas:
            print("no hay propuestas pendientes sin revisión")
            return 0
    ok = [revisar_fila(conn, i, propuesta, revisar_fn) for i, propuesta, _ in filas]
    return 0 if all(ok) else 1


def cmd_listar(conn) -> int:
    filas = conn.execute(SQL_LISTAR).fetchall()
    if not filas:
        print("no hay acciones")
    for i, lote, accion, veredicto, sugerida, estado, costo, publicado_en in filas:
        v = veredicto or "sin revisión"
        if veredicto == "objeta" and sugerida:
            v += f" (sugerida {sugerida})"
        publicada = ("sí" if publicado_en else "no") if estado == "aprobada" else "—"
        print(f"#{i} · {lote} · {accion} · {v} · {estado} · publicada: {publicada} · US$ {float(costo or 0):.5f}")
    return 0


# ---------- E4: ver, aprobar, rechazar, publicar (sin Claude) ----------
def fila_completa(conn, fila_id: int) -> dict | None:
    f = conn.execute(SQL_COMPLETA, (fila_id,)).fetchone()
    return dict(zip(COLUMNAS, f)) if f else None


def _iso(t) -> str | None:
    return t.isoformat(timespec="seconds") if hasattr(t, "isoformat") else (str(t) if t else None)


def avisos(f: dict, version_vigente: str) -> list[str]:
    """Los dos avisos que la persona tiene que ver antes de decidir."""
    out = []
    rev = f.get("revision") or {}
    if rev.get("veredicto") == "objeta":
        out.append(f"**El revisor objeta**: sugiere {rev.get('accion_sugerida') or '(ninguna acción)'}")
    if f.get("version_manual") != version_vigente:
        out.append(f"**Propuesta hecha con el manual {f.get('version_manual')}; el vigente es {version_vigente}**")
    return out


def bloque(f: dict, version_vigente: str) -> str:
    p, rev = f.get("propuesta") or {}, f.get("revision")
    n = p.get("numeros") or {}
    origen = (f"alerta {f['alerta_id']} ({_iso(f.get('alerta_hora'))}: {f.get('alerta_piezas')} piezas en la hora, "
              f"{f.get('alerta_pct_nok')} % NOK, umbral {f.get('alerta_umbral')} %)"
              if f.get("alerta_id") is not None else "sin alerta (propuesta por lote)")
    lineas = [f"══ Acción #{f['id']} · lote {f['lote']} · {origen}",
              f"   Números del lote: {n.get('pct_nok')} % NOK ({n.get('nok')} de {n.get('piezas')} piezas), "
              f"umbral {n.get('umbral_pct')} %",
              f"── Propuesta: {p.get('accion')}  (manual {f.get('version_manual')})",
              f"   {p.get('motivo')}"]
    lineas += [f"   · {c}" for c in p.get("citas") or []]
    if rev:
        sug = f"  (sugiere {rev.get('accion_sugerida')})" if rev.get("veredicto") == "objeta" else ""
        lineas += [f"── Revisión: {rev.get('veredicto')}{sug}  (llamó a Claude: {'sí' if rev.get('llamo_a_claude') else 'no'})",
                   f"   {rev.get('motivo')}"]
        ctl = rev.get("controles") or {}
        for a in (ctl.get("avisos") or []) + (ctl.get("errores") or []):
            lineas.append(f"   control: {a}")
    else:
        lineas.append("── Revisión: todavía no (correr: acciones.py revisar --id {0})".format(f["id"]))
    for a in avisos(f, version_vigente):
        lineas.append(f"!! {a}")
    estado = f["estado"]
    if estado != "pendiente":
        estado += f" por {f.get('decidido_por')} el {_iso(f.get('decidido_en'))}"
        if f.get("comentario"):
            estado += f" · «{f['comentario']}»"
        if f["estado"] == "aprobada":
            estado += f" · publicada: {_iso(f['publicado_en']) if f.get('publicado_en') else 'no'}"
    lineas.append(f"── Estado: {estado} · costo US$ {float(f.get('costo_usd') or 0):.5f}")
    return "\n".join(lineas)


def payload(f: dict) -> dict:
    """Mensaje de {prefix}/acciones (claves en inglés, como el resto de los topics)."""
    return {"action_id": f["id"], "lot": f["lote"], "alert_id": f.get("alerta_id"),
            "action": (f.get("propuesta") or {}).get("accion"), "status": "approved",
            "approved_by": f.get("decidido_por"), "approved_at": _iso(f.get("decidido_en")),
            "comment": f.get("comentario"), "reference_version": f.get("version_manual"),
            "reviewer_verdict": (f.get("revision") or {}).get("veredicto"),
            "ts": datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds")}


def topic() -> str:
    return os.environ.get("MQTT_PREFIX", "planta/linea1").rstrip("/") + "/acciones"


def _cliente_mqtt():
    import paho.mqtt.client as mqtt
    return mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id=f"acciones-{os.getpid()}")


def publicar_mqtt(msg: dict, crear_cliente=None) -> str | None:
    """Publica con qos 1, no retained, y espera el PUBACK hasta PUBACK_S s. None si salió; si no, el motivo."""
    host, port = os.environ.get("MQTT_HOST", "localhost"), int(os.environ.get("MQTT_PORT", "1883"))
    c = (crear_cliente or _cliente_mqtt)()
    try:
        c.connect(host, port, keepalive=30)
    except Exception as e:  # noqa: BLE001  sin broker
        return f"no hay broker MQTT en {host}:{port} ({type(e).__name__})"
    c.loop_start()
    try:
        info = c.publish(topic(), json.dumps(msg, ensure_ascii=False), qos=1, retain=False)
        info.wait_for_publish(timeout=PUBACK_S)
        return None if info.is_published() else f"no llegó el PUBACK en {PUBACK_S} s"
    except Exception as e:  # noqa: BLE001
        return f"{type(e).__name__}: {e}"
    finally:
        try:
            c.loop_stop()
            c.disconnect()
        except Exception:  # noqa: BLE001
            pass


def publicar_fila(conn, f: dict, crear_cliente=None) -> bool:
    error = publicar_mqtt(payload(f), crear_cliente)
    if error:
        print(f"#{f['id']}: aprobada, pero no publicada ({error}). Reintentar: acciones.py publicar --id {f['id']}")
        return False
    conn.execute(SQL_PUBLICADA, (f["id"],))
    print(f"#{f['id']}: publicada en {topic()}")
    return True


def _ya_decidida(f: dict) -> str:
    return f"#{f['id']}: ya decidida ({f['estado']}, por {f.get('decidido_por')}, {_iso(f.get('decidido_en'))}); no se cambia nada"


def cmd_ver(args, conn) -> int:
    f = fila_completa(conn, args.id)
    if f is None:
        print(f"no existe la fila #{args.id}")
        return 1
    print(bloque(f, referencia.vigente()["version"]))
    return 0


def cmd_decidir(args, conn, aprobar: bool, crear_cliente=None) -> int:
    f = fila_completa(conn, args.id)
    if f is None:
        print(f"no existe la fila #{args.id}")
        return 1
    if f["estado"] != "pendiente":
        print(_ya_decidida(f))
        return 1
    if not f.get("revision"):
        print(f"#{args.id}: no tiene revisión; primero: acciones.py revisar --id {args.id}")
        return 1
    version = referencia.vigente()["version"]
    comentario = (args.comentario if aprobar else args.motivo) or None
    if aprobar and avisos(f, version) and not (comentario or "").strip():
        print(bloque(f, version))
        print(f"#{args.id}: el revisor objetó o el manual cambió: --comentario es obligatorio (por qué aprobás igual)")
        return 1
    if not aprobar and not (comentario or "").strip():
        print("--motivo es obligatorio para rechazar")
        return 1
    print(bloque(f, version))
    verbo = "Aprobar" if aprobar else "Rechazar"
    if not args.si and input(f"{verbo} la acción #{args.id} como {args.por}? [s/N] ").strip().lower() not in ("s", "si", "sí"):
        print("cancelado: no se cambió nada")
        return 1
    estado = "aprobada" if aprobar else "rechazada"
    with trazas.sesion(sesion_de(f.get("alerta_id"), f.get("lote"))):
        with trazas.observacion("decision", "span",
                                input={"accion_id": f["id"], "accion": (f.get("propuesta") or {}).get("accion")},
                                metadata={"lote": f.get("lote"), "alerta_id": f.get("alerta_id")}) as obs:
            hecho = conn.execute(SQL_DECIDIR, (estado, args.por, comentario, args.id)).fetchone()
            if hecho is None:  # otra consola decidió mientras tanto
                f2 = fila_completa(conn, args.id) or f
                print(_ya_decidida(f2))
                obs.update(output={"accion_id": f["id"], "estado": f2.get("estado"), "ya_decidida": True})
                return 1
            print(f"#{args.id}: {estado} por {args.por}")
            publicado = False
            if aprobar:
                publicado = publicar_fila(conn, fila_completa(conn, args.id), crear_cliente)
            obs.update(output={"accion_id": f["id"], "estado": estado, "por": args.por, "comentario": comentario,
                               "publicado": publicado})
    enlace = trazas.url(obs.trace_id) if trazas.enviar() else None
    if enlace:
        print(f"Traza: {enlace}")
        sesion = trazas.url_sesion(obs.trace_id, sesion_de(f.get("alerta_id"), f.get("lote")))
        if sesion:
            print(f"Sesión: {sesion}")
    return 0


def cmd_publicar(args, conn, crear_cliente=None) -> int:
    if args.id is not None:
        f = fila_completa(conn, args.id)
        if f is None:
            print(f"no existe la fila #{args.id}")
            return 1
        if f["estado"] != "aprobada":
            print(f"#{args.id}: no está aprobada ({f['estado']}); no se publica")
            return 1
        if f.get("publicado_en"):
            print(f"#{args.id}: ya publicada el {_iso(f['publicado_en'])}; no se vuelve a publicar")
            return 0
        filas = [f]
    else:
        filas = [fila_completa(conn, i) for (i,) in conn.execute(SQL_SIN_PUBLICAR).fetchall()]
        if not filas:
            print("no hay acciones aprobadas sin publicar")
            return 0
    ok = [publicar_fila(conn, f, crear_cliente) for f in filas]
    return 0 if all(ok) else 1


def main(argv: list[str] | None = None, conn=None, proponer_fn=None, revisar_fn=None, crear_cliente=None) -> int:
    ap = argparse.ArgumentParser(description="Acciones propuestas por el agente (S5)")
    sub = ap.add_subparsers(dest="comando", required=True)
    pp = sub.add_parser("proponer", help="propone una acción para alertas sin propuesta, una alerta o un lote")
    grupo = pp.add_mutually_exclusive_group()
    grupo.add_argument("--alerta", type=int, help="id de inspeccion.alertas")
    grupo.add_argument("--lote", help="lote sin alerta (alerta_id queda null)")
    pp.add_argument("--max", type=int, default=MAX_POR_DEFECTO, help=f"alertas por corrida (default {MAX_POR_DEFECTO})")
    pr = sub.add_parser("revisar", help="revisa las propuestas pendientes sin revisión, o una fila")
    pr.add_argument("--id", type=int, help="id de inspeccion.acciones")
    pr.add_argument("--forzar", action="store_true", help="con --id: revisa aunque ya tenga revisión")
    sub.add_parser("listar", help="una línea por acción")
    pv = sub.add_parser("ver", help="propuesta, revisión, avisos y estado de una acción")
    pv.add_argument("id", type=int)
    pa = sub.add_parser("aprobar", help="una persona aprueba: registra y publica por MQTT")
    pa.add_argument("id", type=int)
    pa.add_argument("--por", required=True, help="nombre de quien aprueba")
    pa.add_argument("--comentario", help="obligatorio si el revisor objetó o el manual cambió")
    pa.add_argument("--si", action="store_true", help="no pedir confirmación")
    pz = sub.add_parser("rechazar", help="una persona rechaza: solo registra")
    pz.add_argument("id", type=int)
    pz.add_argument("--por", required=True, help="nombre de quien rechaza")
    pz.add_argument("--motivo", required=True, help="por qué se rechaza (va en comentario)")
    pz.add_argument("--si", action="store_true", help="no pedir confirmación")
    pu = sub.add_parser("publicar", help="reintenta publicar las aprobadas sin publicar")
    pu.add_argument("--id", type=int, help="id de inspeccion.acciones")
    args = ap.parse_args(argv)
    try:
        sys.stdout.reconfigure(encoding="utf-8")  # la consola de Windows (cp1252) no muestra ══ ni →
    except Exception:  # noqa: BLE001
        pass

    propia = conn is None
    try:
        conn = conn or db.conectar()
    except Exception as e:  # noqa: BLE001
        print(f"no pude conectar a PostgreSQL (localhost:5433): {e.__class__.__name__}")
        return 2
    try:
        revisar_fn = revisar_fn or revisor.revisar
        if args.comando == "proponer":
            r = cmd_proponer(args, conn, proponer_fn or agente.proponer, revisar_fn)
            trazas.enviar()
            return r
        if args.comando == "revisar":
            r = cmd_revisar(args, conn, revisar_fn)
            trazas.enviar()
            return r
        if args.comando == "ver":
            return cmd_ver(args, conn)
        if args.comando in ("aprobar", "rechazar"):
            return cmd_decidir(args, conn, args.comando == "aprobar", crear_cliente)
        if args.comando == "publicar":
            return cmd_publicar(args, conn, crear_cliente)
        return cmd_listar(conn)
    finally:
        if propia:
            conn.close()


if __name__ == "__main__":
    sys.exit(main())
