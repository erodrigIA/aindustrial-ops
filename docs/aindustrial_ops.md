# aindustrial-ops · servicio de inspección (referencia)

Estado al 2026-12-05. Las rutas y líneas son del repo `aindustrial-ops`, rama `main`. El contrato detallado de cada endpoint y topic está en `PROJECT.md` ("Contrato de la API"); este documento lo ordena y lo ubica en el código.

## Qué es

Un **servicio sin interfaz propia**: una API HTTP (FastAPI) que inspecciona fotos de piezas (hoy tornillos) y publica los resultados por MQTT.

**Cómo inspecciona una foto:**
1. YOLO26n encuentra cada pieza.
2. La recorta con 8 % de margen y la deja cuadrada, sin estirarla.
3. PatchCore le da un score de 0 a 1 y un heatmap.
4. Con eso resulta OK, NOK o EMPTY, por pieza y por imagen.

**Quién lo usa:**
- **QEdge** (repo `qedge`) es la interfaz: un cliente HTTP de esta API.
- **El navegador** sirve para dos cosas: `http://localhost:8000/stream` muestra el video en vivo con las cajas, y `http://localhost:8000/docs` muestra la documentación automática de FastAPI.

**Dónde corre:** en una PC sin GPU NVIDIA (CPU, OpenVINO con GPU Intel) y más adelante en un Jetson Orin Nano. Los modelos se entrenan en Colab, nunca en esta PC.

## Cómo se corre

```powershell
cd C:\aindustrial-ops
.venv\Scripts\python.exe -m uvicorn api.main:app --port 8000
```

- **Python 3.11.9**, con el `.venv` del repo.
- **Dependencias** (`requirements.txt`):
  - API: fastapi 0.165.1, uvicorn 0.55.0;
  - MQTT: paho-mqtt 2.2.0;
  - modelos: torch 2.15.0+cpu, torchvision 0.29.2, ultralytics 8.4.226 (YOLO), anomalib 2.8.0 (PatchCore);
  - inferencia: openvino 2026.5.0, onnxscript 0.7.2 (solo para exportar);
  - otras: pillow, pyyaml.
- **Sin broker MQTT** la API funciona igual: las piezas quedan pendientes y salen cuando vuelve el broker.
- **Tests:** `python -m pytest -q`. `tests/test_mqtt_broker.py` se saltea si no hay Mosquitto en `localhost:1883`.

### Variables de entorno

Definidas en `api/config.py:41-51`; `INFERENCE_BACKEND` se lee en `app/pipeline.py:65`.

| Variable | Default | Para qué |
|---|---|---|
| `NODE_ID` | `pc-01` | id del nodo en MQTT y en cada pieza |
| `API_URL` | `http://localhost:8000` | va en el latido |
| `MQTT_HOST` / `MQTT_PORT` | `localhost` / `1883` | broker |
| `MQTT_PREFIX` | `planta/linea1` | prefijo de todos los topics |
| `HEARTBEAT_S` | `5` | latido por defecto, hasta que QEdge mande otra config |
| `DATA_DIR` | `data` | base SQLite e imágenes |
| `QEDGE_PRODUCT` | `screws` | receta que se carga al arrancar |
| `INFERENCE_BACKEND` | (receta) | `torch` fuerza torch en los dos modelos |

## Estructura

| Archivo | Qué hace |
|---|---|
| `app/pipeline.py` | `Inspector` (`:170`), el **único núcleo** de inspección: lo usan el script, la API y el vivo. `from_recipe` (`:197`), `inspect` (`:209`). Backends y fallback: `resolve_backend` (`:59`), `load_patchcore` (`:100`), `OpenVinoPatchcore` (`:84`). Preproceso: `square_pad` (`:136`), `patchcore_input` (`:152`), `expand_box` (`:163`) |
| `app/recipes.py` | recetas: `load_recipe` (`:11`), `list_recipes` (`:19`), `models_present` (`:24`) |
| `app/compat.py` | `TorchInferencer` (`:27`): carga en Windows el `.pt` de PatchCore entrenado en Colab |
| `recipes/screws.yaml` | receta del producto: modelos, umbral, resize, backend, lote, vivo |
| `api/main.py` | FastAPI: endpoints, estado (`node_status` `:147`), arranque (`lifespan` `:157`), registro de cada pieza (`_record` `:348`, `inspect_and_record` `:361`) |
| `api/live.py` | vivo: `ReplaySource` (`:43`), `WebcamSource` (`:81`), `list_cameras` (`:140`), `Live` (`:169`) con el hilo de video y el del modo auto |
| `api/store.py` | SQLite `data/node.db` + imágenes de las piezas (`Store`) |
| `api/mqtt.py` | `MqttLink`: latido con Last Will, config remota, outbox store-and-forward |
| `api/node_config.py` | config remota del nodo: `defaults` (`:19`), `parse` (`:29`), `for_heartbeat` (`:63`) |
| `api/config.py` | variables de entorno y topics |
| `scripts/` | `inspect_image.py` (inspección por consola), `export_patchcore_openvino.py`, `eval_patchcore.py` (AUROC y latencia), `bench_backends.py`, preparación de datos |
| `notebooks/` | pruebas manuales (`man_01`…`man_04`); sus salidas no van a git |
| `edge/`, `infra/`, `services/`, `agents/`, `configs/` | vacías (`.gitkeep`): reservadas para el Jetson (S7) y lo que venga |

## Recetas (un producto = un YAML)

`recipes/screws.yaml`. Para agregar un producto, se copia el archivo y se cambian `id`, los nombres y los modelos (en `models/<producto>/`); no hace falta tocar código.

| Bloque | Campos |
|---|---|
| general | `id`, `version`, `name{es,en}`, `part_name`, `icon`, `lot_prefix` (`SCR`) |
| `detector` (YOLO) | `model`, `imgsz` 1024, `conf` 0.25 |
| `anomaly` (PatchCore) | `model`, `threshold` 0.5, `crop_margin` 0.08, `square`, `resize` 256, `backend` openvino, `devices` [GPU, CPU], `openvino_model` (.xml) |
| `live` | `source` replay \| webcam, `replay_dir`, `replay_s` 3, `webcam` 1, `width` × `height` 1920 × 1080, `mode` manual \| auto, `auto_s` 5, `fps` 5 |

**Backends:**
- **YOLO** corre en OpenVINO CPU si existe `<modelo>_openvino_model/`; si no, en torch.
- **PatchCore** intenta OpenVINO en GPU, después en CPU, y si los dos fallan usa torch. Cada fallback deja un aviso en `/health` → `load.warnings`.
- **Tiempos medidos de PatchCore por recorte:** torch 664 ms, OpenVINO CPU 489 ms, OpenVINO GPU 173 ms.

## Endpoints (HTTP)

Todos en `api/main.py`. Las respuestas completas están en `PROJECT.md`.

| Método y ruta | Línea | Qué hace |
|---|---|---|
| `GET /health` | `:206` | estado (ok \| degraded), node_id, producto, lote, sesión, modelos y backends, carga, MQTT, versiones |
| `GET /products` | `:233` | recetas disponibles |
| `GET /product` · `PUT /product {"id"}` | `:238`, `:250` | receta activa · cambiarla (404 / 409 / 500) |
| `GET /lot` · `PUT /lot` | `:278`, `:283` | lote actual · manual o siguiente auto (`SCR-aammdd-nn`) |
| `POST /sessions/start` · `POST /sessions/stop` | `:307`, `:314` | abrir o cerrar la sesión |
| `GET /sessions?since&lot&only_nok` | `:319` | sesiones, las más nuevas primero |
| `GET /sessions/{id}/pieces` | `:327` | piezas de una sesión, con su estado MQTT y backend |
| `GET /pieces/{id}/image` | `:334` | JPEG anotado de la pieza |
| `POST /predict` (multipart `file`, `?lang`, `?source`) | `:388` | inspecciona una foto, la guarda y la publica; devuelve el resultado + `image_b64` |
| `GET /live` · `PUT /live` | `:428`, `:433` | config y estado del vivo · cambiarla en caliente |
| `GET /live/cameras` | `:445` | cámaras conectadas (índice, nombre, resolución) |
| `POST /live/start` · `POST /live/stop` | `:452`, `:458` | arrancar o parar el vivo |
| `GET /stream?frames=n` | `:464` | video MJPEG con las cajas de la última inspección |
| `POST /trigger` | `:486` | inspecciona el frame actual (409 si hay otra en curso) |
| `GET /live/stats` | `:499` | contadores de la sesión en vivo y la última pieza |

**Sesiones:** se abre una en la primera inspección, y se cierra y abre otra si cambia el producto, el lote o la fuente.

**Errores:**
- 503 sin modelos.
- 400 imagen ilegible.
- 422 fuente desconocida o valor inválido.
- Si falla la inferencia: **NOK con `error`**, que se guarda y se publica igual. Nunca da OK por defecto.

## MQTT

Prefijo `planta/linea1`, qos 1. Topics en `api/config.py:23-38`; lógica en `api/mqtt.py`.

| Topic | Retained | Qué |
|---|---|---|
| `nodos/<node_id>/estado` | sí | Last Will `offline`; `online` al conectar; latido cada `hb_s` s; `offline` al apagar |
| `nodes/<node_id>/config` | sí | lo publica QEdge; el nodo lo aplica y lo guarda (`{"hb_s", "pub_mode", "pub_s"}`) |
| `inspeccion` | no | modo `inmediato`: un evento por pieza |
| `inspeccion/lote` | no | modo `lote`: cada `pub_s` s, `{"node_id", "ts", "n", "piezas": [...]}` (hasta 200 piezas) |

**Latido:** `node_id`, `status`, `ts`, `api_url`, `product`, `lot`, `session_id`, `pieces_today`, `model`, `uptime_s`, `hb_s`, `pub_mode`, `pub_s`, `outbox_pendientes` (`api/main.py:147-153` + `MqttLink.heartbeat_payload`).

**Evento de una pieza (real):**

```json
{"status": "NOK", "n_screws": 1, "n_nok": 1,
 "screws": [{"id": 1, "box": [423, 620, 1379, 947], "yolo_conf": 0.731, "score": 0.708, "ok": false}],
 "timing_ms": {"yolo": 145.0, "patchcore": 513.3, "total": 658.3}, "backend": "openvino",
 "model": {"product": "screws", "recipe_version": 1, "yolo": "yolo26n_screws_best.pt",
           "patchcore": "patchcore_screws_square.pt", "threshold": 0.5,
           "backends": {"yolo": "openvino:CPU", "patchcore": "openvino:GPU"}},
 "piece_id": "WIN_20261202_11_53_22_Pro", "node_id": "pc-01", "ts": "2026-12-04T18:03:09.804-03:00",
 "lot": "SCR-261204-02", "session_id": "S-0012", "source": "explorer"}
```

**Outbox (store-and-forward):**
- Cada pieza se guarda como `pendiente` antes de publicarse y pasa a `enviado` con el PUBACK.
- Sale en orden de id, sin adelantarse ni duplicarse.
- Sin broker espera, sin contar intentos.
- Si falla el envío o no llega el PUBACK en 10 s, reintenta. Al quinto intento queda en `error` con el motivo. Nunca se borra.

## Almacenamiento

- **Base:** SQLite en `data/node.db`, con el esquema en `api/store.py:19-60`.
- **Imágenes anotadas:** `data/pieces/<session_id>/<piece_id>.jpg`, en JPEG de calidad 80.
- `data/`, `models/` y `config.yaml` no van a git.

| Tabla | Clave | Columnas principales |
|---|---|---|
| `sessions` | `id` (`S-0001`…) | `node_id`, `product`, `lot`, `source`, `started_at`, `ended_at`, `pieces`, `nok` |
| `pieces` | `id` autoincremental (= `record_id`) | `session_id`, `piece_id`, `ts`, `status`, `n_parts`, `n_nok`, `total_ms`, `json` (el evento completo), `image_path`, `mqtt_status`, `mqtt_attempts`, `mqtt_error` |
| `lots` | sin clave | `lot`, `product`, `origin` (auto \| manual), `created_at` |
| `node_config` | `id = 1` | `json` de la config remota aplicada, `applied_at` |

**Timestamps:** ISO 8601 con la zona local, por ejemplo `2026-12-04T18:03:09.804-03:00` (`now_iso`, `api/store.py:72`).

**Claves:**
- `piece_id` **no es único**: es el nombre de la foto, y la misma foto puede inspeccionarse varias veces.
- Fuera del nodo, la clave de una pieza es `(node_id, record_id)`.

## Trabajo sin terminar (copia local, sin commitear)

- **Contador de bytes MQTT del nodo:** `api/netmeter.py`, cambios en `api/mqtt.py` y `api/store.py` (tabla `net_usage`) y `tests/test_netmeter.py`. Agrega `net` (bytes de hoy y del mes) al latido. Falta decidir si se termina o se descarta.
- **Notebook de YOLO en OpenVINO:** `notebooks/man_04_yolo_openvino.ipynb` y `MAN_04_instrucciones.md`.
