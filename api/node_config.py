"""Config remota del nodo (lógica pura, sin red): latido y modo de publicación.

Llega como JSON retenido en {prefix}/nodes/<node_id>/config, p. ej.
  {"hb_s": 60, "pub_mode": "inmediato" | "lote", "pub_s": 60}
Puede traer solo algunas claves (QEdge manda {"hb_s": 60}): las que faltan quedan como estaban.
Claves desconocidas se ignoran. Si alguna clave conocida es inválida se ignora el mensaje entero.
"""
from __future__ import annotations

import json

MIN_HB_S = 5
MIN_PUB_S = 10
IMMEDIATE, BATCH = "inmediato", "lote"
MODES = (IMMEDIATE, BATCH)
KEYS = ("hb_s", "pub_mode", "pub_s")


def defaults(heartbeat_s: float) -> dict:
    return {"hb_s": float(heartbeat_s), "pub_mode": IMMEDIATE, "pub_s": 60.0}


def _number(value) -> float | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    return float(value)


def parse(raw, current: dict) -> tuple[dict | None, str | None]:
    """(config nueva, None) si es válida; (None, motivo) si no. raw: bytes, str o dict."""
    if isinstance(raw, (bytes, bytearray)):
        try:
            raw = raw.decode("utf-8")
        except UnicodeDecodeError:
            return None, "no es UTF-8"
    if isinstance(raw, str):
        try:
            raw = json.loads(raw)
        except json.JSONDecodeError as e:
            return None, f"JSON inválido: {e.msg}"
    if not isinstance(raw, dict):
        return None, "se esperaba un objeto JSON"
    if not any(k in raw for k in KEYS):
        return None, f"no trae ninguna de {', '.join(KEYS)}"
    new = dict(current)
    if "hb_s" in raw:
        hb = _number(raw["hb_s"])
        if hb is None or hb < MIN_HB_S:
            return None, f"hb_s debe ser un número ≥ {MIN_HB_S} (llegó {raw['hb_s']!r})"
        new["hb_s"] = hb
    if "pub_mode" in raw:
        if raw["pub_mode"] not in MODES:
            return None, f"pub_mode debe ser {' o '.join(MODES)} (llegó {raw['pub_mode']!r})"
        new["pub_mode"] = raw["pub_mode"]
    if "pub_s" in raw:
        pub = _number(raw["pub_s"])
        if pub is None or pub < MIN_PUB_S:
            return None, f"pub_s debe ser un número ≥ {MIN_PUB_S} (llegó {raw['pub_s']!r})"
        new["pub_s"] = pub
    return new, None


def for_heartbeat(conf: dict) -> dict:
    """Los valores tal como van en el latido (enteros si no tienen decimales)."""
    def num(v):
        return int(v) if float(v).is_integer() else v
    return {"hb_s": num(conf["hb_s"]), "pub_mode": conf["pub_mode"], "pub_s": num(conf["pub_s"])}
