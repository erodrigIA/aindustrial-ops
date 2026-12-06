# Man 04 · YOLO + OpenVINO a fondo (VS Code, CPU, ~45 min)

**El caso:** en `WIN_20261202_12_07_33_Pro.jpg`, YOLO en torch da 0.261 a un tornillo y OpenVINO 0.195. Con umbral 0.25, ese tornillo se pierde. Vas a encontrar por qué, comprobarlo y probar los arreglos.

## 1. Preparar (5 min)

1. Copiá `man_04_yolo_openvino.ipynb` a `C:\aindustrial-ops\notebooks\` y elegí el kernel del `.venv`.
2. Tienen que existir:
   - `models\screws\yolo26n_screws_best.pt`
   - `models\screws\yolo26n_screws_best_openvino_model\` (el export de F4 que usa la API)
   - `data\raw\WIN_20261202_12_07_33_Pro.jpg` (si no está, el notebook usa la primera foto)
3. **Si el agente está corriendo F5 en la misma PC**, no pasa nada: el man usa pocas fotos (`N_FOTOS = 12` en la parte 5; bajalo a 6 si la PC se arrastra). Los tiempos de la parte 4 van a salir más lentos, pero la comparación entre variantes sigue valiendo.

**No toca producción:** los exports nuevos van a `notebooks\man_04_out\`.

## 2. Partes

| Parte | Qué hacés | Resultado esperado |
|---|---|---|
| 0 | Metadata del export de F4 | entrada fija `[1024, 1024]`, `dynamic: False` |
| 1 | `iou()` y emparejar cajas torch ↔ OpenVINO | una caja ~0.26 vs ~0.19, misma posición |
| 2 | Letterbox a mano (rectangular vs cuadrado) | foto 1920×1080 → 576×1024 vs 1024×1024 con 448 px de gris |
| 3 | Torch con `rect=False` | da lo mismo que OpenVINO: la causa es el relleno |
| 4 | Export `dynamic=True` y export fijo `[576, 1024]` | recuperan el tornillo y son más rápidos que el cuadrado |
| 5 | Contar cajas por umbral en unas fotos | ver qué cuesta bajar el umbral |
| 6 | Decisión + explicación para entrevista | texto propio |

## 3. Si algo falla

- **`... is not a supported model format`** al cargar un export: la carpeta tiene que terminar en `_openvino_model`. La solución del ejercicio 4 ya la renombra así.
- **La foto del caso no está en `data\raw`**: copiala ahí. Con otra foto el método es el mismo, pero puede que no aparezca ningún tornillo "perdido".
- **Parte 1 sin cajas marcadas**: en esa foto no se pierde ninguno. Probá con la foto del caso.

## 4. Al terminar

Pasame la **tabla de la parte 4** (ms, cuántas cajas pasan 0.25 y diferencia vs torch) y tu **decisión del ejercicio 6**. Con eso armamos el cambio de la API: export dinámico o rectangular en la receta. Es un prompt corto para el agente, después de que cierre F5.
