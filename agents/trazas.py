"""Trazas en Langfuse (T13), opcionales.

Si faltan las claves, si langfuse no carga o si Langfuse no responde, todo sigue funcionando sin trazas:
ningún error de Langfuse llega al que llama. Los errores del código propio sí se propagan.
Las claves salen de infra/.env (LANGFUSE_PUBLIC_KEY, LANGFUSE_SECRET_KEY, LANGFUSE_BASE_URL) y nunca se imprimen.
Con TRAZAS=off en el entorno (lo usan los tests) no se crea ningún cliente.
"""
from __future__ import annotations

import os
import sys
from contextlib import contextmanager
from pathlib import Path
from typing import Any

ENV_FILE = Path(__file__).resolve().parents[1] / "infra" / ".env"
TIMEOUT_S = 5
_estado: dict = {"cliente": None, "probado": False}


def _crear(publica: str, secreta: str, base_url: str | None):
    from langfuse import Langfuse, is_langfuse_span
    # Solo nuestras observaciones: el SDK de Anthropic emite su propio span por llamada y el costo saldría doble.
    return Langfuse(public_key=publica, secret_key=secreta, base_url=base_url, timeout=TIMEOUT_S,
                    should_export_span=is_langfuse_span)


def cliente():
    """El cliente Langfuse, o None si no hay trazas. Se crea una sola vez por proceso."""
    if os.environ.get("TRAZAS", "").lower() == "off":
        return None
    if _estado["probado"]:
        return _estado["cliente"]
    _estado["probado"] = True
    try:
        from agents.db import leer_env
        env = leer_env(ENV_FILE) if ENV_FILE.exists() else {}
        val = lambda k: os.environ.get(k) or env.get(k) or None  # noqa: E731
        publica, secreta = val("LANGFUSE_PUBLIC_KEY"), val("LANGFUSE_SECRET_KEY")
        if publica and secreta:
            lf = _crear(publica, secreta, val("LANGFUSE_BASE_URL"))
            if not lf.auth_check():  # claves o región mal: mejor sin trazas que enlaces que no existen
                raise PermissionError("credenciales rechazadas")
            _estado["cliente"] = lf
    except Exception as e:  # sin trazas, pero sin romper nada (nunca se muestran las claves)
        motivo = "claves o región rechazadas" if "401" in str(e) or isinstance(e, PermissionError) else type(e).__name__
        print(f"Aviso: Langfuse no disponible ({motivo}); sigo sin trazas.", file=sys.stderr)
        _estado["cliente"] = None
    return _estado["cliente"]


class _Obs:
    """Envuelve una observación: update() nunca lanza. Sin Langfuse, no hace nada."""

    def __init__(self, obs=None):
        self._obs = obs

    def update(self, **kw: Any) -> None:
        if self._obs is not None:
            try:
                self._obs.update(**kw)
            except Exception:
                pass

    @property
    def trace_id(self) -> str | None:
        return getattr(self._obs, "trace_id", None)


@contextmanager
def observacion(nombre: str, tipo: str = "span", **kw: Any):
    """Observación de Langfuse (span, agent, tool, generation, retriever...) como contexto.

    Anidadas, quedan dentro de la misma traza.
    """
    lf, cm, obs = cliente(), None, None
    if lf is not None:
        try:
            cm = lf.start_as_current_observation(name=nombre, as_type=tipo, **kw)
            obs = cm.__enter__()
        except Exception:
            cm = None
    if cm is None:
        yield _Obs()
        return
    try:
        yield _Obs(obs)
    except BaseException as e:
        _Obs(obs).update(level="ERROR", status_message=str(e)[:300])
        try:
            cm.__exit__(type(e), e, e.__traceback__)
        except Exception:
            pass
        raise
    else:
        try:
            cm.__exit__(None, None, None)
        except Exception:
            pass


@contextmanager
def sesion(session_id: str | None):
    """Agrupa en una sesión de Langfuse las observaciones creadas adentro (S5: una sesión por acción).
    Sin Langfuse o si falla, no hace nada."""
    lf, cm = cliente(), None
    if lf is not None and session_id:
        try:
            from langfuse import propagate_attributes
            cm = propagate_attributes(session_id=session_id)
            cm.__enter__()
        except Exception:
            cm = None
    try:
        yield
    finally:
        if cm is not None:
            try:
                cm.__exit__(None, None, None)
            except Exception:
                pass


def url_sesion(trace_id: str | None, session_id: str) -> str | None:
    """Enlace a la sesión, armado desde el de una traza (…/traces/<id> → …/sessions/<session_id>)."""
    u = url(trace_id)
    if not u or "/traces/" not in u:
        return None
    return u.split("/traces/")[0] + f"/sessions/{session_id}"


def url(trace_id: str | None) -> str | None:
    lf = cliente()
    if lf is None or not trace_id:
        return None
    try:
        return lf.get_trace_url(trace_id=trace_id)
    except Exception:
        return None


def enviar() -> bool:
    """Manda lo pendiente antes de que termine el proceso. False si no hay trazas o falló."""
    lf = cliente()
    if lf is None:
        return False
    try:
        lf.flush()
        return True
    except Exception:
        return False
