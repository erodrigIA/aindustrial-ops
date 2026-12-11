import os
import sys
from pathlib import Path

os.environ["TRAZAS"] = "off"  # ningún test manda trazas a Langfuse (test_trazas usa uno falso)

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))


@pytest.fixture(scope="session", autouse=True)
def nodo_aislado(tmp_path_factory):
    """Ningún test toca data/ ni el broker real: SQLite en una carpeta temporal y MQTT falso."""
    import api.main as api_main
    from api.mqtt import MqttLink
    from fakes import FakeClient

    mp = pytest.MonkeyPatch()
    mp.setenv("DATA_DIR", str(tmp_path_factory.mktemp("data")))
    mp.setattr(api_main, "make_mqtt", lambda cfg, store, fn: MqttLink(cfg, store, fn, client=FakeClient()))
    yield
    mp.undo()
