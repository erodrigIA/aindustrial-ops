"""S4 · E3 · Evalúa el RAG con las preguntas de eval/preguntas_s4.yaml.

Por cada pregunta: buscar() trae los k trozos (para saber si la búsqueda encontró la fuente esperada) y responder()
contesta con esos mismos trozos. Es acierto si:
  - pregunta normal: la respuesta tiene todas las frases clave y cita al menos una de las fuentes esperadas;
  - pregunta "no_esta": la respuesta es "No está en la documentación."
Guarda eval/resultados_<fecha>.md (con --modelo: eval/resultados_<fecha>_<modelo>.md) con la tabla por pregunta,
el % de acierto total y por grupo, tokens y costo. Cada llamada a Claude queda también en data/rag_costos.csv.

Uso:  .venv\\Scripts\\python tools\\evaluar.py [--modelo claude-sonnet-5-5] [--k 3] [--solo f1,m2]
"""
from __future__ import annotations

import argparse
import os
import re
import sys
import unicodedata
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
PREGUNTAS = ROOT / "eval" / "preguntas_s4.yaml"
META = 80.0
GRUPOS = ["formato", "manual", "proyecto", "no_esta"]


# ---------- corrección (sin Claude ni base: la usan los tests) ----------
def normalizar(texto: str) -> str:
    """Minúsculas, sin tildes, sin `*` ni backticks, espacios simples y sin espacio antes de %."""
    t = unicodedata.normalize("NFKD", texto.lower())
    t = "".join(c for c in t if not unicodedata.combining(c))
    t = re.sub(r"[`*]", "", t)
    t = re.sub(r"\s+", " ", t)
    return re.sub(r" %", "%", t).strip()


def tiene_frase(respuesta: str, frase: str) -> bool:
    """La frase (o alguna de sus alternativas separadas por "|") aparece en la respuesta."""
    r = normalizar(respuesta)
    return any(normalizar(alt) in r for alt in frase.split("|") if alt.strip())


def es_no_esta(respuesta: str) -> bool:
    return normalizar(respuesta).startswith(normalizar("No está en la documentación"))


def archivo_de(fuente: str) -> str:
    """'docs/x.md · Título' → 'docs/x.md'."""
    return fuente.split(" · ")[0].strip()


def seccion_de(fuente: str) -> str:
    """'docs/x.md · Título' → 'Título' ('' si no tiene)."""
    partes = fuente.split(" · ", 1)
    return partes[1].strip() if len(partes) > 1 else ""


def trae_seccion(pregunta: dict, recuperadas: list[str]) -> bool | None:
    """¿Algún trozo buscado es de una fuente esperada Y de la sección esperada? None si la pregunta no fija sección."""
    seccion = pregunta.get("seccion")
    if not seccion:
        return None
    esperadas = set(pregunta["fuentes"])
    return any(archivo_de(f) in esperadas and tiene_frase(seccion_de(f), seccion) for f in recuperadas)


def corregir(pregunta: dict, respuesta: str, citadas: list[str], recuperadas: list[str]) -> dict:
    """Marca acierto y motivo. citadas: títulos de las citas de Claude; recuperadas: "fuente · título" de los trozos
    buscados. Con "No está", el motivo mira la fuente y la sección esperadas (campo seccion), no solo el archivo."""
    if pregunta.get("no_esta"):
        ok = es_no_esta(respuesta)
        return {"acierto": ok, "busqueda": None, "seccion_ok": None, "faltan": [], "fuente_ok": None,
                "motivo": "" if ok else "respuesta: contestó algo que no está en los docs"}

    esperadas = set(pregunta["fuentes"])
    busqueda = any(archivo_de(f) in esperadas for f in recuperadas)
    seccion_ok = trae_seccion(pregunta, recuperadas)
    faltan = [f for f in pregunta["frases"] if not tiene_frase(respuesta, f)]
    fuente_ok = any(archivo_de(f) in esperadas for f in citadas)
    ok = not faltan and fuente_ok
    if ok:
        motivo = ""
    elif not busqueda:
        motivo = "búsqueda: no trajo ningún trozo de la fuente esperada"
    elif es_no_esta(respuesta):
        if seccion_ok is False:
            motivo = f"búsqueda: trajo el archivo pero no la sección «{pregunta['seccion']}»"
        elif seccion_ok:
            motivo = "respuesta: dijo «No está» con la sección correcta en la mano"
        else:
            motivo = "respuesta: dijo «No está» con el archivo correcto en la mano (sin sección esperada)"
    elif faltan:
        motivo = "respuesta: le faltan " + ", ".join(f"«{f}»" for f in faltan)
    else:
        motivo = "respuesta: no cita la fuente esperada"
    return {"acierto": ok, "busqueda": busqueda, "seccion_ok": seccion_ok, "faltan": faltan, "fuente_ok": fuente_ok,
            "motivo": motivo}


def resumir(filas: list[dict]) -> dict:
    """filas: [{grupo, acierto, tokens_entrada, tokens_salida, tokens_cache, costo_usd}] → % total y por grupo."""
    def pct(fs):
        return round(100.0 * sum(f["acierto"] for f in fs) / len(fs), 1) if fs else None

    por_grupo = {}
    for g in GRUPOS + sorted({f["grupo"] for f in filas} - set(GRUPOS)):
        fs = [f for f in filas if f["grupo"] == g]
        if fs:
            por_grupo[g] = (sum(f["acierto"] for f in fs), len(fs), pct(fs))
    return {
        "aciertos": sum(f["acierto"] for f in filas), "preguntas": len(filas), "pct": pct(filas),
        "por_grupo": por_grupo,
        "tokens_entrada": sum(f.get("tokens_entrada", 0) for f in filas),
        "tokens_salida": sum(f.get("tokens_salida", 0) for f in filas),
        "tokens_cache": sum(f.get("tokens_cache", 0) for f in filas),
        "costo_usd": round(sum(f.get("costo_usd") or 0.0 for f in filas), 6),
        "costo_desconocido": any(f.get("costo_usd") is None for f in filas),
    }


def _celda(texto: str) -> str:
    return str(texto).replace("|", "\\|").replace("\n", " ")


def informe_md(filas: list[dict], resumen: dict, modelo: str, k: int, fecha: str) -> str:
    meta_ok = resumen["pct"] is not None and resumen["pct"] >= META
    lineas = [
        f"# Evaluación del RAG · {fecha}", "",
        f"Modelo `{modelo}` · k = {k} · preguntas `eval/preguntas_s4.yaml` · `tools/evaluar.py`", "",
        f"**Acierto total: {resumen['aciertos']}/{resumen['preguntas']} = {resumen['pct']} %** "
        f"(meta {META:.0f} %: {'cumplida' if meta_ok else 'no cumplida'})", "",
        "| Grupo | Aciertos | % |", "|---|---|---|",
    ]
    lineas += [f"| {g} | {a}/{n} | {p} % |" for g, (a, n, p) in resumen["por_grupo"].items()]
    costo = f"US$ {resumen['costo_usd']:.5f}" + (" (falta el precio de algún modelo)" if resumen["costo_desconocido"] else "")
    lineas += ["", f"Tokens: entrada {resumen['tokens_entrada']}, salida {resumen['tokens_salida']}, "
                   f"caché {resumen['tokens_cache']} · costo total {costo}", "",
               "## Por pregunta", "",
               "| Id | Grupo | Acierto | Búsqueda trae la fuente | Fuentes citadas | Motivo | Tokens (ent/sal) | Costo US$ |",
               "|---|---|---|---|---|---|---|---|"]
    for f in filas:
        if f["busqueda"] is None:
            busq = "—"
        elif not f["busqueda"]:
            busq = "no"
        else:
            busq = "solo el archivo" if f.get("seccion_ok") is False else "sí"
        citadas = "<br>".join(_celda(c) for c in f["fuentes"]) or "—"
        costo_f = "—" if f.get("costo_usd") is None else f"{f['costo_usd']:.5f}"
        lineas.append(f"| {f['id']} | {f['grupo']} | {'✅' if f['acierto'] else '❌'} | {busq} | {citadas} | "
                      f"{_celda(f['motivo']) or '—'} | {f.get('tokens_entrada', 0)}/{f.get('tokens_salida', 0)} | {costo_f} |")
    lineas += ["", "## Respuestas", ""]
    for f in filas:
        lineas += [f"### {f['id']} · {f['pregunta']}", "",
                   f"Trozos buscados: {', '.join(f['recuperadas']) or '—'}", "", f["respuesta"], ""]
    return "\n".join(lineas).rstrip() + "\n"


# ---------- corrida (llama a la base y a Claude) ----------
def cargar_preguntas(path: Path = PREGUNTAS) -> list[dict]:
    import yaml
    datos = yaml.safe_load(path.read_text(encoding="utf-8"))
    return datos["preguntas"]


def evaluar(preguntas: list[dict], modelo: str, k: int, buscar, responder) -> list[dict]:
    filas = []
    for i, p in enumerate(preguntas, 1):
        print(f"[{i}/{len(preguntas)}] {p['id']} {p['pregunta']}", flush=True)
        trozos = buscar(p["pregunta"], k)
        recuperadas = [f"{t['fuente']} · {t['titulo']}" if t.get("titulo") else t["fuente"] for t in trozos]
        try:
            out = responder(p["pregunta"], k=k, trozos=trozos, modelo=modelo)
        except Exception as e:  # RagError u otro: cuenta como falla y sigue con la siguiente
            out = {"respuesta": f"[error: {e}]", "fuentes": [], "tokens_entrada": 0, "tokens_salida": 0,
                   "tokens_cache": 0, "costo_usd": 0.0}
        c = corregir(p, out["respuesta"], out["fuentes"], recuperadas)
        filas.append({**p, **out, **c, "recuperadas": recuperadas})
        print(f"      {'acierto' if c['acierto'] else 'falla: ' + c['motivo']}", flush=True)
    return filas


def main() -> int:
    for var in ("HF_HUB_DISABLE_PROGRESS_BARS", "TRANSFORMERS_NO_ADVISORY_WARNINGS", "TOKENIZERS_PARALLELISM"):
        os.environ.setdefault(var, "1" if var != "TOKENIZERS_PARALLELISM" else "false")
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")

    from agents import rag
    ap = argparse.ArgumentParser(description="Evalúa el RAG con eval/preguntas_s4.yaml")
    ap.add_argument("--modelo", help="modelo de Claude para esta corrida (no cambia infra/.env)")
    ap.add_argument("--k", type=int, default=rag.K_POR_DEFECTO, help=f"trozos por pregunta (por defecto {rag.K_POR_DEFECTO})")
    ap.add_argument("--solo", help="ids separados por coma, para correr algunas")
    args = ap.parse_args()

    preguntas = cargar_preguntas()
    if args.solo:
        ids = set(args.solo.split(","))
        preguntas = [p for p in preguntas if p["id"] in ids]
    modelo = args.modelo or rag.modelo_configurado()

    try:
        filas = evaluar(preguntas, modelo, args.k, rag.buscar, rag.responder)
    except rag.RagError as e:
        print(f"Error: {e}", file=sys.stderr)
        return 1

    resumen = resumir(filas)
    fecha = date.today().isoformat()
    nombre = f"resultados_{fecha}" + (f"_{args.modelo}" if args.modelo else "") + ".md"
    salida = ROOT / "eval" / nombre
    salida.write_text(informe_md(filas, resumen, modelo, args.k, fecha), encoding="utf-8", newline="\n")

    print(f"\nAcierto: {resumen['aciertos']}/{resumen['preguntas']} = {resumen['pct']} % (meta {META:.0f} %)")
    for g, (a, n, p) in resumen["por_grupo"].items():
        print(f"  {g}: {a}/{n} = {p} %")
    print(f"Tokens: entrada {resumen['tokens_entrada']}, salida {resumen['tokens_salida']}, caché {resumen['tokens_cache']}"
          f" · costo US$ {resumen['costo_usd']:.5f} · {modelo}")
    print(f"Guardado en {salida.relative_to(ROOT).as_posix()}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
