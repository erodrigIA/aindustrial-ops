# Man 02 · OpenVINO a mano (VS Code, CPU, ~1 h)

**Para qué:** convertir vos mismo YOLO y PatchCore a OpenVINO, abrir el grafo, medir y decidir con tus números si PatchCore pasa a OpenVINO en la API (es el pendiente de F4).

## 1. Preparar (5 min)

1. Copiá `man_02_openvino.ipynb` a `C:\aindustrial-ops\notebooks\`.
2. En la terminal de VS Code (PowerShell, con el `.venv` activado), instalá lo que falta para exportar PatchCore:
   ```powershell
   pip install onnxscript
   ```
   (OpenVINO ya lo tenés desde F4.)
3. Elegí el kernel del `.venv`, igual que en el man 01.
4. Tienen que existir:
   - `models\screws\yolo26n_screws_best.pt` y `models\screws\patchcore_screws_square.pt`
   - `data\patchcore_screws\` (los mismos recortes del man 01)
   - al menos una foto en `data\raw\`
5. Cerrá la API y QEdge: las mediciones de tiempo salen mal si hay otra cosa usando la CPU.

**No toca producción:** todo lo exportado queda en `notebooks\man_02_out\`. El `.pt` de YOLO se copia ahí antes de exportarlo.

## 2. Partes

| Parte | Qué hacés | Resultado esperado |
|---|---|---|
| 0 | Setup + función `bench` (mediana con calentamiento) | dispositivos `CPU`, `GPU`; precisión `f32` |
| 1 | Exportar YOLO, abrir el `.xml` (entradas, cantidad y tipo de operaciones), medir | mismas cajas, OpenVINO ×2–4 |
| 2 | Wrapper del embedding de PatchCore, convertirlo en FP32/FP16, kNN en torch | backbone ×2–5; la búsqueda pasa a ser la mayor parte del tiempo |
| 3 | PatchCore completo con `to_openvino` + la trampa del resize + set de test | mismo AUROC, 0 cambios OK/NOK, ×3–6 |
| 4 | GPU Iris Xe (opcional) | ver si gana o no |
| 5 | Tabla final, decisión y explicación para entrevista | tu decisión escrita |

## 3. Si algo falla

- **`onnxscript` no encontrado** en la parte 3: `pip install onnxscript` y reiniciá el kernel.
- **Traceback de `version_converter`** durante el export de PatchCore: es un aviso, no un error. Si después aparece `exportado en ... s`, salió bien.
- **`OpenVINO no ve la GPU`**: falta o está viejo el driver de Intel Graphics. Es opcional: saltealo.
- **`cannot instantiate 'PosixPath'`**: igual que en el man 01, el notebook lo parchea solo.
- **La PC se arrastra**: en la parte 3 el loop corre torch y OpenVINO sobre todo el set de test (~85 recortes, 1–2 min).

## 4. Al terminar

Pasame la **tabla de la parte 5** y el resultado del **ejercicio 7** (AUROC torch vs OpenVINO, cuántos recortes cambian OK/NOK). Con eso decidimos si pasamos PatchCore a OpenVINO en `app/pipeline.py`. Si lo hacemos, el cambio clave es el resize de torchvision, no el de PIL.
