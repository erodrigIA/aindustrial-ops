"""S4 · Indexa la documentación del proyecto en pgvector (schema rag, tabla trozos).

Corpus: docs/**/*.md, PROJECT.md, BACKLOG.md, verify/*.md, plan/*.md y recipes/*.yaml.
- Los .md se parten por títulos "## ". Las secciones de menos de 200 palabras se juntan con las siguientes; las de
  más de 800 se cortan por párrafos. Los .yaml van enteros (o cortados si pasan de 800 palabras).
- Embeddings locales en CPU con intfloat/multilingual-e5-small (384 dimensiones, normalizados). El modelo pide el
  prefijo "passage: " para los textos guardados y "query: " para las preguntas.
- Cada trozo lleva hash = sha256(fuente + texto) único: INSERT ... ON CONFLICT (hash) DO NOTHING. Correrlo dos veces
  no duplica, y solo calcula embeddings de los trozos nuevos.
- Borra los trozos de archivos que ya no existen y los de versiones viejas de un archivo que cambió.

Uso:  .venv\\Scripts\\python tools\\rag_indexar.py
Necesita infra levantada (PostgreSQL en localhost:5433) y infra/sql/03_rag.sql aplicado.
"""
from __future__ import annotations

import hashlib
import re
import sys
import time
from pathlib import Path

import psycopg
from pgvector.psycopg import register_vector

ROOT = Path(__file__).resolve().parents[1]
ENV_FILE = ROOT / "infra" / ".env"
PATRONES = ["docs/**/*.md", "PROJECT.md", "BACKLOG.md", "verify/*.md", "plan/*.md", "recipes/*.yaml"]
MODELO = "intfloat/multilingual-e5-small"
MIN_PALABRAS, MAX_PALABRAS = 200, 800


def leer_env(path: Path) -> dict:
    vals = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            k, v = line.split("=", 1)
            vals[k.strip()] = v.strip()
    return vals


def conectar() -> psycopg.Connection:
    env = leer_env(ENV_FILE)
    conn = psycopg.connect(host="localhost", port=int(env.get("POSTGRES_PORT_HOST", "5433")),
                           dbname=env["POSTGRES_DB"], user=env["POSTGRES_USER"],
                           password=env["POSTGRES_PASSWORD"], autocommit=True)
    register_vector(conn)
    return conn


def archivos() -> list[Path]:
    vistos = set()
    for patron in PATRONES:
        for p in sorted(ROOT.glob(patron)):
            if p.is_file():
                vistos.add(p)
    return sorted(vistos)


def palabras(texto: str) -> int:
    return len(texto.split())


def secciones_md(texto: str, nombre: str) -> list[tuple[str, str]]:
    """[(título, texto)] partiendo en cada línea "## ". Lo de antes del primer ## toma el título "# …" o el nombre."""
    h1 = re.search(r"^# (.+)$", texto, re.M)
    titulo = h1.group(1).strip() if h1 else nombre
    out, actual, lineas = [], titulo, []
    for linea in texto.splitlines():
        if linea.startswith("## "):
            if "\n".join(lineas).strip():
                out.append((actual, "\n".join(lineas).strip()))
            actual, lineas = linea[3:].strip(), [linea]
        else:
            lineas.append(linea)
    if "\n".join(lineas).strip():
        out.append((actual, "\n".join(lineas).strip()))
    return out


def cortar(titulo: str, texto: str) -> list[tuple[str, str]]:
    """Corta por párrafos un texto de más de MAX_PALABRAS en partes de hasta MAX_PALABRAS."""
    if palabras(texto) <= MAX_PALABRAS:
        return [(titulo, texto)]
    partes, actual = [], []
    for parrafo in re.split(r"\n\s*\n", texto):
        if actual and palabras("\n\n".join(actual + [parrafo])) > MAX_PALABRAS:
            partes.append("\n\n".join(actual))
            actual = []
        actual.append(parrafo)
    if actual:
        partes.append("\n\n".join(actual))
    # un párrafo solo de más de MAX_PALABRAS se corta por palabras
    final = []
    for parte in partes:
        w = parte.split()
        final += [" ".join(w[i:i + MAX_PALABRAS]) for i in range(0, len(w), MAX_PALABRAS)] if len(w) > MAX_PALABRAS else [parte]
    return [(f"{titulo} (parte {i}/{len(final)})" if len(final) > 1 else titulo, t) for i, t in enumerate(final, 1)]


def juntar(secciones: list[tuple[str, str]]) -> list[tuple[str, str]]:
    """Junta secciones chicas (< MIN_PALABRAS) con las siguientes sin pasar de MAX_PALABRAS."""
    out: list[tuple[str, str]] = []
    for titulo, texto in secciones:
        if out and palabras(out[-1][1]) < MIN_PALABRAS and palabras(out[-1][1] + texto) <= MAX_PALABRAS:
            t0, x0 = out[-1]
            out[-1] = (f"{t0} / {titulo}", f"{x0}\n\n{texto}")
        else:
            out.append((titulo, texto))
    # la última, si quedó chica, va con la anterior
    if len(out) > 1 and palabras(out[-1][1]) < MIN_PALABRAS and palabras(out[-2][1] + out[-1][1]) <= MAX_PALABRAS:
        (t0, x0), (t1, x1) = out[-2], out[-1]
        out[-2:] = [(f"{t0} / {t1}", f"{x0}\n\n{x1}")]
    return out


def trozos_de(path: Path) -> list[dict]:
    fuente = path.relative_to(ROOT).as_posix()
    texto = path.read_text(encoding="utf-8").replace("\r\n", "\n")
    if path.suffix == ".md":
        secciones = []
        for titulo, t in secciones_md(texto, path.stem):
            secciones += cortar(titulo, t)
        partes = juntar(secciones)
    else:  # recipes/*.yaml: el archivo entero
        partes = cortar(f"Receta {path.stem}", texto.strip())
    return [{"fuente": fuente, "titulo": titulo, "texto": t,
             "hash": hashlib.sha256(f"{fuente}\n{t}".encode("utf-8")).hexdigest()}
            for titulo, t in partes if t.strip()]


def main() -> int:
    t0 = time.monotonic()
    lista = archivos()
    trozos = [tr for p in lista for tr in trozos_de(p)]
    hashes = {tr["hash"] for tr in trozos}

    with conectar() as conn:
        existentes = {h for (h,) in conn.execute("SELECT hash FROM rag.trozos")}
        nuevos = [tr for tr in trozos if tr["hash"] not in existentes]

        if nuevos:
            from sentence_transformers import SentenceTransformer  # carga lenta: solo si hace falta
            modelo = SentenceTransformer(MODELO, device="cpu")
            vectores = modelo.encode([f"passage: {tr['titulo']}\n{tr['texto']}" for tr in nuevos],
                                     normalize_embeddings=True, batch_size=8, show_progress_bar=False)
            with conn.cursor() as cur:
                cur.executemany(
                    "INSERT INTO rag.trozos (fuente, titulo, texto, hash, embedding) VALUES (%s, %s, %s, %s, %s) "
                    "ON CONFLICT (hash) DO NOTHING",
                    [(tr["fuente"], tr["titulo"], tr["texto"], tr["hash"], v) for tr, v in zip(nuevos, vectores)])

        # trozos de archivos que ya no existen o de versiones viejas de un archivo
        borrados = conn.execute("DELETE FROM rag.trozos WHERE NOT (hash = ANY(%s))", (list(hashes),)).rowcount
        total = conn.execute("SELECT count(*) FROM rag.trozos").fetchone()[0]

    largos = [palabras(tr["texto"]) for tr in trozos]
    print(f"archivos: {len(lista)}")
    print(f"trozos en el corpus: {len(trozos)} (palabras por trozo: mín {min(largos)}, máx {max(largos)})")
    print(f"trozos nuevos: {len(nuevos)}")
    print(f"trozos borrados: {borrados}")
    print(f"trozos totales en rag.trozos: {total}")
    print(f"tiempo: {time.monotonic() - t0:.0f} s")
    return 0 if total == len(trozos) else 1


if __name__ == "__main__":
    sys.exit(main())
