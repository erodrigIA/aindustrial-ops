"""S4 · Preguntarle a la documentación del proyecto desde la consola.

Uso:
  .venv\\Scripts\\python tools\\preguntar.py "¿Qué hago si un lote tiene NOK alto?" [--k 3]
  .venv\\Scripts\\python tools\\preguntar.py "pregunta" --solo-buscar     # top k sin llamar a Claude (sin costo)
  .venv\\Scripts\\python tools\\preguntar.py --costos                     # resumen de data/rag_costos.csv
  .venv\\Scripts\\python tools\\preguntar.py --agente "¿Cómo viene el lote SCR-261209-01 y qué dice el manual?"

Muestra la respuesta, las fuentes citadas, los tokens y el costo. El modelo sale de RAG_MODELO en infra/.env
(vacío = claude-haiku-5-5). Sale con 1 si hay un error (base, clave, red).
"""
from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

# menos ruido de Hugging Face al cargar el modelo de embeddings
os.environ.setdefault("HF_HUB_DISABLE_PROGRESS_BARS", "1")
os.environ.setdefault("HF_HUB_VERBOSITY", "error")
os.environ.setdefault("TRANSFORMERS_VERBOSITY", "error")
os.environ.setdefault("HF_HUB_DISABLE_SYMLINKS_WARNING", "1")

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from agents import trazas  # noqa: E402
from agents.rag import COSTOS_CSV, K_POR_DEFECTO, RagError, buscar, responder, resumen_costos  # noqa: E402


def usd(v: float | None) -> str:
    return "-" if v is None else f"US$ {v:.5f}"


def mostrar_costos() -> int:
    r = resumen_costos()
    if not r["preguntas"]:
        print(f"Sin registros en {COSTOS_CSV}")
        return 0
    print(f"Costos del RAG ({COSTOS_CSV.relative_to(COSTOS_CSV.parents[1]).as_posix()})")
    print(f"  preguntas: {r['preguntas']}")
    print(f"  total: {usd(r['total'])}")
    print(f"  promedio por pregunta: {usd(r['promedio'])}")
    print("  por modelo:")
    for modelo, (n, total) in r["por_modelo"].items():
        print(f"    {modelo}: {n} preguntas, {usd(total)} (promedio {usd(total / n)})")
    print("  por día:")
    for dia, total in r["por_dia"].items():
        print(f"    {dia}: {usd(total)}")
    print(f"  proyección con el promedio de los días con uso: 7 días {usd(r['proyeccion_7'])}, "
          f"30 días {usd(r['proyeccion_30'])}")
    return 0


def mostrar_traza(trace_id: str | None) -> None:
    """Manda las trazas pendientes a Langfuse y muestra el enlace (o que no hubo traza)."""
    enlace = trazas.url(trace_id) if trazas.enviar() else None
    print(f"Traza: {enlace or 'sin traza (Langfuse no disponible)'}")


def preguntar_agente(pregunta: str) -> int:
    from agents import agente
    try:
        r = agente.preguntar(pregunta)
    except RagError as e:
        print(f"ERROR: {e}", file=sys.stderr)
        return 1
    print(f"Pregunta: {pregunta}\n")
    print(r["respuesta"])
    print(f"\nHerramientas: {', '.join(r['herramientas']) or '(ninguna)'}")
    if r["fuentes"]:
        print("Trozos de la documentación:")
        for f in r["fuentes"]:
            print(f"  - {f}")
    print(f"\nTokens: entrada {r['tokens_entrada']}, salida {r['tokens_salida']}, caché {r['tokens_cache']} · "
          f"{r['vueltas']} llamadas a Claude · costo {usd(r['costo_usd'])} · {r['modelo']}")
    mostrar_traza(r.get("traza"))
    return 0


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser(description="Preguntarle a la documentación de aindustrial-ops")
    ap.add_argument("pregunta", nargs="?")
    ap.add_argument("--k", type=int, default=K_POR_DEFECTO, help=f"trozos a buscar (default {K_POR_DEFECTO})")
    ap.add_argument("--solo-buscar", action="store_true", help="solo listar los trozos, sin llamar a Claude")
    ap.add_argument("--costos", action="store_true", help="resumen de costos de data/rag_costos.csv")
    ap.add_argument("--agente", action="store_true",
                    help="usar el agente (docs + datos de inspección + estado de equipos, solo lectura)")
    args = ap.parse_args()

    if args.costos:
        return mostrar_costos()
    if not args.pregunta:
        ap.error("falta la pregunta (o usá --costos)")
    if args.agente:
        return preguntar_agente(args.pregunta)

    try:
        if args.solo_buscar:
            print(f"Top {args.k} para: {args.pregunta}")
            for i, t in enumerate(buscar(args.pregunta, args.k), 1):
                print(f"  {i}. {t['similitud']:.3f}  {t['fuente']} · {t['titulo']}")
            return 0

        r = responder(args.pregunta, args.k)
    except RagError as e:
        print(f"ERROR: {e}", file=sys.stderr)
        return 1

    print(f"Pregunta: {args.pregunta}\n")
    print(r["respuesta"])
    print("\nFuentes:")
    for f in r["fuentes"] or ["(ninguna citada)"]:
        print(f"  - {f}")
    sim = f"{r['similitud_max']:.3f}" if r["similitud_max"] is not None else "-"
    print(f"\nTokens: entrada {r['tokens_entrada']}, salida {r['tokens_salida']}, caché {r['tokens_cache']} · "
          f"costo {usd(r['costo_usd'])} · similitud máx {sim} · {r['modelo']}")
    mostrar_traza(r.get("traza"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
