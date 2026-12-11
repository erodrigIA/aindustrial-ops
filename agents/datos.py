"""S4 · E4 · Consultas fijas y parametrizadas sobre los datos de inspección (PostgreSQL de S3), solo lectura.

Las usan las herramientas del agente (consultar_inspeccion, estado_equipos) y tools/informe.py. El modelo nunca
escribe SQL: elige lote o período y estas funciones arman la consulta con parámetros.
Valores configurados (umbral de alerta, intervalo de latido) se leen al consultar, nunca fijos en el código.
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

from agents.db import ENV_FILE, conectar_lectura, leer_env

ZONA = "America/Montevideo"
LATIDOS_PERDIDOS = 3  # caída = 3 latidos perdidos seguidos (3 × intervalo de cada equipo)


class DatosError(Exception):
    """Error de datos con un mensaje claro en español."""


# ---------- configuración leída al consultar ----------
def umbral_alerta(env_file=None) -> dict:
    """NOK_ALERTA_PCT y NOK_ALERTA_MIN de infra/.env (los mismos que usa n8n W3)."""
    f = env_file or ENV_FILE
    env = leer_env(f) if f.exists() else {}
    try:
        return {"pct": float(env.get("NOK_ALERTA_PCT", "")), "min_piezas": int(env.get("NOK_ALERTA_MIN", "0") or 0)}
    except ValueError:
        raise DatosError("NOK_ALERTA_PCT no está configurado en infra/.env") from None


# ---------- período ----------
def periodo(desde: str | None = None, hasta: str | None = None, horas: int = 24) -> tuple[datetime, datetime]:
    """(desde, hasta) con zona. Fechas ISO; sin zona se toman en hora de Montevideo. Por defecto, las últimas `horas`."""
    tz = ZoneInfo(ZONA)

    def leer(s):
        try:
            d = datetime.fromisoformat(s)
        except ValueError:
            raise DatosError(f"fecha no válida: {s!r} (usá AAAA-MM-DD o AAAA-MM-DDTHH:MM)") from None
        return d if d.tzinfo else d.replace(tzinfo=tz)
    fin = leer(hasta) if hasta else datetime.now(timezone.utc)
    ini = leer(desde) if desde else fin - timedelta(hours=horas)
    if ini >= fin:
        raise DatosError("el período está vacío: 'desde' tiene que ser anterior a 'hasta'")
    return ini, fin


def _filas(conn, sql: str, params: dict) -> list[dict]:
    cur = conn.execute(sql, params)
    cols = [c.name for c in cur.description]
    return [dict(zip(cols, f)) for f in cur.fetchall()]


def _conn(conn):
    try:
        return conn or conectar_lectura()
    except Exception as e:  # noqa: BLE001
        raise DatosError(f"no pude conectar a PostgreSQL (localhost:5433): {e.__class__.__name__}") from None


# ---------- inspección ----------
SQL_LOTE = """
SELECT node_id, lot, desde, hasta, piezas, ok, nok, vacias, pct_nok
FROM inspeccion.v_nok_por_lote WHERE lot = %(lote)s ORDER BY desde"""

SQL_PERIODO = """
SELECT node_id, lot,
       min(ts) AT TIME ZONE 'America/Montevideo' AS desde, max(ts) AT TIME ZONE 'America/Montevideo' AS hasta,
       count(*) AS piezas,
       count(*) FILTER (WHERE status = 'OK') AS ok,
       count(*) FILTER (WHERE status = 'NOK') AS nok,
       count(*) FILTER (WHERE status = 'EMPTY') AS vacias,
       round(100.0 * count(*) FILTER (WHERE status = 'NOK')
             / nullif(count(*) FILTER (WHERE status IN ('OK', 'NOK')), 0), 1) AS pct_nok
FROM inspeccion.piezas WHERE ts >= %(desde)s AND ts < %(hasta)s
GROUP BY node_id, lot ORDER BY min(ts)"""

SQL_DETALLE = """
SELECT min(product) AS producto, string_agg(DISTINCT session_id, ', ') AS sesiones,
       string_agg(DISTINCT source, ', ') AS fuentes, string_agg(DISTINCT node_id, ', ') AS nodos
FROM (SELECT coalesce(evento->>'product', evento->'model'->>'product') AS product, session_id, source, node_id
      FROM inspeccion.piezas
      WHERE (%(lote)s::text IS NULL OR lot = %(lote)s) AND ts >= %(desde)s AND ts < %(hasta)s) p"""

SQL_POR_HORA = """
SELECT hora, node_id, lot, piezas, ok, nok, vacias, pct_nok FROM inspeccion.v_nok_por_hora
WHERE (%(lote)s::text IS NULL OR lot = %(lote)s)
  AND hora >= date_trunc('hour', %(desde)s AT TIME ZONE 'America/Montevideo')
  AND hora <  (%(hasta)s AT TIME ZONE 'America/Montevideo')
ORDER BY hora"""

SQL_ALERTAS = """
SELECT hora AT TIME ZONE 'America/Montevideo' AS hora, node_id, lot, piezas, pct_nok, umbral_pct
FROM inspeccion.alertas
WHERE (%(lote)s::text IS NULL OR lot = %(lote)s)
  AND hora >= date_trunc('hour', %(desde)s) AND hora < %(hasta)s
ORDER BY hora"""


def total(grupos: list[dict]) -> dict:
    """Suma OK/NOK/EMPTY de varios grupos y recalcula % NOK = NOK / (OK + NOK) × 100 (sin EMPTY)."""
    ok, nok, vac = (sum(int(g[c] or 0) for g in grupos) for c in ("ok", "nok", "vacias"))
    return {"piezas": ok + nok + vac, "ok": ok, "nok": nok, "vacias": vac,
            "pct_nok": round(100.0 * nok / (ok + nok), 1) if ok + nok else None,
            "pct_ok": round(100.0 * ok / (ok + nok), 1) if ok + nok else None}


def inspeccion(lote: str | None = None, desde: str | None = None, hasta: str | None = None, conn=None) -> dict:
    """Totales, % NOK por hora y alertas de un lote o de un período. Todo por SQL parametrizado."""
    c = _conn(conn)
    try:
        if lote:
            grupos = _filas(c, SQL_LOTE, {"lote": lote})
            if not grupos:
                return {"lote": lote, "sin_datos": True}
            tz = ZoneInfo(ZONA)
            ini = min(g["desde"] for g in grupos).replace(tzinfo=tz)
            fin = max(g["hasta"] for g in grupos).replace(tzinfo=tz) + timedelta(seconds=1)
        else:
            ini, fin = periodo(desde, hasta)
            grupos = _filas(c, SQL_PERIODO, {"desde": ini, "hasta": fin})
            if not grupos:
                return {"lote": None, "desde": ini.isoformat(timespec="seconds"),
                        "hasta": fin.isoformat(timespec="seconds"), "sin_datos": True}
        p = {"lote": lote, "desde": ini, "hasta": fin}
        detalle = _filas(c, SQL_DETALLE, p)[0]
        return {"lote": lote, "desde": ini.isoformat(timespec="seconds"), "hasta": fin.isoformat(timespec="seconds"),
                "umbral": umbral_alerta(), **detalle, "total": total(grupos), "por_lote": grupos,
                "por_hora": _filas(c, SQL_POR_HORA, p), "alertas": _filas(c, SQL_ALERTAS, p)}
    finally:
        if conn is None:
            c.close()


# ---------- equipos ----------
SQL_LATIDOS = """
SELECT node_id, ts, status, (evento->>'hb_s')::numeric AS hb_s FROM inspeccion.latidos
WHERE ts >= %(desde)s AND ts < %(hasta)s ORDER BY node_id, ts"""


def caidas(latidos: list[dict], hasta: datetime | None = None) -> list[dict]:
    """Caídas de UN equipo: latido 'offline', o más de 3 × hb_s sin latido. hb_s viene en cada latido; uno sin hb_s
    usa el último conocido, y sin ninguno no se juzga el hueco. latidos: [{ts, status, hb_s}] ordenados por ts.
    hasta: fin del período (cuenta también el hueco del final)."""
    out, previo, hb = [], None, None
    for la in latidos:
        if previo is not None and hb and previo.get("status") != "offline":
            corte = LATIDOS_PERDIDOS * hb
            hueco = (la["ts"] - previo["ts"]).total_seconds()
            if hueco > corte:
                out.append({"desde": previo["ts"], "hasta": la["ts"], "segundos": round(hueco),
                            "motivo": f"{LATIDOS_PERDIDOS} latidos perdidos (más de {corte:g} s sin latido)"})
        if la.get("status") == "offline":
            out.append({"desde": la["ts"], "hasta": None, "segundos": None, "motivo": "offline"})
        if la.get("hb_s"):
            hb = float(la["hb_s"])
        previo = la
    if previo is not None and hb and hasta is not None and previo.get("status") != "offline":
        hueco = (hasta - previo["ts"]).total_seconds()
        if hueco > LATIDOS_PERDIDOS * hb:
            out.append({"desde": previo["ts"], "hasta": None, "segundos": round(hueco),
                        "motivo": f"sin latidos hasta el fin del período (más de {LATIDOS_PERDIDOS * hb:g} s)"})
    return out


def resumen_equipo(equipo: str, latidos: list[dict], hasta: datetime) -> dict:
    """Intervalo leído de los latidos, corte de caída = 3 × intervalo, y caídas del período."""
    hbs = [float(la["hb_s"]) for la in latidos if la.get("hb_s")]
    hb = hbs[-1] if hbs else None

    def iso(d):
        return d.isoformat(timespec="seconds") if d else None
    return {"equipo": equipo, "latidos": len(latidos), "intervalo_s": hb,
            "corte_caida_s": LATIDOS_PERDIDOS * hb if hb else None,
            "regla": (f"caída: {LATIDOS_PERDIDOS} latidos = {LATIDOS_PERDIDOS * hb:g} s" if hb
                      else "sin intervalo de latido conocido"),
            "ultimo_latido": iso(latidos[-1]["ts"]) if latidos else None,
            "caidas": [{**c, "desde": iso(c["desde"]), "hasta": iso(c["hasta"])} for c in caidas(latidos, hasta)]}


def equipos_nodo(desde: str | None = None, hasta: str | None = None, conn=None) -> list[dict]:
    """Latidos y caídas de los nodos de inspección (inspeccion.latidos) en el período."""
    ini, fin = periodo(desde, hasta)
    c = _conn(conn)
    try:
        filas = _filas(c, SQL_LATIDOS, {"desde": ini, "hasta": fin})
    finally:
        if conn is None:
            c.close()
    por_nodo: dict[str, list] = {}
    for f in filas:
        por_nodo.setdefault(f["node_id"], []).append(f)
    return [resumen_equipo(n, ls, min(fin, datetime.now(timezone.utc))) for n, ls in por_nodo.items()]
