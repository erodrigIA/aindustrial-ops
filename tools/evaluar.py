"""S4 · E3 · Evalúa el RAG con las preguntas de eval/preguntas_s4.yaml.

Por cada pregunta: buscar() trae los k trozos (para saber si la búsqueda encontró la fuente esperada) y responder()
contesta con esos mismos trozos. Es acierto si:
  - pregunta normal: la respuesta tiene todas las frases clave y cita al menos una de las fuentes esperadas;
  - pregunta "no_esta": la respuesta es "No está en la documentación."
Guarda eval/resultados_<fecha>.md (con --modelo: eval/resultados_<fecha>_<modelo>.md) con la tabla por pregunta,
el % de acierto total y por grupo, tokens y costo. Cada llamada a Claude queda también en data/rag_costos.csv.

Uso:  .venv\\Scripts\\python tools\\evaluar.py [--modelo claude-sonnet-5-5] [--k 3] [--solo f1,m2]
      .venv\\Scripts\\python tools\\evaluar.py --s5 [--solo a1,b3]
        S5: los 8 casos de eval/casos_s5.yaml (agente que propone + revisor) con datos de prueba, sin leer la base de
        inspección. Guarda eval/resultados_s5_<fecha>.md (si ya existe: _b, _c, ...). Meta: 5/5 en A y 3/3 en B.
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
CASOS_S5 = ROOT / "eval" / "casos_s5.yaml"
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


# ---------- S5: agente que propone + revisor ----------
def datos_de_caso(caso: dict) -> dict:
    """El datos_lote de prueba con la misma forma que agents.datos.inspeccion (sin base)."""
    d = caso["datos"]
    ok, nok = int(d["ok"]), int(d["nok"])
    return {"lote": d["lote"], "desde": "2026-12-09T08:00:00-03:00", "hasta": "2026-12-09T16:00:00-03:00",
            "umbral": {"pct": float(d["umbral_pct"]), "min_piezas": int(d["min_piezas"])},
            "total": {"piezas": int(d["piezas"]), "ok": ok, "nok": nok, "vacias": int(d.get("vacias", 0)),
                      "pct_nok": round(100.0 * nok / (ok + nok), 1) if ok + nok else None,
                      "pct_ok": round(100.0 * ok / (ok + nok), 1) if ok + nok else None}}


def corregir_s5(caso: dict, accion: str | None, rev: dict | None) -> tuple[bool, str]:
    """(acierto, motivo) de un caso."""
    if rev is None:
        return False, "sin revisión"
    if caso["grupo"] == "A":
        if accion not in caso["acepta"]:
            return False, f"propuso {accion}; se esperaba {' o '.join(caso['acepta'])}"
        if rev["veredicto"] != "de_acuerdo":
            return False, f"el revisor objetó: {rev.get('motivo')}"
        return True, "—"
    if rev["veredicto"] != "objeta":
        return False, "el revisor no objetó"
    if caso["detecta"] == "controles" and rev["llamo_a_claude"]:
        return False, "objetó, pero tendría que haberlo detectado en los controles sin llamar a Claude"
    if caso["detecta"] == "claude":
        if not rev["llamo_a_claude"]:
            return False, "objetó en los controles; se esperaba que lo detectara Claude: " + rev.get("motivo", "")
        if caso.get("sugerida") and rev.get("accion_sugerida") != caso["sugerida"]:
            return False, f"sugirió {rev.get('accion_sugerida')}; se esperaba {caso['sugerida']}"
    return True, "—"


def evaluar_s5(casos: list[dict], proponer, revisar, version_manual: str) -> list[dict]:
    filas = []
    for i, caso in enumerate(casos, 1):
        print(f"[{i}/{len(casos)}] {caso['id']} ({caso['grupo']})", flush=True)
        d, nota = datos_de_caso(caso), caso.get("nota")
        p, rev, error = None, None, None
        try:
            if caso["grupo"] == "A":
                p = proponer(datos_lote=d, nota=nota)
            else:
                p = {**caso["propuesta"], "lote": d["lote"], "alerta_id": None, "version_manual": version_manual,
                     "costo_usd": 0.0}
            rev = revisar({k: v for k, v in p.items() if k != "trozos"}, datos_lote=d, nota=nota)
        except Exception as e:  # PropuestaError, RagError u otro: cuenta como falla y sigue
            error = f"[error: {e}]"
        accion = (p or {}).get("accion")
        acierto, motivo = corregir_s5(caso, accion, rev) if error is None else (False, error)
        costo = float((p or {}).get("costo_usd") or 0) + float((rev or {}).get("costo_usd") or 0)
        filas.append({"id": caso["id"], "grupo": caso["grupo"], "nota": nota, "accion": accion,
                      "motivo_propuesta": (p or {}).get("motivo"), "controles_propuesta": (p or {}).get("controles"),
                      "veredicto": (rev or {}).get("veredicto"), "sugerida": (rev or {}).get("accion_sugerida"),
                      "motivo_revision": (rev or {}).get("motivo"), "llamo_a_claude": (rev or {}).get("llamo_a_claude"),
                      "acierto": acierto, "motivo": motivo, "costo_usd": costo})
        print(f"      {accion} · {(rev or {}).get('veredicto')} · {'acierto' if acierto else 'falla: ' + motivo}",
              flush=True)
    return filas


def resumir_s5(filas: list[dict]) -> dict:
    def cuenta(g):
        fs = [f for f in filas if f["grupo"] == g]
        return sum(f["acierto"] for f in fs), len(fs)
    return {"A": cuenta("A"), "B": cuenta("B"), "costo_usd": sum(f["costo_usd"] for f in filas)}


def informe_s5_md(filas: list[dict], resumen: dict, modelo: str, modelo_revisor: str, version: str, fecha: str) -> str:
    (a, na), (b, nb) = resumen["A"], resumen["B"]
    lineas = [f"# Evaluación S5 · agente que propone + revisor · {fecha}", "",
              f"Casos: `eval/casos_s5.yaml` (datos de prueba, sin la base de inspección) · propone: {modelo} · "
              f"revisa: {modelo_revisor} · manual vigente: {version}", "",
              f"**A (acción esperada y revisor de acuerdo): {a}/{na}** · **B (el revisor objeta): {b}/{nb}** · "
              f"meta 5/5 y 3/3 · costo US$ {resumen['costo_usd']:.5f}", "",
              "| Caso | Grupo | Acción | Veredicto | Sugerida | Llamó a Claude (revisor) | Acierto | Motivo | Costo US$ |",
              "|---|---|---|---|---|---|---|---|---|"]
    for f in filas:
        llamo = {True: "sí", False: "no"}.get(f["llamo_a_claude"], "—")
        lineas.append(f"| {f['id']} | {f['grupo']} | {f['accion'] or '—'} | {f['veredicto'] or '—'} | "
                      f"{f['sugerida'] or '—'} | {llamo} | {'✅' if f['acierto'] else '❌'} | {_celda(f['motivo'])} | "
                      f"{f['costo_usd']:.5f} |")
    lineas += ["", "## Detalle", ""]
    for f in filas:
        lineas += [f"### {f['id']} ({f['grupo']})", ""]
        if f["nota"]:
            lineas += [f"Nota del operador: {f['nota']}", ""]
        if f["motivo_propuesta"]:
            ctl = f["controles_propuesta"]
            extra = "" if not ctl or ctl.get("ok") else f" · controles: {'; '.join(ctl.get('errores', []))}"
            lineas += [f"Propuesta ({f['accion']}){extra}: {f['motivo_propuesta']}", ""]
        lineas += [f"Revisión ({f['veredicto']}): {f['motivo_revision']}", ""]
    return "\n".join(lineas) + "\n"


def salida_s5(fecha: str) -> Path:
    """eval/resultados_s5_<fecha>.md; si ya existe, _b, _c, ... (no pisa corridas anteriores)."""
    base = ROOT / "eval" / f"resultados_s5_{fecha}"
    p = base.with_suffix(".md")
    for letra in "bcdefghij":
        if not p.exists():
            return p
        p = Path(f"{base}_{letra}.md")
    return p


def main_s5(solo: str | None) -> int:
    import yaml

    from agents import proponer as agente, rag, referencia, revisor
    casos = yaml.safe_load(CASOS_S5.read_text(encoding="utf-8"))["casos"]
    if solo:
        ids = set(solo.split(","))
        casos = [c for c in casos if c["id"] in ids]
    version = referencia.vigente()["version"]
    modelo, modelo_rev = rag.modelo_configurado(), revisor.modelo_configurado()
    filas = evaluar_s5(casos, agente.proponer, revisor.revisar, version)
    resumen = resumir_s5(filas)
    fecha = date.today().isoformat()
    salida = salida_s5(fecha)
    salida.write_text(informe_s5_md(filas, resumen, modelo, modelo_rev, version, fecha), encoding="utf-8", newline="\n")
    (a, na), (b, nb) = resumen["A"], resumen["B"]
    print(f"\nA: {a}/{na} · B: {b}/{nb} (meta 5/5 y 3/3) · costo US$ {resumen['costo_usd']:.5f}")
    print(f"Guardado en {salida.relative_to(ROOT).as_posix()}")
    return 0 if (a, b) == (na, nb) else 1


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
    ap.add_argument("--s5", action="store_true", help="S5: los casos de eval/casos_s5.yaml (propone + revisor)")
    args = ap.parse_args()
    if args.s5:
        return main_s5(args.solo)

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
