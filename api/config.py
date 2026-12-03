"""Configuración del nodo por variables de entorno (con defaults). Se lee al arrancar la API."""
from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


@dataclass(frozen=True)
class Config:
    node_id: str = "pc-01"
    api_url: str = "http://localhost:8000"
    mqtt_host: str = "localhost"
    mqtt_port: int = 1883
    mqtt_prefix: str = "planta/linea1"
    heartbeat_s: float = 5.0
    data_dir: Path = ROOT / "data"
    product: str = "screws"

    @property
    def topic_status(self) -> str:
        return f"{self.mqtt_prefix}/nodos/{self.node_id}/estado"

    @property
    def topic_inspection(self) -> str:
        return f"{self.mqtt_prefix}/inspeccion"

    @property
    def topic_batch(self) -> str:
        """Modo lote: un mensaje con varias piezas."""
        return f"{self.mqtt_prefix}/inspeccion/lote"

    @property
    def topic_config(self) -> str:
        """Config remota (retenida) que publica QEdge."""
        return f"{self.mqtt_prefix}/nodes/{self.node_id}/config"


def load() -> Config:
    env = os.environ.get
    return Config(
        node_id=env("NODE_ID", "pc-01"),
        api_url=env("API_URL", "http://localhost:8000"),
        mqtt_host=env("MQTT_HOST", "localhost"),
        mqtt_port=int(env("MQTT_PORT", "1883")),
        mqtt_prefix=env("MQTT_PREFIX", "planta/linea1").rstrip("/"),
        heartbeat_s=float(env("HEARTBEAT_S", "5")),
        data_dir=Path(env("DATA_DIR", str(ROOT / "data"))),
        product=env("QEDGE_PRODUCT", "screws"),
    )
