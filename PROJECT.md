# aindustrial-ops · servicio de inspección

> Archivo de contexto del proyecto. El agente lo lee al empezar cada fase y actualiza "Estado" al terminarla.

## Qué es
Servicio de inspección visual de piezas (hoy: tornillos) para el portafolio *Industrial AI Operations Copilot*.
YOLO26n encuentra cada pieza → recorte con 8 % de margen, cuadrado sin estirar → PatchCore da score 0–1 y heatmap → OK / NOK por pieza y por imagen.
Corre en una PC sin GPU NVIDIA (CPU / OpenVINO) y más adelante en un Jetson Orin Nano. Los modelos se entrenan en Colab (nunca acá).

## Arquitectura
- `app/pipeline.py` · `Inspector`: el único núcleo de inspección (lo usan el script, la API y el loop en vivo).
- `app/recipes.py` + `recipes/<producto>.yaml`: un producto = una receta (modelos, umbral, cámara, carpeta de fotos). Modelos en `models/<producto>/` (no van a git).
- Backends (F4, F4b): YOLO en OpenVINO CPU si está `<modelo>_openvino_model/`; PatchCore en OpenVINO según `anomaly.devices` (GPU → CPU) con el `.xml` de `anomaly.openvino_model` (`scripts/export_patchcore_openvino.py`) y caché de compilación en `models/ov_cache`. Si falla, torch con warning. PatchCore recibe siempre el recorte cuadrado con resize 256 de torchvision `antialias=True`, como en el entrenamiento.
- `api/main.py` · FastAPI: la **única puerta** a los modelos. La app QEdge (repo `qedge`) es un cliente HTTP.
- `api/store.py` · SQLite en `data/node.db` (sesiones, piezas, lotes; outbox MQTT) e imagen anotada de cada pieza en `data/pieces/<session_id>/<piece_id>.jpg`.
- `api/mqtt.py` · paho-mqtt 2.x: latido con Last Will y un evento por pieza (outbox con reintentos). Sin broker, la API sigue andando.
- `api/config.py` · variables de entorno con defaults.
- `api/live.py` · vivo (F5): fuente replay o webcam, hilo de video para `/stream` y hilo del modo auto. La inspección corre fuera del hilo de video, de a una, por el mismo camino que `/predict` (`inspect_and_record`).
- `infra/` (S3) · Docker Compose con `postgres:19.0` y `n8nio/n8n:3.5.5`, solo en localhost: PostgreSQL en **127.0.0.1:5433** (el 5432 del PC es del PostgreSQL de Odoo) y n8n en 127.0.0.1:5678. Variables en `infra/.env` (no va a git; ver `.env.example`). Uso, respaldo y restauración en `infra/README.md`.
  - `infra/sql/`: schema `inspeccion` (tablas `piezas`, `latidos`, `resumen_hora`, `alertas`; vistas `v_nok_por_hora`, `v_nok_por_lote`), se carga sola con un volumen nuevo. n8n guarda lo suyo en `public` de la misma base.
  - `infra/n8n/`: W1 piezas (MQTT `inspeccion` e `inspeccion/lote` → `piezas`, sin duplicados), W2 latidos (`nodos/+/estado` → `latidos`), W3 resumen (hh:05 → `resumen_hora` y alerta si % NOK > `NOK_ALERTA_PCT` con al menos `NOK_ALERTA_MIN` piezas).
  - Flujo: API → MQTT (Mosquitto del PC, :1883) → n8n (`host.docker.internal:1883`, client id fijo y sesión persistente) → PostgreSQL. La API no cambió: n8n escucha lo que ya publica.
  - `tools/s3_check.py` (pruebas: sin opciones, `--resumen`, `--comparar DESDE HASTA`) y `notebooks/s3_postgres.ipynb` (consulta las tablas y vistas).
- `agents/` (S4) · preguntas en español con Claude Haiku 5.5 (`RAG_MODELO` en `infra/.env`), solo lectura:
  - `rag.py`: RAG con embeddings locales (e5-small) en pgvector (schema `rag`, `tools/rag_indexar.py`), k=3, cita "archivo · sección"; si no está, "No está". Costo por llamada en `data/rag_costos.csv`.
  - `agente.py` (LangGraph): herramientas `buscar_docs`, `consultar_inspeccion` (SQL fijo de `datos.py`, usuario `aiops_lectura`) y `estado_equipos` (caída = 3 latidos según el intervalo de cada equipo; KNOT y sensor desde BigQuery con `bq.py`).
  - `trazas.py`: Langfuse opcional (tokens, costo, trozos); sin claves o sin red sigue todo sin trazas.
  - Consola: `tools/preguntar.py "…"` (RAG) y `--agente`; `tools/evaluar.py` (20 preguntas de `eval/preguntas_s4.yaml`).
- `agents/` (S5) · aprobación humana con dos agentes, sin control de máquina:
  - `referencia.py`: el **manual de referencia** en `data/referencia/` (`REFERENCIA_DIR`; fuera de git): `manual.md` vigente, `manual.json` (versión `aaaammdd_hhmmss`, sha256) y `anteriores/`. Valida, reemplaza y reindexa solo el manual (`rag_indexar.py --solo-referencia`, fuente `referencia/manual.md`). Semilla: `docs/calidad/manual_tornillos.md`. Las acciones posibles son las filas de su sección "## Acciones"; el agente nunca lo modifica (lo reemplaza el usuario por `PUT /reference`).
  - `proponer.py` (agente 1): una llamada a Haiku con herramienta forzada; enum con las acciones del manual vigente, busca solo en el manual, números de `datos.py`; controles en Python (acción, números, citas).
  - `revisor.py` (agente 2, `REVISOR_MODELO`): controles en Python con SQL propio y el manual vigente; si fallan objeta sin Claude; si pasan, una llamada con el manual completo. Veredicto `de_acuerdo|objeta` + acción sugerida.
- `tools/acciones.py proponer · revisar · listar · ver · aprobar · rechazar · publicar` (S5) · estado en `inspeccion.acciones` (`infra/sql/06`, `07`): propuesta y revisión en jsonb, `pendiente|aprobada|rechazada`, quién, cuándo, comentario, `publicado_en`. Solo una persona aprueba o rechaza, una sola vez; lo aprobado sale por MQTT `{prefix}/acciones`. Langfuse: sesión `accion-<alerta_id>` o `accion-lote-<lote>`. Evaluación: `tools/evaluar.py --s5` con `eval/casos_s5.yaml`.
- `tools/informe.py --lote X | --desde --hasta [--idioma es|en]` (S4) · informe de inspección con el formato de `docs/calidad/formato_informe.md`: números por SQL, una llamada a Claude para diagnóstico y recomendaciones; md y PDF en `data/informes/` y fila en `inspeccion.informes`.

## Contrato de la API
> QEdge copia esta sección tal cual. Claves en inglés; `ts` en ISO 8601 con zona.

**Endpoints**
- `GET /health` → `status` (ok|degraded), `node_id`, `product`, `lot`, `session_id` (abierta o null), `models_loaded`, `backend` (el de YOLO: torch|openvino), `backends{yolo, patchcore}` (igual que en `model`), `load{seconds, warnings[]}` (carga de modelos al arrancar y avisos de fallback, o null), `error` (motivo del degraded o null), `mqtt{connected, pending, error}`, `versions{api, model, torch, ultralytics, anomalib, openvino}`.
- `model` (en `/health` → `versions`, `/predict` y el latido MQTT) = `{product, recipe_version, yolo, patchcore, threshold, backends}`; `backends` es el backend real de cada modelo: `"torch"`, `"openvino:CPU"` o `"openvino:GPU"` (por ejemplo `{"yolo": "openvino:CPU", "patchcore": "openvino:GPU"}`).
- `GET /products` · `GET /product` (receta activa + `threshold`) · `PUT /product {"id"}`: 404 si no existe la receta · 409 si faltan modelos · 500 si fallan al cargar (sigue el anterior). Si cambia el producto, la sesión se cierra y el lote vuelve a auto.
- `POST /predict` (multipart `file`, `?lang=es|en`, `?source=explorer|replay|webcam`, default `explorer`) → `status` (OK|NOK|EMPTY), `n_screws`, `n_nok`, `screws[{id, box, yolo_conf, score, ok}]`, `timing_ms{yolo, patchcore, total}`, `backend`, `model{product, recipe_version, yolo, patchcore, threshold, backends}`, `piece_id`, `node_id`, `ts`, `lot`, `session_id`, `source`, `record_id` (id de la pieza en la base), `mqtt_status` (pendiente|enviado|error; casi siempre `pendiente` en la respuesta porque el PUBACK llega después), `image_b64`.
  Errores: 400 imagen ilegible · 422 fuente desconocida · 503 sin modelos · 500 `{status: "NOK", error, piece_id, node_id, ts, lot, session_id, source, record_id, mqtt_status}` si falla la inferencia (también se guarda y se publica).
- `GET /lot` → `{lot, origin: auto|manual, product}` · `PUT /lot {"lot": "...", "origin": "manual"}` o `{"origin": "auto"}` (genera el siguiente). 422 sin lote en manual · 409 sin producto. Si cambia el lote, la sesión se cierra.
  Lote auto: `<lot_prefix de la receta>-aammdd-nn` (por ejemplo `SCR-261203-01`), `nn` arranca en 01 por día y producto. Al reiniciar la API se retoma el último lote del día.
- Sesiones: se abre una sola en el primer `/predict` y se cierra y abre otra si cambia producto, lote o fuente. Id `S-0001`, `S-0002`…
  `POST /sessions/start {"source"}` (cierra la abierta y abre otra) · `POST /sessions/stop` → `{session}` (la cerrada o null).
  `GET /sessions?since=ISO&lot=&only_nok=bool` (más nuevas primero) → `[{id, node_id, product, lot, source, started_at, ended_at, pieces, nok}]`; 400 si `since` no es una fecha.
  `GET /sessions/{id}/pieces` → `[{id, session_id, piece_id, ts, status, n_parts, n_nok, total_ms, image_path, mqtt_status, mqtt_attempts, mqtt_error, backend, backends}]` (`backend` y `backends` como en `/predict`; null en piezas viejas); 404 si no existe.
- `GET /pieces/{id}/image` → JPEG anotado (calidad 80); 404 si no hay.
- Manual de referencia (S5; `agents/referencia.py`, carpeta `REFERENCIA_DIR`, default `data/referencia`). Lo ve y lo reemplaza el usuario; el agente no lo cambia.
  `GET /reference` → el manual vigente (`text/markdown; charset=utf-8`) con headers `X-Reference-Version` (`aaaammdd_hhmmss`, cuándo se guardó) y `X-Reference-Sha256`.
  `GET /reference/info` → `{version, fecha, sha256, acciones: [ids de la sección "## Acciones"], anteriores: n}`.
  `PUT /reference` (multipart `file` `.md`, `?user=` opcional) → 200 con lo de `/reference/info` + `reindex` (ok|error) y `reindex_error` si falló (el manual queda reemplazado igual). 422 `{errors: [...]}` si no valida (no es `.md`, no es UTF-8, pesa 1 MB o más, no tiene título `# …`, falta `## Acciones` o su tabla no tiene filas, ids no `snake_case` o repetidos) y sigue el vigente. El anterior pasa a `anteriores/manual_<version>.md` y se reindexa solo el manual (`tools/rag_indexar.py --solo-referencia`, en un subproceso).
- Vivo (F5). Config en la sección `live` de la receta: `source` (replay|webcam), `replay_dir` (data/raw/ronda2), `replay_s` (3), `webcam` (índice; la receta de screws usa 1, la cámara USB de las fotos), `width` × `height` (1920 × 1080, se fijan al abrir la cámara; si no los da, sigue con lo que dé, avisa en el log y `GET /live` → `resolution` lo muestra), `mode` (manual|auto), `auto_s` (5), `fps` (5). El vivo no arranca solo: lo arrancan `/stream`, `/trigger`, `PUT /live` o `POST /live/start`.
  `GET /live` → config + `{running, busy, frames, resolution, error}` · `PUT /live {source?, replay_dir?, replay_s?, webcam?, width?, height?, mode?, auto_s?, fps?}` (cambia y rearranca; 422 valor inválido · 409 si la fuente no abre) · `POST /live/start` · `POST /live/stop` · `GET /live/cameras` → `[{index, name, width, height, in_use}]` (prueba los índices 0–3; tarda ~2 s por cámara). La cámara se abre en MJPG con `width` × `height` y un hilo la lee de corrido (leyendo a `fps`, DirectShow da cuadros rayados).
  `GET /stream?frames=0` → MJPEG (`multipart/x-mixed-replace; boundary=frame`), 960 px de ancho, con las cajas de la última inspección (verde OK, rojo NOK) mientras siga la misma foto (replay) o 3 s (webcam); `frames=n` corta después de n frames.
  `POST /trigger` → inspecciona el frame actual con el pipeline completo; responde y registra igual que `/predict` (`source` = replay|webcam, `piece_id` = nombre de la foto o `cam<n>-aaaammdd_hhmmss_mmm`). 409 si hay otra inspección en curso o todavía no hay imagen · 503 sin modelos. En modo `auto` lo mismo cada `auto_s` s (si hay una en curso, saltea el turno).
  `GET /live/stats` → `{session_id, total, ok, nok, empty, pct_nok, last{piece_id, ts, status, n_screws, n_nok, screws, timing_ms, backend, backends, error, record_id, mqtt_status} | null, live{…}}` de la sesión del vivo.

**Topics MQTT** (`MQTT_PREFIX` = `planta/linea1`, qos 1)
- `{prefix}/nodos/{node_id}/estado` · **retained**:
  - Last Will `{"node_id", "status": "offline", "ts"}` (el `ts` es el de la conexión);
  - al conectar `{"node_id", "status": "online", "ts"}`;
  - latido cada `hb_s` s `{"node_id", "status": "online", "ts", "api_url", "product", "lot", "session_id", "pieces_today", "model": {...}, "uptime_s", "hb_s", "pub_mode", "pub_s", "outbox_pendientes"}`;
  - al apagar la API (Ctrl+C) `{"node_id", "status": "offline", "ts"}` y desconexión limpia.
- `{prefix}/nodes/{node_id}/config` · **retained**, lo publica QEdge, el nodo se suscribe: `{"hb_s": 60, "pub_mode": "inmediato" | "lote", "pub_s": 60}` (puede venir parcial; mínimos `hb_s` ≥ 5, `pub_s` ≥ 10; inválida → warning en el log y se ignora). La config aplicada queda en `data/node.db` (tabla `node_config`) y sobrevive a reinicios; sin config vale `hb_s` = `HEARTBEAT_S`, `inmediato`, `pub_s` 60.
- `{prefix}/inspeccion` · **no retained**, modo `inmediato`: un evento por pieza al terminarla = el JSON de `/predict` sin `image_b64`, `record_id` ni `mqtt_status`, con `node_id`, `lot`, `session_id` y `source`.
- `{prefix}/inspeccion/lote` · **no retained**, modo `lote`: cada `pub_s` s, si hay pendientes, un mensaje `{"node_id", "ts", "n", "piezas": [evento + "record_id", …]}` (hasta 200 por mensaje, en orden).
- `{prefix}/acciones` · **no retained**, qos 1 (S5; lo publica `tools/acciones.py`, no la API): una acción **aprobada por una persona** `{"action_id", "lot", "alert_id" (null si fue por lote), "action" (id de la tabla Acciones del manual), "status": "approved", "approved_by", "approved_at", "comment", "reference_version" (versión del manual que usó la propuesta), "reviewer_verdict" (de_acuerdo|objeta), "ts"}`. Lo rechazado no se publica. Sin broker o sin PUBACK en 10 s, la aprobación queda guardada con `publicado_en` null y `acciones.py publicar` la reintenta (una sola vez por acción).
- Outbox (store-and-forward): la pieza se guarda `pendiente` en `node.db` antes de publicarse y pasa a `enviado` con el PUBACK. Se vacía en orden de id y de a un vaciado por vez: una pieza nueva no se adelanta a las que esperan y una pieza en vuelo no se vuelve a mandar. Sin broker no se cuentan intentos (espera y sale al reconectar). Si `publish` falla o no llega el PUBACK en 10 s, cuenta un intento y se reintenta cada 10 s; a los 5 queda `error` con el motivo.

**Arranque:** `uvicorn api.main:app --port 8000` · variables (default): `INFERENCE_BACKEND` (sin definir: el `backend` de la receta, si no openvino; `torch` fuerza torch en los dos modelos), `QEDGE_PRODUCT` (screws), `NODE_ID` (pc-01), `API_URL` (http://localhost:8000), `MQTT_HOST` (localhost), `MQTT_PORT` (1883), `MQTT_PREFIX` (planta/linea1), `HEARTBEAT_S` (5), `DATA_DIR` (data).

## Reglas
- Claves de datos en inglés; textos para personas en ES/EN.
- Fail-safe: si la inferencia falla, NOK + `error`. Nunca OK por defecto.
- La IA entrega una señal; no controla la máquina (PLC y E/S 24 V fuera de alcance).
- Entorno: Windows, PowerShell, venv `.venv`, torch CPU, `ultralytics==8.4.226`, `anomalib==2.8.0`.

## Estado
| Fase | Estado | Fecha | Nota |
|---|---|---|---|
| F0 · pipeline + recetas | hecho | 2026-12-03 | CPU: total ~1.3–2.0 s con 2 tornillos; PatchCore ≈ 0.5–0.8 s por tornillo. `app/compat.py` carga el .pt de Colab en Windows |
| F1 · API mínima | hecho | 2026-12-03 | `api/main.py`; `/predict` ≈ 1.07 s ida y vuelta con 2 tornillos (en línea con F0); degraded + 503 sin modelos · después del cierre: la franja de una foto OK ya no dice "NOK 0" (`f32b100`, pedido desde QEdge F2) |
| F3a · MQTT, sesiones y lote en el nodo | hecho | 2026-12-03 | Latido 5 s + Last Will, evento por pieza con outbox (pendiente → enviado), SQLite `data/node.db`, lote auto `SCR-aammdd-nn`; con el broker caído `/predict` sigue y las piezas salen al volver |
| F4 · OpenVINO para YOLO | hecho | 2026-12-04 | Backend configurable con fallback a torch; YOLO 1.24–1.62× más rápido en CPU; el total no mejoraba porque PatchCore seguía en torch (`results/F4_bench.md`) |
| F4b · PatchCore en OpenVINO | hecho | 2026-12-04 | GPU Iris Xe → CPU → torch; resize con antialias como el entrenamiento. PatchCore por recorte: torch 664 ms, OV CPU 489 ms, OV GPU 173 ms; AUROC 0.908 / 0.908 / 0.912. Foto con 4–5 tornillos: ~1.3 s contra ~3.5–5.3 s en torch |
| F5 · inspección en vivo | hecho | 2026-12-04 | `api/live.py`: replay o webcam (índice y 1920×1080 fijos), `/stream` MJPEG, `/trigger`, modo auto, `/live/stats`, `/live/cameras`; la inspección corre fuera del hilo de video. Pendientes en BACKLOG "Pendientes F5" (falsos NOK en vivo) |

| S3 · analytics con n8n + PostgreSQL | hecho | 2026-12-09 | `infra/`: PostgreSQL (5433) + n8n en Docker; W1/W2/W3 cargan piezas y latidos desde MQTT, resumen por hora y alerta de % NOK. 15 min de replay: 177 = 177 piezas entre `node.db` y PostgreSQL; % NOK por lote igual que Data Producto de QEdge (85.3 %). Corte de n8n de 5 min: 0 piezas perdidas (Mosquitto las guarda en la sesión persistente). Sin RAG (pasa a S4). Detalle en `verify/S3.md` |
| S5 · aprobación humana + dos agentes | hecho | 2026-12-12 | Manual de referencia único (`GET/PUT /reference`, versiones en `data/referencia/`); agente que propone y revisor con controles en Python; `tools/acciones.py` para aprobar/rechazar una sola vez y publicar en `planta/linea1/acciones`. Evaluación `casos_s5.yaml` 5/5 + 3/3 (corrida 4; variación conocida del revisor en a4). ≈ US$ 0.0007 por acción. 214 tests. Detalle en `verify/S5.md` |
| S4 · RAG + agente LangGraph + informe | hecho | 2026-12-11 | RAG con Haiku 5.5 y pgvector: 20/20 = 100 % en `eval/preguntas_s4.yaml` (US$ 0.0099 las 20). Agente con 3 herramientas de solo lectura (usuario `aiops_lectura`). `tools/informe.py`: informe de `SCR-261209-01` (84,9 % NOK) en md, PDF y `inspeccion.informes`, US$ 0.001. Trazas en Langfuse. 134 tests. Detalle en `verify/S4.md` |

**S2 completa (2026-12-04):** F0–F5 cerradas, con F3b de alarmas hecha en QEdge. La prueba de YOLO en el Jetson y los "Pendientes F5" pasaron a "Después" en BACKLOG.

**S3 completa (2026-12-09):** n8n + PostgreSQL andando en PC1 con la API sin cambios.

**S4 completa (2026-12-11):** RAG, agente LangGraph, informe y Langfuse con la API y los topics sin cambios. Pendientes (página Reports de QEdge, sensores reales) en BACKLOG.

**S5 completa (2026-12-12):** propuesta, revisión y aprobación humana de acciones con el manual de referencia como única fuente; la API solo sumó `/reference`, los topics existentes no cambiaron (nuevo `{prefix}/acciones`). Pendientes (F11 en QEdge, aviso vía n8n) en BACKLOG.
