# S2 · F0 · Latencia del pipeline en CPU

Fecha: 2026-12-03 · PC: i7-1165G7 (4 núcleos), 32 GB RAM, sin GPU NVIDIA · Python 3.11.9, torch 2.15.0+cpu,
ultralytics 8.4.226, anomalib 2.8.0 · YOLO26n `imgsz=1024`, PatchCore con recorte cuadrado, umbral 0.5.

## Foto medida
`data/raw/WIN_20261202_11_54_21_Pro.jpg` (1920×1080) · **2 tornillos** · resultado NOK (1 NOK con score 0.83, 1 OK con score 0.42).
Una pasada de calentamiento antes de medir; 10 repeticiones por corrida.

## Latencia (ms)

| Corrida | YOLO media | PatchCore media | Total media | Total p95 |
|---|---|---|---|---|
| `inspect_image.py --repeat 10` | — | — | **1301** | **1865** |
| desglose, con dibujo (10) | 273 | 1550 | 1823 | 2614 |
| desglose, sin dibujo (10) | 360 | 1688 | 2049 | 2705 |

- El script solo imprime el desglose de la última pasada (YOLO 224 · PatchCore 1005 · total 1229); el desglose medio sale de una medición aparte con el mismo `Inspector`.
- PatchCore es ~85 % del tiempo: unos 0.5–0.8 s **por tornillo** (corre una vez por recorte), así que la latencia crece con la cantidad de tornillos.
- El tiempo de "patchcore" incluye dibujar el heatmap cuando `draw=True`; dibujar no pesa (la corrida sin dibujo no fue más rápida).
- Variación alta entre corridas (media de 1.3 s a 2.0 s): la PC tenía otros procesos. Tomar estos números como orden de magnitud.

## Las 5 primeras fotos de `data/raw` (`--limit 5`)

| Foto | Estado | Tornillos | NOK | Total ms |
|---|---|---|---|---|
| WIN_20261202_11_53_22_Pro | NOK | 1 | 1 | 610 |
| WIN_20261202_11_54_00_Pro | NOK | 1 | 1 | 705 |
| WIN_20261202_11_54_05_Pro | NOK | 1 | 1 | 988 |
| WIN_20261202_11_54_21_Pro | NOK | 2 | 1 | 1102 |
| WIN_20261202_11_54_32_Pro | OK | 3 | 0 | 1585 |

Media 998 ms · p95 1585 ms · n=5.

## Siguiente
F4 (OpenVINO) es el lugar para bajar la latencia de PatchCore en CPU.
