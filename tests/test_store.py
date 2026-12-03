"""SQLite del nodo: lotes auto, sesiones, piezas e imágenes, outbox."""
from datetime import date

import pytest

from api.store import Store


@pytest.fixture
def store(tmp_path):
    s = Store(tmp_path)
    yield s
    s.close()


def _event(piece_id="p1", status="OK"):
    return {"piece_id": piece_id, "status": status, "ts": "2026-12-03T10:00:00.000-03:00",
            "n_screws": 2, "n_nok": 1 if status == "NOK" else 0, "timing_ms": {"total": 900.0}}


def test_lote_auto_arranca_en_01_por_dia_y_producto(store):
    d = date(2026, 12, 3)
    assert store.next_auto_lot("SCR", "screws", d) == "SCR-261203-01"
    store.record_lot("SCR-261203-01", "screws", "auto")
    assert store.next_auto_lot("SCR", "screws", d) == "SCR-261203-02"
    store.record_lot("SCR-261203-02", "screws", "auto")
    store.record_lot("MI-LOTE", "screws", "manual")  # los manuales no cuentan
    assert store.next_auto_lot("SCR", "screws", d) == "SCR-261203-03"
    assert store.next_auto_lot("SCR", "screws", date(2026, 12, 4)) == "SCR-261204-01"  # otro día
    assert store.next_auto_lot("NUT", "nuts", d) == "NUT-261203-01"                    # otro producto


def test_sesiones_numeradas_y_piezas_con_imagen(store, tmp_path):
    s1 = store.open_session("pc-01", "screws", "L1", "explorer")
    assert s1["id"] == "S-0001" and s1["ended_at"] is None
    pid = store.add_piece("S-0001", _event("foto 1", "NOK"), b"\xff\xd8jpg")
    store.add_piece("S-0001", _event("foto 1", "OK"), b"\xff\xd8jpg")  # misma foto: no pisa la imagen
    rows = store.session_pieces("S-0001")
    assert [r["image_path"] for r in rows] == ["pieces/S-0001/foto_1.jpg", "pieces/S-0001/foto_1-2.jpg"]
    assert (tmp_path / "pieces" / "S-0001" / "foto_1.jpg").read_bytes() == b"\xff\xd8jpg"
    assert store.image_file(pid) == tmp_path / "pieces/S-0001/foto_1.jpg"
    s = store.session("S-0001")
    assert s["pieces"] == 2 and s["nok"] == 1
    store.close_session("S-0001")
    assert store.session("S-0001")["ended_at"]
    assert store.open_session("pc-01", "screws", "L1", "webcam")["id"] == "S-0002"
    with pytest.raises(ValueError):
        store.open_session("pc-01", "screws", "L1", "camara")


def test_listar_sesiones_filtros(store):
    store.open_session("pc-01", "screws", "L1", "explorer")
    store.add_piece("S-0001", _event(status="NOK"), None)
    store.open_session("pc-01", "screws", "L2", "replay")
    assert [s["id"] for s in store.list_sessions()] == ["S-0002", "S-0001"]  # más nuevas primero
    assert [s["id"] for s in store.list_sessions(lot="L2")] == ["S-0002"]
    assert [s["id"] for s in store.list_sessions(only_nok=True)] == ["S-0001"]
    assert store.list_sessions(since="2999-01-01") == []
    assert len(store.list_sessions(since="2000-01-01T00:00:00Z")) == 2


def test_outbox_pendiente_enviado_y_error(store):
    store.open_session("pc-01", "screws", "L1", "explorer")
    a = store.add_piece("S-0001", _event("a"), None)
    b = store.add_piece("S-0001", _event("b"), None)
    assert store.mqtt_counts() == {"pending": 2, "error": 0}
    store.mark_sent(a)
    assert store.piece(a)["mqtt_status"] == "enviado"
    for i in range(4):
        assert store.mark_failed(b, f"falla {i}") == "pendiente"
    assert store.mark_failed(b, "sin PUBACK") == "error"
    row = store.piece(b)
    assert row["mqtt_attempts"] == 5 and row["mqtt_error"] == "sin PUBACK"
    assert store.mqtt_counts() == {"pending": 0, "error": 1}
