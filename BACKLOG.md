# Backlog · aindustrial-ops

## Fases de S2
- [x] F0 · pipeline YOLO + PatchCore con recetas, latencia CPU medida (2026-12-03)
- [x] F1 · API mínima: /health, /products, /product, /predict (2026-12-03)
- [ ] F3 · MQTT: evento por pieza, latido + Last Will del nodo, SQLite de sesiones y alarmas (bloque 3)
- [ ] F4 · OpenVINO: YOLO (y PatchCore si sale) y comparación de latencia (bloque 4)
- [ ] F5 · loop en vivo (webcam o replay) + GET /stream MJPEG (bloque 5)
- [ ] Prueba rápida de YOLO en el Jetson (deseable)

## Después de S2
- [ ] Analytics con PostgreSQL + n8n (S3)
- [ ] Lote externo (desde MES o topic MQTT)
- [ ] Docker y Docker Compose (S6)
- [ ] TensorRT en el Jetson (S7)

## Pendientes de datos y modelos
- [ ] Segunda tanda de fotos para PatchCore con el protocolo de captura
- [ ] Entrenamiento local en CPU (YOLO ~20–60 min + PatchCore)
- [ ] Producto nuevo: tuercas (fotos, modelos, recipes/nuts.yaml)

## Ideas
- `scripts/inspect_image.py` con `--recipe` (usar `Inspector.from_recipe` en vez de constantes)
- `pytest` a secas: agregar la raíz del repo al path en `tests/conftest.py`
- Imprimir en el script la media de YOLO y PatchCore, no solo la última pasada
- Revisar posibles falsos NOK (4 de 5 fotos salen NOK) y el umbral 0.5
- Re-exportar el .pt en Colab ya en CPU, para no depender de `app/compat.py`
- API: límite de tamaño del archivo en `/predict` y CORS si QEdge corre en el navegador
- API: `/predict` serializa las inferencias con un lock (un Inspector); para más de un cliente a la vez, cola o varios workers
