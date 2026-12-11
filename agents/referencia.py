"""S5 · Manual de referencia: la única fuente de verdad del agente (y de las acciones posibles).

Carpeta REFERENCIA_DIR (infra/.env o variable de entorno; vacío = data/referencia, fuera de git):
- manual.md                               el vigente
- manual.json                             versión, fecha, sha256 y usuario del vigente
- anteriores/manual_<aaaammdd_hhmmss>.md  cada versión reemplazada (con la versión que tenía)

Si no hay manual vigente, se crea copiando la semilla docs/calidad/manual_tornillos.md.
El usuario lo reemplaza (PUT /reference desde QEdge); el agente nunca lo modifica.
Las acciones salen de la tabla de la sección "## Acciones" (columnas: id, cuándo, a quién avisar).
"""
from __future__ import annotations

import hashlib
import json
import logging
import os
import re
import shutil
import subprocess
import sys
import threading
from datetime import datetime, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SEMILLA = ROOT / "docs" / "calidad" / "manual_tornillos.md"
FUENTE = "referencia/manual.md"          # fuente del manual en rag.trozos
MAX_BYTES = 1024 * 1024                  # menos de 1 MB
FORMATO_VERSION = "%Y%m%d_%H%M%S"
REINDEX_TIMEOUT_S = 900                  # la PC es lenta: cargar e5-small puede tardar

log = logging.getLogger("aindustrial.referencia")
_lock = threading.Lock()


def carpeta() -> Path:
    """REFERENCIA_DIR del entorno, si no de infra/.env; vacío = data/referencia. Relativa = desde la raíz del repo."""
    valor = os.environ.get("REFERENCIA_DIR", "").strip()
    if not valor:
        env_file = ROOT / "infra" / ".env"
        if env_file.exists():
            from agents.db import leer_env
            valor = leer_env(env_file).get("REFERENCIA_DIR", "").strip()
    p = Path(valor) if valor else ROOT / "data" / "referencia"
    return p if p.is_absolute() else ROOT / p


def ruta_manual() -> Path:
    return carpeta() / "manual.md"


def _ruta_meta() -> Path:
    return carpeta() / "manual.json"


def _sha256(datos: bytes) -> str:
    return hashlib.sha256(datos).hexdigest()


def _guardar(datos: bytes, usuario: str | None, ahora: datetime) -> dict:
    """Escribe manual.md y manual.json (tal cual los bytes: no cambia los fines de línea)."""
    meta = {"version": ahora.strftime(FORMATO_VERSION), "fecha": ahora.isoformat(timespec="seconds"),
            "sha256": _sha256(datos), "usuario": usuario}
    ruta_manual().write_bytes(datos)
    _ruta_meta().write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
    return meta


def asegurar() -> Path:
    """Crea la carpeta y, si no hay vigente, lo copia de la semilla."""
    carpeta().mkdir(parents=True, exist_ok=True)
    if not ruta_manual().exists():
        _guardar(SEMILLA.read_bytes(), "semilla", datetime.now().astimezone())
        log.info("manual de referencia creado desde la semilla %s", SEMILLA.relative_to(ROOT).as_posix())
    return ruta_manual()


def vigente() -> dict:
    """{ruta, version, fecha, sha256} del manual vigente (version = aaaammdd_hhmmss en que se guardó)."""
    ruta = asegurar()
    datos = ruta.read_bytes()
    meta = {}
    if _ruta_meta().exists():
        try:
            meta = json.loads(_ruta_meta().read_text(encoding="utf-8"))
        except ValueError:
            meta = {}
    sha = _sha256(datos)
    if meta.get("sha256") != sha:  # sin manual.json, o el archivo se cambió a mano: versión = fecha del archivo
        cuando = datetime.fromtimestamp(ruta.stat().st_mtime).astimezone()
        meta = {"version": cuando.strftime(FORMATO_VERSION), "fecha": cuando.isoformat(timespec="seconds")}
    return {"ruta": str(ruta), "version": meta["version"], "fecha": meta["fecha"], "sha256": sha}


def texto() -> str:
    return asegurar().read_text(encoding="utf-8")


def anteriores() -> list[Path]:
    d = carpeta() / "anteriores"
    return sorted(d.glob("manual_*.md")) if d.exists() else []


def _seccion_acciones(md: str) -> list[str] | None:
    """Líneas de la sección "## Acciones" hasta el próximo "## " (None si no está)."""
    lineas = md.replace("\r\n", "\n").split("\n")
    for i, linea in enumerate(lineas):
        if re.fullmatch(r"##\s+Acciones\s*", linea.strip()):
            fin = next((j for j in range(i + 1, len(lineas)) if re.match(r"#{1,2}\s", lineas[j])), len(lineas))
            return lineas[i + 1:fin]
    return None


def _celdas(linea: str) -> list[str]:
    s = linea.strip()
    if s.startswith("|"):
        s = s[1:]
    if s.endswith("|"):
        s = s[:-1]
    return [c.strip() for c in s.split("|")]


def acciones_de(md: str) -> list[dict]:
    """[{id, cuando, avisar}] de la tabla de "## Acciones" (salta el encabezado y la línea |---|)."""
    seccion = _seccion_acciones(md)
    if seccion is None:
        return []
    filas, encabezado = [], False
    for linea in seccion:
        if not linea.strip().startswith("|"):
            if encabezado and filas:
                break  # terminó la tabla
            continue
        celdas = _celdas(linea)
        if all(re.fullmatch(r":?-+:?", c) for c in celdas if c):
            continue  # |---|---|
        if not encabezado:
            encabezado = True  # | id | Cuándo | A quién avisar |
            continue
        celdas += [""] * (3 - len(celdas))
        filas.append({"id": celdas[0].strip("`").strip(), "cuando": celdas[1], "avisar": celdas[2]})
    return filas


def acciones() -> list[dict]:
    """Acciones del manual vigente."""
    return acciones_de(texto())


def validar(contenido: str | bytes) -> list[str]:
    """Errores del manual (lista vacía = válido)."""
    errores = []
    if isinstance(contenido, bytes):
        if len(contenido) >= MAX_BYTES:
            errores.append(f"pesa {len(contenido)} bytes; tiene que pesar menos de 1 MB")
        try:
            md = contenido.decode("utf-8")
        except UnicodeDecodeError:
            return errores + ["no es texto UTF-8"]
    else:
        md = contenido
        if len(md.encode("utf-8")) >= MAX_BYTES:
            errores.append("tiene que pesar menos de 1 MB")
    md = md.lstrip("﻿")
    if not md.strip():
        return errores + ["está vacío"]
    if not re.search(r"^#\s+\S", md, re.M):
        errores.append("no tiene título de primer nivel (# …)")
    if _seccion_acciones(md) is None:
        errores.append('falta la sección "## Acciones"')
        return errores
    filas = acciones_de(md)
    if not filas:
        errores.append('la sección "## Acciones" no tiene ninguna fila en la tabla (id | Cuándo | A quién avisar)')
    vistos = set()
    for f in filas:
        if not re.fullmatch(r"[a-z][a-z0-9]*(_[a-z0-9]+)*", f["id"]):
            errores.append(f"id de acción inválido: '{f['id']}' (tiene que ser snake_case, por ejemplo bloquear_lote)")
        elif f["id"] in vistos:
            errores.append(f"id de acción repetido: '{f['id']}'")
        vistos.add(f["id"])
    return errores


def reindexar() -> dict:
    """Reindexa solo el manual en un subproceso (así quien llama no carga sentence-transformers)."""
    cmd = [sys.executable, str(ROOT / "tools" / "rag_indexar.py"), "--solo-referencia"]
    env = dict(os.environ, REFERENCIA_DIR=str(carpeta()), PYTHONIOENCODING="utf-8")
    try:
        r = subprocess.run(cmd, cwd=ROOT, env=env, capture_output=True, text=True, encoding="utf-8",
                           errors="replace", timeout=REINDEX_TIMEOUT_S)
    except (OSError, subprocess.TimeoutExpired) as e:
        return {"reindex": "error", "reindex_error": f"{type(e).__name__}: {e}"}
    if r.returncode != 0:
        ultima = (r.stderr or r.stdout or "").strip().splitlines()[-1:] or [f"código {r.returncode}"]
        return {"reindex": "error", "reindex_error": ultima[0][:300]}
    return {"reindex": "ok"}


def reemplazar(contenido: str | bytes, usuario: str | None = None, reindexar_fn=None) -> dict:
    """Valida y, si está bien, pasa el vigente a anteriores/, guarda el nuevo y reindexa solo ese archivo.

    Devuelve {"ok": False, "errors": [...]} sin tocar nada, o {"ok": True, version, fecha, sha256, anterior,
    reindex: ok|error[, reindex_error]}. Si el reindexado falla, el manual queda reemplazado igual.
    """
    errores = validar(contenido)
    if errores:
        return {"ok": False, "errors": errores}
    datos = contenido if isinstance(contenido, bytes) else contenido.encode("utf-8")
    with _lock:
        asegurar()
        previo = vigente()
        dest_dir = carpeta() / "anteriores"
        dest_dir.mkdir(exist_ok=True)
        destino = dest_dir / f"manual_{previo['version']}.md"
        n = 2
        while destino.exists():
            destino = dest_dir / f"manual_{previo['version']}_{n}.md"
            n += 1
        shutil.move(str(ruta_manual()), destino)
        ahora = datetime.now().astimezone()
        if ahora.strftime(FORMATO_VERSION) <= previo["version"]:  # dos reemplazos en el mismo segundo
            ahora = datetime.strptime(previo["version"][:15], FORMATO_VERSION).astimezone()
            ahora += timedelta(seconds=1)
        meta = _guardar(datos, usuario, ahora)
    resultado = (reindexar_fn or reindexar)()
    if resultado.get("reindex") != "ok":
        log.warning("manual reemplazado (versión %s) pero el reindexado falló: %s",
                    meta["version"], resultado.get("reindex_error"))
    return {"ok": True, "version": meta["version"], "fecha": meta["fecha"], "sha256": meta["sha256"],
            "anterior": destino.relative_to(carpeta()).as_posix(), **resultado}


def info() -> dict:
    """Lo que devuelve GET /reference/info."""
    v = vigente()
    return {"version": v["version"], "fecha": v["fecha"], "sha256": v["sha256"],
            "acciones": [a["id"] for a in acciones()], "anteriores": len(anteriores())}
