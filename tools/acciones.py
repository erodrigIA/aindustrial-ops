"""S5 · Acciones propuestas por el agente (inspeccion.acciones).

Uso:
  .venv\\Scripts\\python tools\\acciones.py proponer                 alertas sin propuesta (hasta 5; --max N)
  .venv\\Scripts\\python tools\\acciones.py proponer --alerta ID     una alerta
  .venv\\Scripts\\python tools\\acciones.py proponer --lote X        un lote sin alerta (alerta_id null)
  .venv\\Scripts\\python tools\\acciones.py revisar [--id N [--forzar]]   pendientes sin revisión, o una fila
  .venv\\Scripts\\python tools\\acciones.py listar

Cada propuesta queda en una fila 'pendiente' y el revisor (agents/revisor.py) la revisa enseguida: su veredicto va
en el jsonb revision y su costo se suma a costo_usd. Si objeta, la fila sigue pendiente: decide una persona (E4).
Una alerta que ya tiene fila se saltea sin llamar a Claude; el índice único de alerta_id evita duplicados.
Necesita infra levantada (PostgreSQL en localhost:5433) e infra/sql/06_acciones.sql aplicado.
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from psycopg.types.json import Jsonb  # noqa: E402

from agents import db, proponer as agente, revisor  # noqa: E402
from agents.datos import DatosError  # noqa: E402
from agents.rag import RagError  # noqa: E402

MAX_POR_DEFECTO = 5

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
SELECT id, lote, propuesta->>'accion', revision->>'veredicto', revision->>'accion_sugerida', estado, costo_usd
FROM inspeccion.acciones ORDER BY id"""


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
    for i, lote, accion, veredicto, sugerida, estado, costo in filas:
        v = veredicto or "sin revisión"
        if veredicto == "objeta" and sugerida:
            v += f" (sugerida {sugerida})"
        print(f"#{i} · {lote} · {accion} · {v} · {estado} · US$ {float(costo or 0):.5f}")
    return 0


def main(argv: list[str] | None = None, conn=None, proponer_fn=None, revisar_fn=None) -> int:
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
    args = ap.parse_args(argv)

    propia = conn is None
    try:
        conn = conn or db.conectar()
    except Exception as e:  # noqa: BLE001
        print(f"no pude conectar a PostgreSQL (localhost:5433): {e.__class__.__name__}")
        return 2
    try:
        revisar_fn = revisar_fn or revisor.revisar
        if args.comando == "proponer":
            return cmd_proponer(args, conn, proponer_fn or agente.proponer, revisar_fn)
        if args.comando == "revisar":
            return cmd_revisar(args, conn, revisar_fn)
        return cmd_listar(conn)
    finally:
        if propia:
            conn.close()


if __name__ == "__main__":
    sys.exit(main())
