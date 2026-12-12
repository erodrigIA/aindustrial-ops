# Backlog · aindustrial-ops

## Fases de S2
- [x] F0 · pipeline YOLO + PatchCore con recetas, latencia CPU medida (2026-12-03)
- [x] F1 · API mínima: /health, /products, /product, /predict (2026-12-03)
- [x] F3a · MQTT: evento por pieza, latido + Last Will del nodo, SQLite de sesiones, piezas y lote (2026-12-03)
- [x] F3b · alarmas de nodos (en QEdge, con el latido y el Last Will) (hecho en QEdge F3, tag f3-cierre)
- [x] F4 · OpenVINO: YOLO (y PatchCore si sale) y comparación de latencia (bloque 4) (2026-12-04)
- [x] F4b · PatchCore en OpenVINO (GPU Iris Xe → CPU → torch) y resize con antialias como el entrenamiento (2026-12-04)
- [x] F5 · loop en vivo (webcam o replay) + GET /stream MJPEG (bloque 5) (2026-12-04)

## S3
- [x] Analytics con PostgreSQL + n8n (2026-12-09): W1 piezas, W2 latidos, W3 resumen por hora y alerta de % NOK; corte de n8n de 5 min sin piezas perdidas. Sin RAG: pasa a S4 (ver `verify/S3.md`)

## S4 (cerrada 2026-12-11)
- [x] E1–E3 hechas: RAG con Haiku 5.5, evaluación 19/20 = 95 % (`eval/resultados_2026-12-09.md`)
- [x] m6 estaba mal planteada: EMPTY no genera aviso (regla en el manual); ahora "¿Qué pasa si una foto sale EMPTY?" (E3b, 2026-12-10)
- [x] `tools/evaluar.py`: con "No está", el motivo mira fuente y sección esperadas (E3b)
- [x] Formato del informe confirmado: temp/hum desde BigQuery (`sim-th01`); caída = 3 latidos perdidos según el intervalo de cada equipo (pc-01 90 s, KNOT 3 min) (E3b)
- [x] System de `responder()`: "no repitas la misma idea" (E3b)
- [x] `notebooks/man_04_yolo_openvino.ipynb` commiteado (aprobado por Ernest)
- [x] Informe en español o inglés: `tools/informe.py --idioma es|en` (falta que lo elija la pantalla: ver página Reports)
- [x] E4: agente LangGraph (3 herramientas de solo lectura), `tools/informe.py` (md, PDF, `inspeccion.informes`) y trazas en Langfuse (2026-12-11)
- [x] E5: evaluación final 20/20 = 100 % con Haiku (US$ 0.0099), 134 tests, `verify/S4.md` (2026-12-11)

## S5 (cerrada 2026-12-12)
- [x] E1: manual de referencia único en `data/referencia/` con versiones, `GET/PUT /reference`, tabla `inspeccion.acciones` (`06_acciones.sql`)
- [x] E2: agente que propone (`agents/proponer.py`), una llamada con acciones del manual vigente y controles en Python; `acciones.py proponer`
- [x] E3: revisor (`agents/revisor.py`) con SQL propio y el manual completo; `eval/casos_s5.yaml` 5/5 + 3/3 tras precisar la fila `sin_accion`
- [x] E4: `acciones.py ver | aprobar | rechazar | publicar`, MQTT `planta/linea1/acciones` (`07_acciones_mqtt.sql`), sesiones de Langfuse
- [x] E5: verificación y cierre, 214 tests, US$ 0.053 toda la fase (`verify/S5.md`)

## Después
- [ ] **F11 en QEdge** (repo qedge_fusion): botón "Manual de referencia" (Ver / Reemplazar con `GET/PUT /reference`) y lista de acciones pendientes con Aprobar / Rechazar (viene de S5)
- [ ] Manual de referencia en PDF o Word, además de `.md` (viene de S5)
- [ ] Aviso real al aprobar: mail o Telegram vía n8n, escuchando `planta/linea1/acciones` (viene de S5)
- [ ] Variación del revisor en casos con dos acciones válidas (a4 de `casos_s5.yaml`), por si se quiere ajustar (viene de S5)
- [ ] Sesión de Langfuse por lote sin alerta: #7 y #8 comparten `accion-lote-SCR-261210-01`; se podría usar el id de la fila (viene de S5)
- [ ] Prueba de publicar con el servicio de Mosquitto parado de verdad (necesita una consola de administrador; en S5 se simuló con `MQTT_PORT=1`) (viene de S5)
- [ ] Página **Reports** en QEdge: listar `inspeccion.informes`, ver el resumen, bajar el PDF y pedir un informe por lote o período, en el idioma de la pantalla (viene de S4)
- [ ] Prueba con los **sensores reales**: hoy temp/hum del informe vienen del sensor simulado `sim-th01` del KNOT (BigQuery); repetir el informe y `estado_equipos` con los sensores reales (viene de S4)
- [ ] Prueba rápida de YOLO en el Jetson (deseable; viene de S2)
- [ ] Lote externo (desde MES o topic MQTT): `PUT /lot` con `origin: "external"`
- [ ] Docker y Docker Compose (S6)
- [ ] TensorRT en el Jetson (S7)

### Pendientes F5 (vienen de S2)
- [ ] Falsos NOK en vivo: 2 de 3 tornillos buenos marcados NOK. Hipótesis: webcam a 640x480 contra 1920x1080 del entrenamiento (ya se fija 1920x1080 al abrir la cámara: volver a probar). Si sigue, reentrenar PatchCore con `data/raw/ronda2` (20 OK) y recalibrar el umbral con las 10 NOK
- [ ] Replay manual: la foto cambia rápido (cada `replay_s` s); dejarla quieta hasta el próximo `/trigger`
- [ ] YOLO OpenVINO cuenta distinto que torch (export fijo 1024x1024): probar `dynamic=True` o `imgsz` [576, 1024]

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
- Logs de MQTT (conectado / reconectado) no se ven con uvicorn: el logger `aindustrial.*` queda en WARNING; configurar logging en INFO
- `data/pieces/` crece sin límite: política de retención (días o GB) y limpieza
- La respuesta de `/predict` casi siempre dice `mqtt_status: pendiente` (el PUBACK llega ms después); QEdge puede reconsultar la pieza
- Probar Ctrl+C real en una consola (en F3 se probó el mismo apagado con `should_exit`)
- Id de sesión `S-0001` es por base local; con varios nodos, en el central conviene `node_id` + id
- Piezas con el mismo nombre en una sesión (p. ej. `WIN_20261203_01.jpg` subida dos veces) aparecen dos veces con el mismo `piece_id`; la imagen no se pisa (se guarda como `-2.jpg`), pero conviene renombrar el `piece_id` (`…-2`) o reemplazar la pieza anterior. Definir cuál
- Contar bytes publicados por MQTT (payload + overhead aprox.) por pieza y por sesión, y exponerlos en `/sessions`, para el control de consumo de datos en QEdge
- [x] PatchCore a OpenVINO (hecho en F4b con `model.to_openvino` de Anomalib): la conversión directa del `.pt` falla (`ov.convert_model` traza el LightningModule: "Patchcore is not attached to a Trainer"). Probar convertir el módulo interno `model.model` con entrada 1×3×256×256, o exportar con Anomalib (`engine.export(export_type="openvino")`) desde el checkpoint de Colab
- [x] OpenVINO ve también la GPU Iris Xe (`GPU`): PatchCore medido en F4b (173 ms por recorte contra 489 ms en CPU). Falta YOLO en GPU
- OpenVINO + torch en el mismo proceso: PatchCore (torch) anda 13–40 % más lento con YOLO en OpenVINO cargado (results/F4_bench.md). Probar `INFERENCE_NUM_THREADS` / `PERFORMANCE_HINT` en el compile de YOLO o `torch.set_num_threads`, y repetir el bench
- YOLO OpenVINO vs torch cuenta distinto (F4b): en `WIN_20261202_12_07_33_Pro.jpg` OpenVINO ve 4 tornillos y torch 5 (conf 0.195 contra 0.261, umbral 0.25), y las confianzas se corren unas centésimas. Probable: el export quedó fijo en 1024×1024 y el `.pt` usa un relleno mínimo según la forma de la foto. Probar export con `dynamic=True` o `imgsz` con la forma de la foto, y contar tornillos (no solo OK/NOK) en `bench_backends.py`
- Al compilar en GPU, el driver de Intel dejó `notebooks/kernel.errors.txt` (error de IGC con algún modelo de man_02). Con el PatchCore exportado no pasó; si vuelve a aparecer, anotar con qué modelo
