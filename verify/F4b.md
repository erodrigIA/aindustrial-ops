# Verificación F4b · PatchCore en OpenVINO (GPU Iris Xe → CPU → torch)

## Pre-proceso (igual al entrenamiento)
- [ ] `app/pipeline.py`: recorte con margen → `square_pad` → tensor float 0..1 `[1,3,H,W]` → `resize([256, 256], antialias=True)` de torchvision; ese tensor entra al modelo en cualquier backend
- [ ] La normalización ImageNet la sigue haciendo el modelo (no se duplica); el heatmap de 256×256 se dibuja como antes
- [ ] Test: salida `[1,3,256,256]`, rango 0..1, y un recorte de 1000 px da distinto con `antialias=True` que con `False`

## Export
- [ ] `python scripts/export_patchcore_openvino.py --recipe recipes/screws.yaml` genera `models/screws/patchcore_ov/weights/openvino/patchcore_screws_square.xml`; imprime ruta, tamaño, entrada `[?,3,256,256]` y salidas `pred_score, pred_label, anomaly_map, pred_mask`
- [ ] `onnxscript` en `requirements.txt`

## Backend
- [ ] `openvino.Core()` con `CACHE_DIR` = `models/ov_cache`
- [ ] Orden de dispositivos en la receta (`anomaly.devices`, por defecto `[GPU, CPU]`), después torch; si compilar o la inferencia de prueba falla, se loguea el motivo y pasa al siguiente
- [ ] Sin el `.xml`: torch con un warning que dice que hay que correr el script de export
- [ ] Se compila al arrancar la API (lifespan), no en el primer `/predict`; `/health` muestra el estado de carga
- [ ] `INFERENCE_BACKEND=torch` sigue forzando torch (mecanismo de F4)
- [ ] Fail-safe: si la inferencia falla, NOK + `error` (nunca OK por defecto)

## Contrato
- [ ] `model.backends = {"yolo": "openvino:CPU", "patchcore": "openvino:GPU"}` en `/predict`, `/health` y el latido MQTT
- [ ] `PROJECT.md` actualizado (contrato y Estado)

## Tests
- [ ] Paridad torch vs OpenVINO CPU en 5 recortes de `data/patchcore_screws`: |dif| de score < 0.02
- [ ] Paridad torch vs OpenVINO GPU: |dif| < 0.03 (skip sin GPU)
- [ ] Fallback: si GPU y CPU fallan al compilar → torch, y el resultado lo informa
- [ ] `python -m pytest -q` en verde

## Medición (API y QEdge cerrados, notebook enchufada)
- [ ] Latencia de PatchCore por recorte (mediana de 20, después de 3 de calentamiento): torch, OpenVINO CPU, OpenVINO GPU
- [ ] Una foto de `data/raw` con varios tornillos por `/predict`, de punta a punta
- [ ] Arranque de la API con y sin caché de OpenVINO
- [ ] `scripts/eval_patchcore.py`: AUROC por backend con el split del notebook 03 (esperado ~0.90–0.91)

## Resultado
_(pendiente)_
