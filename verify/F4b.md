# Verificación F4b · PatchCore en OpenVINO (GPU Iris Xe → CPU → torch)

## Pre-proceso (igual al entrenamiento)
- [x] `app/pipeline.py`: recorte con margen → `square_pad` → tensor float 0..1 `[1,3,H,W]` → `resize([256, 256], antialias=True)` de torchvision; ese tensor entra al modelo en cualquier backend
- [x] La normalización ImageNet la sigue haciendo el modelo (no se duplica); el heatmap de 256×256 se dibuja como antes
- [x] Test: salida `[1,3,256,256]`, rango 0..1, y un recorte de 1000 px da distinto con `antialias=True` que con `False`

## Export
- [x] `python scripts/export_patchcore_openvino.py --recipe recipes/screws.yaml` genera `models/screws/patchcore_ov/weights/openvino/patchcore_screws_square.xml`; imprime ruta, tamaño, entrada `[?,3,256,256]` y salidas `pred_score, pred_label, anomaly_map, pred_mask`
- [x] `onnxscript` en `requirements.txt`

## Backend
- [x] `openvino.Core()` con `CACHE_DIR` = `models/ov_cache`
- [x] Orden de dispositivos en la receta (`anomaly.devices`, por defecto `[GPU, CPU]`), después torch; si compilar o la inferencia de prueba falla, se loguea el motivo y pasa al siguiente
- [x] Sin el `.xml`: torch con un warning que dice que hay que correr el script de export
- [x] Se compila al arrancar la API (lifespan), no en el primer `/predict`; `/health` muestra el estado de carga
- [x] `INFERENCE_BACKEND=torch` sigue forzando torch (mecanismo de F4)
- [x] Fail-safe: si la inferencia falla, NOK + `error` (nunca OK por defecto)

## Contrato
- [x] `model.backends = {"yolo": "openvino:CPU", "patchcore": "openvino:GPU"}` en `/predict`, `/health` y el latido MQTT
- [x] `PROJECT.md` actualizado (contrato y Estado)

## Tests
- [x] Paridad torch vs OpenVINO CPU en 5 recortes de `data/patchcore_screws`: |dif| de score < 0.02
- [x] Paridad torch vs OpenVINO GPU: |dif| < 0.03 (skip sin GPU)
- [x] Fallback: si GPU y CPU fallan al compilar → torch, y el resultado lo informa
- [x] `python -m pytest -q` en verde

## Medición (API y QEdge cerrados, notebook enchufada)
- [x] Latencia de PatchCore por recorte (mediana de 20, después de 3 de calentamiento): torch, OpenVINO CPU, OpenVINO GPU
- [x] Una foto de `data/raw` con varios tornillos por `/predict`, de punta a punta
- [x] Arranque de la API con y sin caché de OpenVINO
- [x] `scripts/eval_patchcore.py`: AUROC por backend con el split del notebook 03 (esperado ~0.90–0.91)

## Resultado
**Fecha:** 2026-12-04 · notebook enchufada, API y QEdge cerrados · i7 11.ª gen, Iris Xe · OpenVINO 2026.5 · onnxscript 0.7.2.

**Export** (`scripts/export_patchcore_openvino.py --recipe recipes/screws.yaml`): 31 s, `.xml` 198 kB + `.bin` 150 MB (el memory bank va adentro). Entrada `[?,3,256,256]`; salidas `pred_score, pred_label, anomaly_map, pred_mask`. Salió el traceback de `onnxscript version_converter` (aviso). La primera corrida falló por la consola de Windows (torch.onnx imprime un emoji en cp1252): el script ahora pasa stdout/stderr a UTF-8.

**`scripts/eval_patchcore.py`** (split del notebook 03: 23 buenos + 60 con defecto; latencia = mediana de 20 después de 3 de calentamiento):

| Backend | AUROC | PatchCore por recorte | Dif. máx. de score vs torch |
|---|---:|---:|---:|
| torch | 0.908 | 664 ms | — |
| openvino:CPU | 0.908 | 489 ms | 0.0000 |
| openvino:GPU | 0.912 | 173 ms | 0.0123 |

**`/predict` de punta a punta** (API en el puerto 8010 con datos en una carpeta temporal y sin broker, `WIN_20261202_12_07_33_Pro.jpg`, 4 llamadas):
- YOLO OpenVINO CPU + PatchCore OpenVINO GPU: 4 tornillos, NOK 2 · total 1192–1346 ms (YOLO 160–436 ms, PatchCore 911–1104 ms). La primera llamada tardó 2707 ms: YOLO prepara el modelo en la primera inferencia.
- torch + torch: 5 tornillos, NOK 2 · total 3483–5270 ms (PatchCore 3228–4582 ms).
- Unas 3× más rápido de punta a punta, y PatchCore por tornillo pasa de ~750 ms a ~250 ms, recorte y heatmap incluidos.

**Arranque de la API** (hasta `/health` con `models_loaded`):

| Caso | Arranque | Carga de modelos (`/health` → `load.seconds`) |
|---|---:|---:|
| OpenVINO sin caché (`models/ov_cache` borrado) | 24.7 s | 3.3 s |
| OpenVINO con caché | 16.9 s | 2.2 s |
| torch | 16.4 s | 1.5 s |

La compilación en GPU no tardó los ~20 s previstos. Probablemente el driver de Intel tiene su propia caché, además de `CACHE_DIR`. El resto del arranque son las importaciones de torch, ultralytics y anomalib.

**Distinto de la API de antes:**
- **Resize con antialias:** cambian algunos scores de recortes grandes. Ahora coinciden con el entrenamiento.
- **Conteo de tornillos (viene de F4, no de F4b):** en la foto medida, YOLO OpenVINO encuentra **4 tornillos y torch 5**. El quinto tiene confianza 0.261 en torch y 0.195 en OpenVINO, debajo del umbral de 0.25, y las demás confianzas también se corren (0.631 contra 0.671). Lo más probable: el export de YOLO quedó fijo en 1024×1024 y el `.pt` usa un relleno mínimo según la forma de la foto. Va al BACKLOG; no se tocó porque F4b es solo PatchCore.

**Tests:** `python -m pytest -q` → 66 passed. La paridad en GPU corrió, no se salteó.

**Decisión:** la inferencia de prueba con zeros al cargar cubre "falla al compilar o al inferir" en cada dispositivo. Si una inferencia falla después, en un `/predict`, se aplica el fail-safe de siempre (NOK + `error`). No cambia de dispositivo en caliente.
