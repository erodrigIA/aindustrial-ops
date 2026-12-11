"""S4 · E4 · T11 · Agente, consultas fijas y caídas, sin Claude, sin base y sin BigQuery."""
import json
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace as NS

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from agents import agente, datos, rag  # noqa: E402

T0 = datetime(2026, 12, 10, 12, 0, tzinfo=timezone.utc)


def lat(seg, status="online", hb=30):
    return {"ts": T0 + timedelta(seconds=seg), "status": status, "hb_s": hb}


# ---------- caídas: 3 latidos perdidos según el intervalo de cada equipo ----------
def test_caida_a_los_3_latidos_del_intervalo_de_cada_equipo():
    # pc-01 cada 30 s: un hueco de 85 s no es caída, uno de 95 s sí (3 × 30 = 90 s)
    assert datos.caidas([lat(0), lat(85)]) == []
    c = datos.caidas([lat(0), lat(85), lat(180)])
    assert len(c) == 1 and c[0]["segundos"] == 95 and "90 s" in c[0]["motivo"]
    # KNOT cada 60 s: 150 s no es caída, 200 s sí (3 × 60 = 180 s)
    assert datos.caidas([lat(0, hb=60), lat(150, hb=60)]) == []
    assert len(datos.caidas([lat(0, hb=60), lat(200, hb=60)])) == 1


def test_offline_es_caida_y_el_intervalo_se_lee_del_latido():
    c = datos.caidas([lat(0), lat(30, status="offline"), lat(600)])
    assert [x["motivo"] for x in c] == ["offline"]  # el hueco después del offline no se cuenta dos veces
    # sin hb_s en ningún latido no se juzga el hueco
    assert datos.caidas([lat(0, hb=None), lat(900, hb=None)]) == []
    # un latido sin hb_s usa el último conocido
    assert len(datos.caidas([lat(0, hb=30), lat(30, hb=None), lat(200, hb=None)])) == 1


def test_hueco_al_final_del_periodo_y_resumen_con_la_regla():
    r = datos.resumen_equipo("pc-01", [lat(0), lat(30)], hasta=T0 + timedelta(seconds=500))
    assert r["intervalo_s"] == 30 and r["corte_caida_s"] == 90 and r["regla"] == "caída: 3 latidos = 90 s"
    assert len(r["caidas"]) == 1 and "fin del período" in r["caidas"][0]["motivo"]


def test_total_recalcula_pct_nok_sin_empty():
    t = datos.total([{"ok": 39, "nok": 219, "vacias": 0}, {"ok": 1, "nok": 1, "vacias": 5}])
    assert t == {"piezas": 265, "ok": 40, "nok": 220, "vacias": 5, "pct_nok": 84.6, "pct_ok": 15.4}
    assert datos.total([{"ok": 0, "nok": 0, "vacias": 3}])["pct_nok"] is None


def test_periodo_y_umbral_leido_del_env(tmp_path):
    ini, fin = datos.periodo("2026-12-09T14:00", "2026-12-09T15:00")
    assert ini.utcoffset() == timedelta(hours=-3) and (fin - ini) == timedelta(hours=1)
    with pytest.raises(datos.DatosError):
        datos.periodo("2026-12-09T15:00", "2026-12-09T14:00")
    with pytest.raises(datos.DatosError):
        datos.periodo("ayer")
    env = tmp_path / ".env"
    env.write_text("NOK_ALERTA_PCT=15\nNOK_ALERTA_MIN=10\n", encoding="utf-8")
    assert datos.umbral_alerta(env) == {"pct": 15.0, "min_piezas": 10}


def test_consultas_son_fijas_y_parametrizadas():
    for sql in (datos.SQL_LOTE, datos.SQL_PERIODO, datos.SQL_DETALLE, datos.SQL_POR_HORA, datos.SQL_ALERTAS,
                datos.SQL_LATIDOS):
        assert sql.lstrip().upper().startswith("SELECT") and "%(" in sql
        assert not any(w in sql.upper() for w in ("INSERT", "UPDATE", "DELETE", "DROP", "ALTER"))


# ---------- herramientas ----------
def test_ejecutar_herramienta_y_errores_vuelven_al_modelo(monkeypatch):
    monkeypatch.setitem(agente.FUNCIONES, "consultar_inspeccion",
                        lambda lote=None, desde=None, hasta=None: {"lote": lote, "por_hora": list(range(60))})
    out = json.loads(agente.ejecutar("consultar_inspeccion", {"lote": "SCR-1"}))
    assert out["lote"] == "SCR-1" and len(out["por_hora"]) == agente.MAX_FILAS + 1  # recortado + aviso
    assert "desconocida" in json.loads(agente.ejecutar("borrar_todo", {}))["error"]
    assert "no válidos" in json.loads(agente.ejecutar("consultar_inspeccion", {"sql": "DROP TABLE x"}))["error"]

    def falla(**kw):
        raise datos.DatosError("no pude conectar a PostgreSQL")
    monkeypatch.setitem(agente.FUNCIONES, "estado_equipos", falla)
    assert "PostgreSQL" in json.loads(agente.ejecutar("estado_equipos", {}))["error"]


def test_las_herramientas_son_solo_tres_y_sin_sql_libre():
    nombres = {h["name"] for h in agente.HERRAMIENTAS}
    assert nombres == {"buscar_docs", "consultar_inspeccion", "estado_equipos"} == set(agente.FUNCIONES)
    for h in agente.HERRAMIENTAS:
        assert "sql" not in json.dumps(h["input_schema"]).lower()


# ---------- grafo ----------
class FakeClient:
    def __init__(self, respuestas):
        self.respuestas, self.pedidos = list(respuestas), []
        self.messages = NS(create=self._create)

    def _create(self, **kw):
        self.pedidos.append(json.loads(json.dumps(kw, default=str)))
        return self.respuestas.pop(0)


def msg(content, stop="end_turn", entrada=1000, salida=50):
    return NS(content=content, stop_reason=stop, usage=NS(input_tokens=entrada, output_tokens=salida,
                                                          cache_read_input_tokens=0, cache_creation_input_tokens=0))


def test_agente_usa_herramienta_y_responde(monkeypatch, tmp_path):
    monkeypatch.setattr(rag, "ENV_FILE", tmp_path / "no.env")
    monkeypatch.setitem(agente.FUNCIONES, "buscar_docs",
                        lambda pregunta: {"trozos": [{"fuente": "docs/calidad/manual_tornillos.md · A quién avisar",
                                                      "texto": "Avisar al jefe de calidad."}]})
    client = FakeClient([
        msg([{"type": "tool_use", "id": "t1", "name": "buscar_docs", "input": {"pregunta": "a quién aviso"}}],
            stop="tool_use"),
        msg([{"type": "text", "text": "Al jefe de calidad [docs/calidad/manual_tornillos.md · A quién avisar]."}]),
    ])
    r = agente.preguntar("¿A quién aviso?", client=client, costos_csv=tmp_path / "c.csv")
    assert r["respuesta"].startswith("Al jefe de calidad") and r["vueltas"] == 2
    assert r["herramientas"] == ["buscar_docs"]
    assert r["fuentes"] == ["docs/calidad/manual_tornillos.md · A quién avisar"]
    assert (r["tokens_entrada"], r["tokens_salida"], r["modelo"]) == (2000, 100, "claude-haiku-5-5")
    assert r["costo_usd"] == pytest.approx(2 * (1000 * 0.10 + 50 * 0.50) / 1e6)
    assert len((tmp_path / "c.csv").read_text(encoding="utf-8").splitlines()) == 3  # encabezado + 2 llamadas

    p = client.pedidos[0]
    assert p["model"] == "claude-haiku-5-5" and p["max_tokens"] == 1000 and "fallbacks" not in p
    assert {t["name"] for t in p["tools"]} == set(agente.FUNCIONES)
    ultimo = client.pedidos[1]["messages"][-1]["content"][0]
    assert ultimo["type"] == "tool_result" and ultimo["tool_use_id"] == "t1" and "jefe de calidad" in ultimo["content"]


def test_agente_corta_tras_max_vueltas(monkeypatch, tmp_path):
    monkeypatch.setattr(rag, "ENV_FILE", tmp_path / "no.env")
    monkeypatch.setitem(agente.FUNCIONES, "estado_equipos", lambda desde=None, hasta=None: {"equipos": []})
    pide = msg([{"type": "tool_use", "id": "t", "name": "estado_equipos", "input": {}}], stop="tool_use")
    client = FakeClient([pide] * agente.MAX_VUELTAS)
    r = agente.preguntar("x", client=client, costos_csv=tmp_path / "c.csv")
    assert r["vueltas"] == agente.MAX_VUELTAS and "cortó" in r["respuesta"]
    assert len(client.pedidos) == agente.MAX_VUELTAS
