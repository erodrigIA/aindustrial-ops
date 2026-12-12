"""S5 · Acciones propuestas por el agente (inspeccion.acciones).

Uso:
  .venv\\Scripts\\python tools\\acciones.py proponer                 alertas sin propuesta (hasta 5; --max N)
  .venv\\Scripts\\python tools\\acciones.py proponer --alerta ID     una alerta
  .venv\\Scripts\\python tools\\acciones.py proponer --lote X        un lote sin alerta (alerta_id null)

Cada propuesta queda en una fila 'pendiente' (sin revisor ni aprobación todavía: E3 y E4). Una alerta que ya tiene
fila se saltea sin llamar a Claude; el índice único de alerta_id evita duplicados aunque se corra dos veces.
Necesita infra levantada (PostgreSQL en localhost:5433) e infra/sql/06_acciones.sql aplicado.
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from psycopg.types.json import Jsonb  # noqa: E402

from agents import db, proponer as agente  # noqa: E402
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


def linea(fila_id: int, p: dict) -> str:
    n = p.get("numeros") or {}
    ctl = p["controles"]
    estado = "controles ok" if ctl["ok"] else "controles: " + "; ".join(ctl["errores"])
    costo = f"US$ {p['costo_usd']:.5f}" if p.get("costo_usd") is not None else "US$ ?"
    return (f"#{fila_id} · {p['lote']} · {p['accion']} · {n.get('pct_nok')} % NOK vs {n.get('umbral_pct')} % · "
            f"{estado} · {costo}")


def cmd_proponer(args, conn, proponer_fn) -> int:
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
    return 1 if errores else 0


def main(argv: list[str] | None = None, conn=None, proponer_fn=None) -> int:
    ap = argparse.ArgumentParser(description="Acciones propuestas por el agente (S5)")
    sub = ap.add_subparsers(dest="comando", required=True)
    pp = sub.add_parser("proponer", help="propone una acción para alertas sin propuesta, una alerta o un lote")
    grupo = pp.add_mutually_exclusive_group()
    grupo.add_argument("--alerta", type=int, help="id de inspeccion.alertas")
    grupo.add_argument("--lote", help="lote sin alerta (alerta_id queda null)")
    pp.add_argument("--max", type=int, default=MAX_POR_DEFECTO, help=f"alertas por corrida (default {MAX_POR_DEFECTO})")
    args = ap.parse_args(argv)

    propia = conn is None
    try:
        conn = conn or db.conectar()
    except Exception as e:  # noqa: BLE001
        print(f"no pude conectar a PostgreSQL (localhost:5433): {e.__class__.__name__}")
        return 2
    try:
        return cmd_proponer(args, conn, proponer_fn or agente.proponer)
    finally:
        if propia:
            conn.close()


if __name__ == "__main__":
    sys.exit(main())
