"""S4 · E4 · T12 · Informe de inspección de un lote o de un período (formato: docs/calidad/formato_informe.md).

Uso:
  .venv\\Scripts\\python tools\\informe.py --lote SCR-261209-01 [--idioma es|en]
  .venv\\Scripts\\python tools\\informe.py --desde 2026-12-09T14:00 --hasta 2026-12-09T15:00

- Todos los números salen por SQL: PostgreSQL de S3 (usuario de solo lectura) y BigQuery (temp/hum de sim-th01 y
  latidos del KNOT). Si BigQuery no responde, esas filas dicen "sin datos" y el informe sigue.
- Valores configurados leídos al generar: umbral NOK_ALERTA_PCT (infra/.env) e intervalo de latido de cada equipo
  (viene en cada latido); corte de caída = 3 × intervalo. El informe los muestra.
- Claude se llama UNA vez (RAG_MODELO, Haiku por defecto) y redacta solo el Diagnóstico y las Recomendaciones, con
  los números del informe y trozos del manual, citando las fuentes. No calcula ni inventa números.
- Guarda una fila en inspeccion.informes y el PDF (y el .md) en data/informes/ (fuera de git).
- Idioma: el de la pantalla, español o inglés (--idioma).
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
from datetime import datetime
from pathlib import Path
from xml.sax.saxutils import escape
from zoneinfo import ZoneInfo

os.environ.setdefault("HF_HUB_DISABLE_PROGRESS_BARS", "1")
os.environ.setdefault("HF_HUB_VERBOSITY", "error")
os.environ.setdefault("TRANSFORMERS_VERBOSITY", "error")
os.environ.setdefault("HF_HUB_DISABLE_SYMLINKS_WARNING", "1")

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from agents import datos, rag, trazas  # noqa: E402

CARPETA = ROOT / "data" / "informes"
TZ = ZoneInfo(datos.ZONA)

T = {
    "es": {"titulo": "Informe de inspección", "lote": "Lote", "periodo": "Período", "nodo": "Nodo",
           "pct_nok": "% NOK", "alertas": "Alertas", "caidas": "Caídas", "causa": "Causa probable",
           "hacer": "Qué hacer", "supera": "SUPERA EL UMBRAL", "dentro": "DENTRO DEL UMBRAL", "umbral": "umbral",
           "s1": "1. Datos generales", "s2": "2. Resultados y mediciones", "s3": "3. Eventos",
           "s4": "4. Diagnóstico", "s5": "5. Recomendaciones",
           "fecha": "Fecha", "producto": "Producto", "tarea": "Tarea", "tarea_v": "Inspección de tornillos",
           "sesion": "Sesión", "fuente": "Cámara o fuente", "knot": "KNOT y sensor", "gcp": "Datos en GCP",
           "si_bq": "Sí (BigQuery)", "sin_datos": "sin datos", "sin_sensor": "sin datos del sensor",
           "control": "Control", "valor": "Valor", "origen": "De dónde sale",
           "piezas": "Piezas analizadas", "pct": "% OK / % NOK", "temp": "Temperatura (mín / máx / prom)",
           "hum": "Humedad (mín / máx / prom)", "por_hora": "% NOK por hora", "hora": "Hora",
           "alerta": "ALERTA", "sin_alertas": "Sin alertas", "sin_caidas": "Sin caídas",
           "equipo": "Equipo", "desde": "Desde", "hasta": "Hasta", "duracion": "Duración", "motivo": "Motivo",
           "n_alertas": "{n} alerta{s} de NOK alto", "n_caidas": "{n} caída{s}", "que_paso": "Qué pasó",
           "causas": "Posibles causas", "decision": "El informe no libera ni bloquea lotes: la decisión es del "
                                                    "jefe de calidad.", "pie": "Informe de inspección · aindustrial-ops (PoC)"},
    "en": {"titulo": "Inspection report", "lote": "Lot", "periodo": "Period", "nodo": "Node",
           "pct_nok": "% NOK", "alertas": "Alerts", "caidas": "Outages", "causa": "Probable cause",
           "hacer": "What to do", "supera": "ABOVE THRESHOLD", "dentro": "WITHIN THRESHOLD", "umbral": "threshold",
           "s1": "1. General data", "s2": "2. Results and measurements", "s3": "3. Events",
           "s4": "4. Diagnosis", "s5": "5. Recommendations",
           "fecha": "Date", "producto": "Product", "tarea": "Task", "tarea_v": "Screw inspection",
           "sesion": "Session", "fuente": "Camera or source", "knot": "KNOT and sensor", "gcp": "Data in GCP",
           "si_bq": "Yes (BigQuery)", "sin_datos": "no data", "sin_sensor": "no sensor data",
           "control": "Check", "valor": "Value", "origen": "Source",
           "piezas": "Pieces inspected", "pct": "% OK / % NOK", "temp": "Temperature (min / max / avg)",
           "hum": "Humidity (min / max / avg)", "por_hora": "% NOK per hour", "hora": "Hour",
           "alerta": "ALERT", "sin_alertas": "No alerts", "sin_caidas": "No outages",
           "equipo": "Device", "desde": "From", "hasta": "To", "duracion": "Duration", "motivo": "Reason",
           "n_alertas": "{n} high-NOK alert{s}", "n_caidas": "{n} outage{s}", "que_paso": "What happened",
           "causas": "Possible causes", "decision": "This report does not release or block lots: the quality "
                                                   "manager decides.", "pie": "Inspection report · aindustrial-ops (PoC)"},
}
SECCIONES_IA = ["QUE_PASO", "CAUSAS", "RECOMENDACIONES", "CAUSA_PROBABLE", "QUE_HACER"]


MAX_TOKENS_INFORME = 2000  # 5 secciones cortas; holgura para no cortar
# Modelos que aceptan thinking disabled con esfuerzo low (Opus 5.5 y Sonnet 5.5 lo rechazan con 400).
SIN_PENSAR = {"claude-haiku-5-5", "claude-opus-5", "claude-sonnet-5"}


class InformeError(Exception):
    """Error al armar el informe, en español."""


# ---------- formato ----------
def num(v, idioma: str, dec: int = 1, unidad: str = "") -> str:
    if v is None:
        return T[idioma]["sin_datos"]
    s = f"{float(v):.{dec}f}" if dec else f"{int(v)}"
    return (s.replace(".", ",") if idioma == "es" else s) + unidad


def hora(v, fmt: str = "%H:%M") -> str:
    if v is None:
        return "—"
    d = datetime.fromisoformat(v) if isinstance(v, str) else v
    return (d.astimezone(TZ) if d.tzinfo else d).strftime(fmt)


def cuenta(t: dict, clave: str, n: int) -> str:
    """'1 caída', '3 caídas' o 'Sin caídas' (igual para alertas), en el idioma del informe."""
    if not n:
        return t[f"sin_{clave}"]
    return t[f"n_{clave}"].format(n=n, s="" if n == 1 else "s")


def duracion(seg) -> str:
    if seg is None:
        return "—"
    m, s = divmod(int(seg), 60)
    h, m = divmod(m, 60)
    return f"{h} h {m:02d} min" if h else (f"{m} min {s:02d} s" if m else f"{s} s")


def nombre_producto(codigo: str | None, idioma: str) -> str | None:
    """'screws' → 'Tornillos' / 'Screws', de recipes/<codigo>.yaml."""
    if not codigo:
        return None
    receta = ROOT / "recipes" / f"{codigo}.yaml"
    if receta.exists():
        import yaml
        return ((yaml.safe_load(receta.read_text(encoding="utf-8")) or {}).get("name") or {}).get(idioma, codigo)
    return codigo


# ---------- datos (todo por SQL) ----------
def recolectar(lote: str | None = None, desde: str | None = None, hasta: str | None = None) -> dict:
    """Números del informe: inspección (PostgreSQL), equipos (PostgreSQL + BigQuery) y sensor (BigQuery)."""
    from agents import bq
    insp = datos.inspeccion(lote=lote, desde=desde, hasta=hasta)
    if insp.get("sin_datos"):
        raise InformeError(f"no hay piezas para {'el lote ' + lote if lote else 'ese período'}")
    ini, fin = datetime.fromisoformat(insp["desde"]), datetime.fromisoformat(insp["hasta"])
    equipos = datos.equipos_nodo(ini.isoformat(), fin.isoformat())
    bq_ok = False
    try:
        equipos.append(datos.resumen_equipo(bq.KNOT, bq.latidos(ini, fin), fin))
        bq_ok = True
    except bq.BQError as e:
        equipos.append({"equipo": bq.KNOT, "sin_datos": str(e)})
    try:
        sensor = bq.sensor(ini, fin)
        bq_ok = True
    except bq.BQError as e:
        sensor = {"sensor": bq.SENSOR, "sin_datos": True, "error": str(e)}
    return {**insp, "equipos": equipos, "sensor": sensor, "en_gcp": bq_ok}


def caidas_totales(d: dict) -> int:
    return sum(len(e.get("caidas", [])) for e in d["equipos"])


# ---------- Claude: una llamada para Diagnóstico y Recomendaciones ----------
SYSTEM = (
    "Sos el asistente de calidad de aindustrial-ops (inspección visual de tornillos). Redactás SOLO el diagnóstico "
    "y las recomendaciones de un informe de inspección. Los números salen SOLO del bloque DATOS: copialos tal cual, "
    "nunca inventes, estimes ni recalcules un número. Las causas y las acciones salen SOLO de los DOCUMENTOS (manual "
    "de calidad); citá cada una con su fuente entre corchetes, así: [archivo · sección]. Las causas son hipótesis "
    "para revisar. No repitas la misma idea. Si algo no está en los datos ni en los documentos, no lo supongas."
)

PEDIDO = """Escribí en {lengua}, breve, con EXACTAMENTE estos 5 títulos y nada antes del primero:
### QUE_PASO
(2 o 3 oraciones con los números de DATOS: % NOK y umbral, horas con alerta, caídas. Sin citas: estos números salen de la base, no del manual.)
### CAUSAS
(2 a 4 viñetas "- " con posibles causas según el manual y las condiciones del período, cada una con su cita.)
### RECOMENDACIONES
(3 a 5 viñetas "- " con los pasos del manual y a quién avisar, cada una con su cita.)
### CAUSA_PROBABLE
(una sola oración, sin citas)
### QUE_HACER
(una sola oración, sin citas)

DATOS:
{datos}

DOCUMENTOS:
{docs}"""


def datos_para_claude(d: dict) -> dict:
    """Solo lo que el modelo necesita (los mismos números que van al informe)."""
    return {"lote": d.get("lote"), "desde": d["desde"], "hasta": d["hasta"], "total": d["total"],
            "umbral_pct": d["umbral"]["pct"],
            "por_hora": [{"hora": hora(h["hora"]), "piezas": h["piezas"], "pct_nok": h["pct_nok"]} for h in d["por_hora"]],
            "alertas": [{"hora": hora(a["hora"]), "pct_nok": a["pct_nok"]} for a in d["alertas"]],
            "caidas": caidas_totales(d),
            "sensor": {k: v for k, v in d["sensor"].items() if k != "error"}}


def trozos_manual() -> list[dict]:
    vistos, out = set(), []
    for q in ("qué hacer si un lote tiene NOK alto y a quién avisar", "defectos típicos de un tornillo y sus causas"):
        for t in rag.buscar(q, k=rag.K_POR_DEFECTO):
            clave = (t["fuente"], t["titulo"])
            if clave not in vistos:
                vistos.add(clave)
                out.append(t)
    return out


def pedido(d: dict, trozos: list[dict], idioma: str, modelo: str) -> dict:
    docs = "\n\n".join(f"[{t['fuente']} · {t['titulo']}]\n{t['texto']}" for t in trozos)
    texto = PEDIDO.format(lengua="español" if idioma == "es" else "inglés (English)",
                          datos=json.dumps(datos_para_claude(d), ensure_ascii=False, default=str), docs=docs)
    p = {"model": modelo, "max_tokens": MAX_TOKENS_INFORME,
         "system": [{"type": "text", "text": SYSTEM, "cache_control": {"type": "ephemeral"}}],
         "messages": [{"role": "user", "content": texto}]}
    if modelo in rag.CON_EFFORT:
        # Haiku 5.5 piensa por defecto y con 1000 tokens no llegaba a escribir el texto.
        # Acá todo está en DATOS: sin pensamiento (permitido con esfuerzo high o menor).
        p["output_config"] = {"effort": rag.EFFORT}
    if modelo in SIN_PENSAR:
        p["thinking"] = {"type": "disabled"}
    return p


def parsear(texto: str) -> dict:
    """Las 5 partes de la respuesta de Claude. Una que falte queda vacía."""
    partes = dict.fromkeys(SECCIONES_IA, "")
    for m in re.finditer(r"^###\s*(\w+)\s*\n(.*?)(?=^###\s*\w+\s*$|\Z)", texto, re.S | re.M):
        if m.group(1).upper() in partes:
            partes[m.group(1).upper()] = m.group(2).strip()
    # Los números de SQL no llevan cita del manual: se quitan si Claude las puso igual.
    for clave in ("QUE_PASO", "CAUSA_PROBABLE", "QUE_HACER"):
        partes[clave] = re.sub(r"[ \t]*\[[^\]\n]*·[^\]\n]*\]", "", partes[clave]).strip()
    return partes


def vinetas(texto: str) -> list[str]:
    return [re.sub(r"^[-*•]\s*", "", ln).strip() for ln in texto.splitlines() if ln.strip()]


def redactar(d: dict, idioma: str, client=None, modelo: str | None = None, trozos=None) -> dict:
    modelo = modelo or rag.modelo_configurado()
    trozos = trozos_manual() if trozos is None else trozos
    usados = [f"{t['fuente']} · {t['titulo']}" for t in trozos]
    r, uso = rag.llamar_y_registrar(client or rag._cliente(), pedido(d, trozos, idioma, modelo), "informe.redactar",
                                    metadata={"lote": d.get("lote"), "idioma": idioma, "trozos": usados})
    texto = "".join(getattr(b, "text", "") for b in r.content if getattr(b, "type", "") == "text")
    if not texto.strip():
        raise InformeError(f"Claude no devolvió texto (motivo: {r.stop_reason}). No se guarda el informe.")
    if r.stop_reason == "max_tokens":
        raise InformeError(f"El análisis quedó cortado ({MAX_TOKENS_INFORME} tokens). No se guarda el informe.")
    return {**parsear(texto), **uso, "trozos": usados}


# ---------- armado ----------
def resumen(d: dict, ia: dict) -> dict:
    """Campos de la tabla Resumen (van también a inspeccion.informes.resumen)."""
    pct, umbral = d["total"]["pct_nok"], d["umbral"]["pct"]
    return {"lote": d.get("lote"), "desde": d["desde"], "hasta": d["hasta"], "nodos": d.get("nodos"),
            "pct_nok": pct, "umbral_pct": umbral, "supera_umbral": pct is not None and pct > umbral,
            "alertas": len(d["alertas"]), "caidas": caidas_totales(d),
            "causa_probable": ia.get("CAUSA_PROBABLE", ""), "que_hacer": ia.get("QUE_HACER", "")}


def filas_generales(d: dict, idioma: str) -> list[tuple[str, str]]:
    t = T[idioma]
    s = d["sensor"]
    return [(t["fecha"], hora(d["desde"], "%d/%m/%Y")),
            (t["periodo"], f"{hora(d['desde'])} – {hora(d['hasta'])}"),
            (t["producto"], nombre_producto(d.get("producto"), idioma) or t["sin_datos"]),
            (t["lote"], d.get("lote") or ", ".join(sorted({g["lot"] or "—" for g in d["por_lote"]}))),
            (t["tarea"], t["tarea_v"]), (t["sesion"], d.get("sesiones") or t["sin_datos"]),
            (t["nodo"], d.get("nodos") or t["sin_datos"]), (t["fuente"], d.get("fuentes") or t["sin_datos"]),
            (t["knot"], f"knot-01 · {s.get('sensor', 'sim-th01')}"),
            (t["gcp"], t["si_bq"] if d["en_gcp"] else t["sin_datos"])]


def filas_resultados(d: dict, idioma: str) -> list[tuple[str, str, str]]:
    t, tot, s = T[idioma], d["total"], d["sensor"]
    sens = t["sin_sensor"]
    if not s.get("sin_datos"):
        sens = None
    return [(t["piezas"], num(tot["piezas"], idioma, 0), "inspeccion.piezas"),
            ("OK", num(tot["ok"], idioma, 0), "status = 'OK'"),
            ("NOK", num(tot["nok"], idioma, 0), "status = 'NOK'"),
            ("EMPTY", num(tot["vacias"], idioma, 0), "status = 'EMPTY'"),
            (t["pct"], f"{num(tot['pct_ok'], idioma, 1, ' %')} / {num(tot['pct_nok'], idioma, 1, ' %')}",
             "NOK / (OK + NOK) × 100"),
            (t["temp"], sens or " / ".join(num(s[k], idioma, 1) for k in ("temp_min", "temp_max", "temp_prom")) + " °C",
             "sim-th01 · BigQuery"),
            (t["hum"], sens or " / ".join(num(s[k], idioma, 1) for k in ("hum_min", "hum_max", "hum_prom")) + " %",
             "sim-th01 · BigQuery")]


def armar_md(d: dict, ia: dict, idioma: str = "es") -> str:
    t, r = T[idioma], resumen(d, ia)
    u = num(r["umbral_pct"], idioma, 0, " %")
    etiqueta = t["supera"] if r["supera_umbral"] else t["dentro"]
    L = [f"# {t['titulo']}", "",
         f"{t['lote']} **{d.get('lote') or '—'}** · {hora(d['desde'], '%d/%m/%Y')} · "
         f"**{hora(d['desde'])} – {hora(d['hasta'])}** · {t['nodo']} **{d.get('nodos') or '—'}**", "",
         "| | |", "|---|---|",
         f"| {t['pct_nok']} | {num(r['pct_nok'], idioma, 1, ' %')} · {etiqueta} ({t['umbral']} {u}) |",
         f"| {t['alertas']} | {cuenta(t, 'alertas', r['alertas'])} |",
         f"| {t['caidas']} | {cuenta(t, 'caidas', r['caidas'])} |",
         f"| {t['causa']} | {r['causa_probable'] or '—'} |", f"| {t['hacer']} | {r['que_hacer'] or '—'} |", "",
         f"## {t['s1']}", "", "| | |", "|---|---|"]
    L += [f"| {k} | {v} |" for k, v in filas_generales(d, idioma)]
    L += ["", f"## {t['s2']}", "", f"| {t['control']} | {t['valor']} | {t['origen']} |", "|---|---:|---|"]
    L += [f"| {a} | {b} | `{c}` |" for a, b, c in filas_resultados(d, idioma)]
    L += ["", f"### {t['por_hora']} ({t['umbral']} {u})", "", f"| {t['hora']} | {t['piezas']} | % NOK |", "|---|---:|---:|"]
    for h in d["por_hora"]:
        marca = f" · {t['alerta']}" if h["pct_nok"] is not None and h["pct_nok"] > r["umbral_pct"] else ""
        L.append(f"| {hora(h['hora'])} | {h['piezas']} | {num(h['pct_nok'], idioma, 1, ' %')}{marca} |")
    L += ["", f"## {t['s3']}", "", f"### {t['alertas']}", ""]
    if d["alertas"]:
        L += [f"| {t['hora']} | {t['lote']} | {t['piezas']} | % NOK | {t['umbral']} |", "|---|---|---:|---:|---:|"]
        L += [f"| {hora(a['hora'])} | {a['lot'] or '—'} | {a['piezas']} | {num(a['pct_nok'], idioma, 1, ' %')} | "
              f"{num(a['umbral_pct'], idioma, 0, ' %')} |" for a in d["alertas"]]
    else:
        L.append(t["sin_alertas"])
    L += ["", f"### {t['caidas']}", ""]
    for e in d["equipos"]:
        if e.get("sin_datos"):
            L.append(f"- **{e['equipo']}**: {t['sin_datos']}")
            continue
        L.append(f"- **{e['equipo']}** ({e['regla']}): "
                 + cuenta(t, "caidas", len(e["caidas"])))
        L += [f"  - {hora(c['desde'])} – {hora(c['hasta'])} · {duracion(c['segundos'])} · {c['motivo']}"
              for c in e["caidas"][:10]]
    L += ["", f"## {t['s4']}", "", f"**{t['que_paso']}.** {ia.get('QUE_PASO', '')}", "",
          f"**{t['causas']}:**", ""] + [f"- {x}" for x in vinetas(ia.get("CAUSAS", ""))]
    L += ["", f"## {t['s5']}", ""] + [f"{i}. {x}" for i, x in enumerate(vinetas(ia.get("RECOMENDACIONES", "")), 1)]
    L += ["", f"> {t['decision']}", "", "---", f"{t['pie']} · {ia.get('modelo', '')}"]
    return "\n".join(L) + "\n"


# ---------- PDF ----------
def _p(texto: str, estilo):
    from reportlab.platypus import Paragraph
    t = escape(str(texto))
    t = re.sub(r"\[([^\]]+)\]", r'<font color="#2563eb" size="7.5">[\1]</font>', t)
    t = re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", t)
    return Paragraph(t, estilo)


def armar_pdf(d: dict, ia: dict, ruta: Path, idioma: str = "es") -> Path:
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import ParagraphStyle
    from reportlab.lib.units import mm
    from reportlab.platypus import HRFlowable, ListFlowable, SimpleDocTemplate, Spacer, Table, TableStyle

    t, r = T[idioma], resumen(d, ia)
    navy, azul, violeta = (colors.HexColor(c) for c in ("#0f1a3d", "#2563eb", "#4f46e5"))
    cab, linea = colors.HexColor("#eef2fb"), colors.HexColor("#e3e7ef")
    base = ParagraphStyle("b", fontName="Helvetica", fontSize=9, leading=12, textColor=navy)
    neg = ParagraphStyle("n", parent=base, fontName="Helvetica-Bold")
    tit = ParagraphStyle("t", parent=base, fontName="Helvetica-Bold", fontSize=20, leading=24)
    h2 = ParagraphStyle("h2", parent=base, fontName="Helvetica-Bold", fontSize=13, leading=16, spaceBefore=12)
    h3 = ParagraphStyle("h3", parent=neg, fontSize=10, spaceBefore=6, spaceAfter=3)

    def tabla(filas, anchos, encabezado=False):
        tb = Table([[c if not isinstance(c, str) else _p(c, base) for c in f] for f in filas], colWidths=anchos,
                   hAlign="LEFT")
        est = [("VALIGN", (0, 0), (-1, -1), "TOP"), ("LINEBELOW", (0, 0), (-1, -1), 0.4, linea),
               ("TOPPADDING", (0, 0), (-1, -1), 3), ("BOTTOMPADDING", (0, 0), (-1, -1), 3)]
        if encabezado:
            est += [("BACKGROUND", (0, 0), (-1, 0), cab)]
        tb.setStyle(TableStyle(est))
        return tb

    def seccion(texto):
        return [_p(texto, h2), HRFlowable(width="100%", thickness=1.5, color=violeta, spaceAfter=6)]

    u = num(r["umbral_pct"], idioma, 0, " %")
    tag = (f'<font color="#b42318"><b>{t["supera"]}</b></font>' if r["supera_umbral"]
           else f'<font color="#127a3a"><b>{t["dentro"]}</b></font>')
    from reportlab.platypus import Paragraph
    h = [_p(t["titulo"], tit),
         _p(f"{t['lote']} **{d.get('lote') or '—'}** · {hora(d['desde'], '%d/%m/%Y')} · "
            f"**{hora(d['desde'])} – {hora(d['hasta'])}** · {t['nodo']} **{d.get('nodos') or '—'}**", base),
         HRFlowable(width="100%", thickness=2.5, color=violeta, spaceBefore=4, spaceAfter=8)]
    filas_res = [[_p(t["pct_nok"], neg), Paragraph(f"{escape(num(r['pct_nok'], idioma, 1, ' %'))}  {tag}  "
                                                    f'<font size="8" color="#5a6478">{t["umbral"]} {u}</font>', base)],
                 [_p(t["alertas"], neg), cuenta(t, "alertas", r["alertas"])],
                 [_p(t["caidas"], neg), cuenta(t, "caidas", r["caidas"])],
                 [_p(t["causa"], neg), r["causa_probable"] or "—"], [_p(t["hacer"], neg), r["que_hacer"] or "—"]]
    h += [tabla(filas_res, [38 * mm, 132 * mm])]

    h += seccion(t["s1"])
    g = filas_generales(d, idioma)
    pares = [[_p(g[i][0], neg), g[i][1], _p(g[i + 1][0], neg), g[i + 1][1]] for i in range(0, len(g), 2)]
    h += [tabla(pares, [30 * mm, 55 * mm, 30 * mm, 55 * mm])]

    h += seccion(t["s2"])
    h += [tabla([[_p(t["control"], neg), _p(t["valor"], neg), _p(t["origen"], neg)]]
                + [[a, b, c] for a, b, c in filas_resultados(d, idioma)], [55 * mm, 55 * mm, 60 * mm], True)]
    h += [_p(f"{t['por_hora']} ({t['umbral']} {u})", h3)]
    filas_h = [[_p(t["hora"], neg), _p(t["piezas"], neg), _p("% NOK", neg)]]
    for x in d["por_hora"]:
        alto = x["pct_nok"] is not None and x["pct_nok"] > r["umbral_pct"]
        filas_h.append([hora(x["hora"]), str(x["piezas"]), Paragraph(escape(num(x["pct_nok"], idioma, 1, " %")) + (
            f'  <font color="#b42318"><b>{t["alerta"]}</b></font>' if alto else ""), base)])
    h += [tabla(filas_h, [30 * mm, 30 * mm, 50 * mm], True)]

    h += seccion(t["s3"])
    h += [_p(t["alertas"], h3)]
    if d["alertas"]:
        h += [tabla([[_p(x, neg) for x in (t["hora"], t["lote"], t["piezas"], "% NOK", t["umbral"])]]
                    + [[hora(a["hora"]), a["lot"] or "—", str(a["piezas"]), num(a["pct_nok"], idioma, 1, " %"),
                        num(a["umbral_pct"], idioma, 0, " %")] for a in d["alertas"]],
                    [25 * mm, 45 * mm, 25 * mm, 30 * mm, 25 * mm], True)]
    else:
        h += [_p(t["sin_alertas"], base)]
    h += [_p(t["caidas"], h3)]
    for e in d["equipos"]:
        if e.get("sin_datos"):
            h += [_p(f"**{e['equipo']}**: {t['sin_datos']}", base)]
            continue
        h += [_p(f"**{e['equipo']}** ({e['regla']}): "
                 + cuenta(t, "caidas", len(e["caidas"])), base)]
        if e["caidas"]:
            h += [tabla([[_p(x, neg) for x in (t["desde"], t["hasta"], t["duracion"], t["motivo"])]]
                        + [[hora(c["desde"]), hora(c["hasta"]), duracion(c["segundos"]), c["motivo"]]
                           for c in e["caidas"][:10]], [25 * mm, 25 * mm, 30 * mm, 90 * mm], True)]

    h += seccion(t["s4"])
    h += [_p(f"**{t['que_paso']}.** {ia.get('QUE_PASO', '')}", base), Spacer(1, 4), _p(f"**{t['causas']}:**", base)]
    h += [ListFlowable([_p(x, base) for x in vinetas(ia.get("CAUSAS", ""))], bulletType="bullet", leftIndent=12)]
    h += seccion(t["s5"])
    h += [ListFlowable([_p(x, base) for x in vinetas(ia.get("RECOMENDACIONES", ""))], bulletType="1", leftIndent=14)]
    caja = Table([[_p(t["decision"], base)]], colWidths=[170 * mm])
    caja.setStyle(TableStyle([("BOX", (0, 0), (-1, -1), 0.6, azul), ("BACKGROUND", (0, 0), (-1, -1), cab)]))
    h += [Spacer(1, 8), caja, Spacer(1, 10), _p(f"{t['pie']} · {ia.get('modelo', '')}",
                                                ParagraphStyle("pie", parent=base, fontSize=7.5,
                                                               textColor=colors.HexColor("#5a6478")))]
    ruta.parent.mkdir(parents=True, exist_ok=True)
    SimpleDocTemplate(str(ruta), pagesize=A4, leftMargin=20 * mm, rightMargin=20 * mm, topMargin=18 * mm,
                      bottomMargin=18 * mm, title=t["titulo"]).build(h)
    return ruta


# ---------- guardar ----------
SQL_GUARDAR = """
INSERT INTO inspeccion.informes (lote, desde, hasta, resumen, texto_md, ruta_pdf, idioma, modelo, costo_usd)
VALUES (%(lote)s, %(desde)s, %(hasta)s, %(resumen)s, %(texto_md)s, %(ruta_pdf)s, %(idioma)s, %(modelo)s, %(costo)s)
RETURNING id"""


def guardar(d: dict, ia: dict, md: str, pdf: Path, idioma: str, conn=None) -> int:
    from psycopg.types.json import Jsonb
    from agents.db import conectar
    c = conn or conectar()
    try:
        return c.execute(SQL_GUARDAR, {"lote": d.get("lote"), "desde": d["desde"], "hasta": d["hasta"],
                                       "resumen": Jsonb(resumen(d, ia)), "texto_md": md,
                                       "ruta_pdf": pdf.relative_to(ROOT).as_posix(), "idioma": idioma,
                                       "modelo": ia.get("modelo"), "costo": ia.get("costo_usd")}).fetchone()[0]
    finally:
        if conn is None:
            c.close()


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser(description="Informe de inspección de un lote o un período")
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--lote")
    g.add_argument("--desde", help="AAAA-MM-DDTHH:MM (hora de Montevideo)")
    ap.add_argument("--hasta", help="AAAA-MM-DDTHH:MM (con --desde)")
    ap.add_argument("--idioma", choices=["es", "en"], default="es", help="idioma de la pantalla (default es)")
    args = ap.parse_args()
    pide = {"lote": args.lote, "desde": args.desde, "hasta": args.hasta, "idioma": args.idioma}
    try:
        with trazas.observacion("informe", "chain", input=pide) as obs:
            d = recolectar(lote=args.lote, desde=args.desde, hasta=args.hasta)
            ia = redactar(d, args.idioma)
            md = armar_md(d, ia, args.idioma)
            nombre = f"informe_{(args.lote or 'periodo')}_{datetime.now(TZ):%Y%m%d_%H%M%S}"
            CARPETA.mkdir(parents=True, exist_ok=True)
            (CARPETA / f"{nombre}.md").write_text(md, encoding="utf-8", newline="\n")
            pdf = armar_pdf(d, ia, CARPETA / f"{nombre}.pdf", args.idioma)
            informe_id = guardar(d, ia, md, pdf, args.idioma)
            r = resumen(d, ia)
            obs.update(output={**r, "informe_id": informe_id, "pdf": pdf.relative_to(ROOT).as_posix()},
                       metadata={"costo_usd": ia["costo_usd"], "trozos": ia["trozos"]})
    except (InformeError, datos.DatosError, rag.RagError) as e:
        print(f"ERROR: {e}", file=sys.stderr)
        trazas.enviar()
        return 1
    print(f"Informe #{informe_id} · {r['lote'] or 'período'} · {hora(r['desde'], '%d/%m/%Y %H:%M')} – {hora(r['hasta'])}")
    print(f"  % NOK {num(r['pct_nok'], args.idioma, 1, ' %')} ({'supera' if r['supera_umbral'] else 'dentro de'} "
          f"el umbral de {num(r['umbral_pct'], args.idioma, 0, ' %')}) · alertas {r['alertas']} · caídas {r['caidas']}")
    print(f"  causa probable: {r['causa_probable']}")
    print(f"  qué hacer: {r['que_hacer']}")
    print(f"  PDF: {pdf.relative_to(ROOT).as_posix()} · costo US$ {ia['costo_usd'] or 0:.5f} · {ia['modelo']}")
    enlace = trazas.url(obs.trace_id) if trazas.enviar() else None
    print(f"  traza: {enlace or 'sin traza (Langfuse no disponible)'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
