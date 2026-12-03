# Backlog · aindustrial-ops

## Fases de S2
- [ ] F0 · pipeline YOLO + PatchCore con recetas, latencia CPU medida
- [ ] F1 · API mínima: /health, /products, /product, /predict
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
