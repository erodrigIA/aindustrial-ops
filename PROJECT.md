# aindustrial-ops · servicio de inspección

> Archivo de contexto del proyecto. El agente lo lee al empezar cada fase y actualiza "Estado" al terminarla.

## Qué es
Servicio de inspección visual de piezas (hoy: tornillos) para el portafolio *Industrial AI Operations Copilot*.
YOLO26n encuentra cada pieza → recorte con 8 % de margen, cuadrado sin estirar → PatchCore da score 0–1 y heatmap → OK / NOK por pieza y por imagen.
Corre en una PC sin GPU NVIDIA (CPU / OpenVINO) y más adelante en un Jetson Orin Nano. Los modelos se entrenan en Colab (nunca acá).

## Arquitectura
- `app/pipeline.py` · `Inspector`: el único núcleo de inspección (lo usan el script, la API y el loop en vivo).
- `app/recipes.py` + `recipes/<producto>.yaml`: un producto = una receta (modelos, umbral, cámara, carpeta de fotos). Modelos en `models/<producto>/` (no van a git).
- `api/main.py` · FastAPI: la **única puerta** a los modelos. La app QEdge (repo `qedge`) es un cliente HTTP.
- (bloque 3) MQTT: evento por pieza en `planta/linea1/inspeccion`, latido del nodo en `planta/linea1/nodos/<node_id>/estado` con Last Will.

## Contrato de la API
`GET /health` · `GET /products` · `GET /product` · `PUT /product {"id"}` · `POST /predict` (multipart `file`, `?lang=es|en`)
Respuesta de `/predict`: `status` (OK|NOK|EMPTY), `n_screws`, `n_nok`, `screws[{id, box, yolo_conf, score, ok}]`, `timing_ms{yolo, patchcore, total}`, `model{product, recipe_version, yolo, patchcore, threshold}`, `piece_id`, `node_id`, `ts`, `image_b64`.
Errores de `/predict`: 400 imagen ilegible · 503 sin modelos · 500 `{status: "NOK", error, piece_id, node_id, ts}` si falla la inferencia.
`/health`: `status` (ok|degraded), `node_id`, `product`, `models_loaded`, `error` (motivo del degraded o null), `versions{api, model, torch, ultralytics, anomalib}`.
`PUT /product`: 404 si no existe la receta · 409 si faltan modelos · 500 si fallan al cargar (sigue el producto anterior).
Arranque: `uvicorn api.main:app --port 8000` · variables `QEDGE_PRODUCT` (default `screws`) y `NODE_ID` (default `pc-01`).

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
