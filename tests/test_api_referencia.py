"""S5 · GET /reference, GET /reference/info y PUT /reference, con el manual en una carpeta temporal.
El reindexado (subproceso) se simula: ningún test carga sentence-transformers ni toca la base."""
import pytest
from fastapi.testclient import TestClient

import api.main as api_main
from agents import referencia

VALIDO = """# Manual nuevo

## Acciones

| id | Cuándo | A quién avisar |
|---|---|---|
| bloquear_lote | Defecto real | Jefe de calidad |
| sin_accion | Pocas piezas | Nadie |
"""


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("REFERENCIA_DIR", str(tmp_path / "ref"))
    monkeypatch.setattr(api_main, "models_present", lambda recipe: False)  # no carga modelos
    llamadas = []
    monkeypatch.setattr(referencia, "reindexar", lambda: llamadas.append(1) or {"reindex": "ok"})
    with TestClient(api_main.app) as c:
        c.reindexados = llamadas
        yield c


def test_get_reference(client):
    r = client.get("/reference")
    assert r.status_code == 200
    assert r.headers["content-type"].startswith("text/markdown")
    assert r.content == referencia.SEMILLA.read_bytes()
    v = referencia.vigente()
    assert r.headers["X-Reference-Version"] == v["version"]
    assert r.headers["X-Reference-Sha256"] == v["sha256"]


def test_get_reference_info(client):
    info = client.get("/reference/info").json()
    assert info["acciones"] == ["bloquear_lote", "revisar_sistema", "avisar_supervisor", "sin_accion"]
    assert info["anteriores"] == 0 and len(info["sha256"]) == 64 and info["version"] and info["fecha"]


def test_put_reference_valido(client, tmp_path):
    antes = client.get("/reference/info").json()
    r = client.put("/reference?user=ernest", files={"file": ("manual.md", VALIDO.encode("utf-8"), "text/markdown")})
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["acciones"] == ["bloquear_lote", "sin_accion"] and body["anteriores"] == 1
    assert body["reindex"] == "ok" and client.reindexados == [1]
    assert body["version"] > antes["version"]
    assert (tmp_path / "ref" / "anteriores" / f"manual_{antes['version']}.md").exists()
    assert client.get("/reference").text == VALIDO


@pytest.mark.parametrize("nombre, contenido", [
    ("manual.md", b"# Sin acciones\n"),
    ("manual.md", b""),
    ("manual.md", "# T\n\n## Acciones\n\n| id | c | a |\n|---|---|---|\n| x | y | z |\n".encode("latin-1") + b"\xe9"),
    ("manual.pdf", VALIDO.encode("utf-8")),
])
def test_put_reference_invalido_da_422(client, nombre, contenido):
    antes = client.get("/reference/info").json()
    r = client.put("/reference", files={"file": (nombre, contenido, "text/markdown")})
    assert r.status_code == 422
    assert r.json()["errors"]
    assert client.get("/reference/info").json() == antes
    assert client.reindexados == []


def test_put_reference_con_reindexado_fallido(client, monkeypatch):
    monkeypatch.setattr(referencia, "reindexar", lambda: {"reindex": "error", "reindex_error": "sin base"})
    r = client.put("/reference", files={"file": ("m.md", VALIDO.encode("utf-8"), "text/markdown")})
    assert r.status_code == 200
    assert r.json()["reindex"] == "error" and r.json()["reindex_error"] == "sin base"
    assert client.get("/reference").text == VALIDO
