"""SQLite del nodo (data/node.db): sesiones, piezas con su estado MQTT (outbox) y lotes asignados.

sqlite3 de la librería estándar, sin ORM. Una conexión compartida protegida por un lock:
la usan los pedidos de la API y el hilo de MQTT.
"""
from __future__ import annotations

import json
import re
import sqlite3
import threading
from datetime import date, datetime
from pathlib import Path

SOURCES = ("explorer", "replay", "webcam")
MQTT_PENDING, MQTT_SENT, MQTT_ERROR = "pendiente", "enviado", "error"
MAX_ATTEMPTS = 5

SCHEMA = """
CREATE TABLE IF NOT EXISTS sessions (
    id TEXT PRIMARY KEY,            -- S-0001, S-0002…
    node_id TEXT NOT NULL,
    product TEXT NOT NULL,
    lot TEXT NOT NULL,
    source TEXT NOT NULL,           -- explorer | replay | webcam
    started_at TEXT NOT NULL,       -- ISO 8601 con zona
    ended_at TEXT,                  -- NULL mientras está abierta
    pieces INTEGER NOT NULL DEFAULT 0,
    nok INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS pieces (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    session_id TEXT NOT NULL REFERENCES sessions(id),
    piece_id TEXT,
    ts TEXT NOT NULL,
    status TEXT NOT NULL,           -- OK | NOK | EMPTY
    n_parts INTEGER,
    n_nok INTEGER,
    total_ms REAL,
    json TEXT NOT NULL,             -- el evento MQTT (resultado de /predict sin image_b64)
    image_path TEXT,                -- relativo a data/: pieces/<session_id>/<piece_id>.jpg
    mqtt_status TEXT NOT NULL DEFAULT 'pendiente',
    mqtt_attempts INTEGER NOT NULL DEFAULT 0,
    mqtt_error TEXT
);
CREATE INDEX IF NOT EXISTS pieces_session ON pieces(session_id);
CREATE INDEX IF NOT EXISTS pieces_mqtt ON pieces(mqtt_status);
-- cada lote asignado al nodo (para numerar los auto y retomar el lote al reiniciar)
CREATE TABLE IF NOT EXISTS lots (
    lot TEXT NOT NULL,
    product TEXT NOT NULL,
    origin TEXT NOT NULL,           -- auto | manual
    created_at TEXT NOT NULL
);
-- config remota aplicada (una sola fila): sobrevive a reinicios
CREATE TABLE IF NOT EXISTS node_config (
    id INTEGER PRIMARY KEY CHECK (id = 1),
    json TEXT NOT NULL,             -- {"hb_s": 60, "pub_mode": "lote", "pub_s": 60}
    applied_at TEXT NOT NULL
);
-- bytes MQTT enviados y recibidos por día (control de consumo del SIM)
CREATE TABLE IF NOT EXISTS net_usage (
    day TEXT PRIMARY KEY,           -- YYYY-MM-DD local
    tx INTEGER NOT NULL DEFAULT 0,
    rx INTEGER NOT NULL DEFAULT 0
);
"""

_SAFE = re.compile(r"[^A-Za-z0-9._-]+")


def now_iso() -> str:
    return datetime.now().astimezone().isoformat(timespec="milliseconds")


def local_iso(value: str) -> str:
    """ISO de entrada (con o sin zona, o solo fecha) → ISO local con zona, comparable como texto."""
    dt = datetime.fromisoformat(value)
    return dt.astimezone().isoformat(timespec="milliseconds")


class Store:
    def __init__(self, data_dir: Path):
        self.dir = Path(data_dir)
        self.dir.mkdir(parents=True, exist_ok=True)
        self.lock = threading.RLock()
        self.conn = sqlite3.connect(self.dir / "node.db", check_same_thread=False)
        self.conn.row_factory = sqlite3.Row
        with self.lock:
            self.conn.executescript(SCHEMA)

    def close(self) -> None:
        with self.lock:
            self.conn.close()

    def _all(self, sql: str, args=()) -> list[dict]:
        with self.lock:
            return [dict(r) for r in self.conn.execute(sql, args).fetchall()]

    def _one(self, sql: str, args=()) -> dict | None:
        rows = self._all(sql, args)
        return rows[0] if rows else None

    def _run(self, sql: str, args=()) -> sqlite3.Cursor:
        with self.lock:
            cur = self.conn.execute(sql, args)
            self.conn.commit()
            return cur

    # ---------- lotes ----------
    def next_auto_lot(self, prefix: str, product: str, day: date | None = None) -> str:
        """<prefix>-aammdd-nn: nn arranca en 01 por día y producto."""
        stem = f"{prefix}-{(day or date.today()):%y%m%d}-"
        rows = self._all("SELECT lot FROM lots WHERE product=? AND origin='auto' AND lot LIKE ?",
                         (product, stem + "%"))
        nums = [int(r["lot"][len(stem):]) for r in rows if r["lot"][len(stem):].isdigit()]
        return f"{stem}{max(nums, default=0) + 1:02d}"

    def record_lot(self, lot: str, product: str, origin: str) -> None:
        self._run("INSERT INTO lots(lot, product, origin, created_at) VALUES (?,?,?,?)",
                  (lot, product, origin, now_iso()))

    def last_lot_today(self, product: str) -> dict | None:
        """El último lote asignado hoy a este producto (para retomarlo al reiniciar la API)."""
        today = date.today().isoformat()
        return self._one("SELECT lot, origin FROM lots WHERE product=? AND created_at >= ? "
                         "ORDER BY rowid DESC LIMIT 1", (product, today))

    # ---------- sesiones ----------
    def open_session(self, node_id: str, product: str, lot: str, source: str) -> dict:
        if source not in SOURCES:
            raise ValueError(f"fuente desconocida: {source}")
        with self.lock:
            n = self.conn.execute("SELECT COUNT(*) FROM sessions").fetchone()[0]
            sid = f"S-{n + 1:04d}"
            self._run("INSERT INTO sessions(id, node_id, product, lot, source, started_at) "
                      "VALUES (?,?,?,?,?,?)", (sid, node_id, product, lot, source, now_iso()))
            return self.session(sid)

    def close_session(self, sid: str) -> None:
        self._run("UPDATE sessions SET ended_at=? WHERE id=? AND ended_at IS NULL", (now_iso(), sid))

    def close_open_sessions(self) -> int:
        """Al arrancar: cierra las que quedaron abiertas (la API se cortó sin apagarse)."""
        return self._run("UPDATE sessions SET ended_at=? WHERE ended_at IS NULL", (now_iso(),)).rowcount

    def session(self, sid: str) -> dict | None:
        return self._one("SELECT * FROM sessions WHERE id=?", (sid,))

    def list_sessions(self, since: str | None = None, lot: str | None = None,
                      only_nok: bool = False) -> list[dict]:
        sql, args = "SELECT * FROM sessions WHERE 1=1", []
        if since:
            sql += " AND started_at >= ?"
            args.append(local_iso(since))
        if lot:
            sql += " AND lot = ?"
            args.append(lot)
        if only_nok:
            sql += " AND nok > 0"
        return self._all(sql + " ORDER BY started_at DESC, id DESC", args)

    # ---------- piezas ----------
    def add_piece(self, session_id: str, event: dict, jpg: bytes | None) -> int:
        """Guarda la pieza (mqtt_status 'pendiente') y su imagen anotada; suma a la sesión."""
        piece_id = event.get("piece_id")
        status = event.get("status", "NOK")
        image_path = None
        with self.lock:
            if jpg is not None:
                folder = self.dir / "pieces" / session_id
                folder.mkdir(parents=True, exist_ok=True)
                stem = _SAFE.sub("_", piece_id or "") or "pieza"
                path, k = folder / f"{stem}.jpg", 1
                while path.exists():  # la misma foto inspeccionada dos veces en la sesión
                    k += 1
                    path = folder / f"{stem}-{k}.jpg"
                path.write_bytes(jpg)
                image_path = path.relative_to(self.dir).as_posix()
            cur = self._run(
                "INSERT INTO pieces(session_id, piece_id, ts, status, n_parts, n_nok, total_ms, json, "
                "image_path) VALUES (?,?,?,?,?,?,?,?,?)",
                (session_id, piece_id, event["ts"], status, event.get("n_screws"), event.get("n_nok"),
                 (event.get("timing_ms") or {}).get("total"), json.dumps(event, ensure_ascii=False),
                 image_path))
            self._run("UPDATE sessions SET pieces = pieces + 1, nok = nok + ? WHERE id=?",
                      (1 if status == "NOK" else 0, session_id))
            return cur.lastrowid

    def piece(self, pid: int) -> dict | None:
        return self._one("SELECT * FROM pieces WHERE id=?", (pid,))

    def session_pieces(self, sid: str) -> list[dict]:
        """Piezas de la sesión. `backend` y `backends` salen del JSON guardado (null en piezas de antes de F4b)."""
        rows = self._all("SELECT id, session_id, piece_id, ts, status, n_parts, n_nok, total_ms, "
                         "image_path, mqtt_status, mqtt_attempts, mqtt_error, "
                         "json_extract(json, '$.backend') AS backend, "
                         "json_extract(json, '$.model.backends') AS backends FROM pieces "
                         "WHERE session_id=? ORDER BY id", (sid,))
        for r in rows:
            r["backends"] = json.loads(r["backends"]) if r["backends"] else None
        return rows

    def image_file(self, pid: int) -> Path | None:
        p = self.piece(pid)
        return self.dir / p["image_path"] if p and p["image_path"] else None

    def pieces_today(self, node_id: str) -> int:
        today = date.today().isoformat()
        with self.lock:
            return self.conn.execute(
                "SELECT COUNT(*) FROM pieces p JOIN sessions s ON s.id = p.session_id "
                "WHERE s.node_id=? AND p.ts >= ?", (node_id, today)).fetchone()[0]

    # ---------- config remota ----------
    def load_config(self) -> dict | None:
        row = self._one("SELECT json FROM node_config WHERE id=1")
        return json.loads(row["json"]) if row else None

    def save_config(self, conf: dict) -> None:
        self._run("INSERT INTO node_config(id, json, applied_at) VALUES (1, ?, ?) "
                  "ON CONFLICT(id) DO UPDATE SET json=excluded.json, applied_at=excluded.applied_at",
                  (json.dumps(conf), now_iso()))

    # ---------- outbox MQTT ----------
    def pending(self) -> list[dict]:
        return self._all("SELECT id, json, mqtt_attempts FROM pieces WHERE mqtt_status='pendiente' "
                         "ORDER BY id")

    def mark_sent(self, pid: int) -> None:
        self._run("UPDATE pieces SET mqtt_status='enviado', mqtt_error=NULL WHERE id=?", (pid,))

    def mark_failed(self, pid: int, reason: str, max_attempts: int = MAX_ATTEMPTS) -> str:
        """Suma un intento fallido; al llegar a max_attempts queda 'error'. Devuelve el estado."""
        with self.lock:
            self._run("UPDATE pieces SET mqtt_attempts = mqtt_attempts + 1, mqtt_error=?, "
                      "mqtt_status = CASE WHEN mqtt_attempts + 1 >= ? THEN 'error' ELSE mqtt_status END "
                      "WHERE id=? AND mqtt_status='pendiente'", (reason, max_attempts, pid))
            row = self.piece(pid)
            return row["mqtt_status"] if row else MQTT_ERROR

    def note_waiting(self, pid: int, reason: str) -> None:
        """Sin broker no se cuenta intento: la pieza sigue 'pendiente' con el motivo."""
        self._run("UPDATE pieces SET mqtt_error=? WHERE id=? AND mqtt_status='pendiente'", (reason, pid))

    # ---------- consumo de datos ----------
    def add_net(self, day: str, tx: int, rx: int) -> None:
        self._run("INSERT INTO net_usage(day, tx, rx) VALUES (?, ?, ?) "
                  "ON CONFLICT(day) DO UPDATE SET tx = tx + excluded.tx, rx = rx + excluded.rx", (day, tx, rx))

    def net_totals(self, day: str, month: str) -> dict:
        d = self._one("SELECT tx, rx FROM net_usage WHERE day=?", (day,))
        m = self._one("SELECT COALESCE(SUM(tx), 0) AS tx, COALESCE(SUM(rx), 0) AS rx FROM net_usage "
                      "WHERE substr(day, 1, 7)=?", (month,))
        return {"day": {"tx": d["tx"], "rx": d["rx"]} if d else {"tx": 0, "rx": 0},
                "month": {"tx": m["tx"], "rx": m["rx"]}}

    def mqtt_counts(self) -> dict:
        with self.lock:
            rows = self.conn.execute("SELECT mqtt_status, COUNT(*) FROM pieces "
                                     "GROUP BY mqtt_status").fetchall()
        counts = {k: n for k, n in rows}
        return {"pending": counts.get(MQTT_PENDING, 0), "error": counts.get(MQTT_ERROR, 0)}
