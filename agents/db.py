"""S4 · Lectura de infra/.env y conexión a PostgreSQL (localhost:5433) con pgvector.

Lo usan tools/rag_indexar.py y agents/rag.py. Las claves se leen del archivo; nunca se imprimen.
"""
from __future__ import annotations

from pathlib import Path

import psycopg
from pgvector.psycopg import register_vector

ROOT = Path(__file__).resolve().parents[1]
ENV_FILE = ROOT / "infra" / ".env"


def leer_env(path: Path = ENV_FILE) -> dict:
    """KEY=valor de un .env (ignora comentarios y líneas vacías)."""
    vals = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            k, v = line.split("=", 1)
            v = v.strip()
            if len(v) >= 2 and v[0] == v[-1] and v[0] in "\"'":
                v = v[1:-1]  # KEY="valor" → valor
            vals[k.strip()] = v
    return vals


def conectar() -> psycopg.Connection:
    """Conexión autocommit a la base de infra/.env, con el tipo vector registrado."""
    env = leer_env(ENV_FILE)
    conn = psycopg.connect(host="localhost", port=int(env.get("POSTGRES_PORT_HOST", "5433")),
                           dbname=env["POSTGRES_DB"], user=env["POSTGRES_USER"],
                           password=env["POSTGRES_PASSWORD"], autocommit=True)
    register_vector(conn)
    return conn


def conectar_lectura() -> psycopg.Connection:
    """Conexión de solo lectura (usuario aiops_lectura, infra/sql/04_lectura.sql) para el agente y el informe.

    Sin POSTGRES_LECTURA_PASSWORD en infra/.env no hay usuario de lectura: se usa el principal con la sesión en
    solo lectura (default_transaction_read_only), así ninguna consulta puede escribir igual.
    """
    env = leer_env(ENV_FILE)
    puerto, base = int(env.get("POSTGRES_PORT_HOST", "5433")), env["POSTGRES_DB"]
    if env.get("POSTGRES_LECTURA_PASSWORD"):
        return psycopg.connect(host="localhost", port=puerto, dbname=base, user="aiops_lectura",
                               password=env["POSTGRES_LECTURA_PASSWORD"], autocommit=True)
    return psycopg.connect(host="localhost", port=puerto, dbname=base, user=env["POSTGRES_USER"],
                           password=env["POSTGRES_PASSWORD"], autocommit=True,
                           options="-c default_transaction_read_only=on")
