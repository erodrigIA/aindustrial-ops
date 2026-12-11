-- S4 · Vectores para el RAG en el schema "rag" (pgvector). Idempotente.
-- Con un volumen nuevo corre solo (/docker-entrypoint-initdb.d). Sobre la base existente:
--   docker compose exec -T postgres psql -U aiops -d aiops -v ON_ERROR_STOP=1 -f /docker-entrypoint-initdb.d/03_rag.sql
--
-- Embeddings de intfloat/multilingual-e5-small (384 dimensiones, normalizados). Si se cambia de modelo,
-- cambia N en vector(N): hay que borrar la tabla y re-indexar con tools/rag_indexar.py.

CREATE EXTENSION IF NOT EXISTS vector;

CREATE SCHEMA IF NOT EXISTS rag;

-- Un trozo = una sección (## título) de un archivo del corpus, de 200 a 800 palabras.
CREATE TABLE IF NOT EXISTS rag.trozos (
    id         bigserial PRIMARY KEY,
    fuente     text        NOT NULL,              -- ruta relativa al repo, por ejemplo docs/calidad/manual_tornillos.md
    titulo     text,                              -- título de la sección (## …)
    texto      text        NOT NULL,
    hash       text        NOT NULL,              -- sha256 de fuente + texto: re-indexar no duplica
    embedding  vector(384) NOT NULL,
    creado_en  timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT trozos_hash_unico UNIQUE (hash)
);

-- Búsqueda por similitud coseno (operador <=>).
CREATE INDEX IF NOT EXISTS trozos_embedding_hnsw ON rag.trozos USING hnsw (embedding vector_cosine_ops);
CREATE INDEX IF NOT EXISTS trozos_fuente_idx ON rag.trozos (fuente);
