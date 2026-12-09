"""S4 · Preguntarle a la documentación del proyecto desde la consola.

Uso:
  .venv\\Scripts\\python tools\\preguntar.py "¿Qué hago si un lote tiene NOK alto?" [--k 5]
  .venv\\Scripts\\python tools\\preguntar.py "pregunta" --solo-buscar     # top k sin llamar a Claude (sin costo)

Muestra la respuesta, las fuentes citadas y los tokens usados. Sale con 1 si hay un error (base, clave, red).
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
from agents.rag import MODELO_LLM, RagError, buscar, responder  # noqa: E402


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser(description="Preguntarle a la documentación de aindustrial-ops")
    ap.add_argument("pregunta")
    ap.add_argument("--k", type=int, default=5, help="trozos a buscar (default 5)")
    ap.add_argument("--solo-buscar", action="store_true", help="solo listar los trozos, sin llamar a Claude")
    args = ap.parse_args()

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
    print(f"\nTokens: entrada {r['tokens_entrada']}, salida {r['tokens_salida']} · similitud máx {sim} · {MODELO_LLM}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
