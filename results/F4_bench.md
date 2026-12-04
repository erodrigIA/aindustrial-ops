# F4 · Benchmark de backends en CPU

**Fecha:** 2026-12-04 10:30 · Intel64 Family 6 Model 140 Stepping 1, GenuineIntel · Windows 10
**Fotos:** 20 de `data/raw` (warm-up 3, no cuentan) · YOLO 1024 px · PatchCore en torch en los dos casos

| Backend YOLO | YOLO media | YOLO p95 | PatchCore media | PatchCore p95 | Total media | Total p95 |
|---|---:|---:|---:|---:|---:|---:|
| torch | 192 ms | 264 ms | 1094 ms | 1687 ms | 1286 ms | 1890 ms |
| openvino | 155 ms | 244 ms | 1544 ms | 2627 ms | 1699 ms | 2880 ms |

**openvino vs torch:** YOLO 1.24× más rápido, total 0.76×. Mismo OK/NOK en 20 de 20 fotos.

## Segunda corrida, orden invertido (openvino primero)

| Backend YOLO | YOLO media | YOLO p95 | PatchCore media | PatchCore p95 | Total media | Total p95 |
|---|---:|---:|---:|---:|---:|---:|
| openvino | 127 ms | 163 ms | 1277 ms | 2028 ms | 1404 ms | 2164 ms |
| torch | 205 ms | 267 ms | 1132 ms | 1752 ms | 1338 ms | 1979 ms |

**openvino vs torch:** YOLO 1.62× más rápido, total 0.95×. Mismo OK/NOK en 20 de 20 fotos.

## Lectura

- **YOLO con OpenVINO es 1.2–1.6× más rápido** que con PyTorch en CPU, con el mismo OK/NOK en las 20 fotos de las dos corridas.
- **El total no mejora**, porque PatchCore (todavía en torch) se lleva ~85 % del tiempo y además **anda 13–40 % más lento cuando OpenVINO está cargado en el mismo proceso**. La sospecha es que compiten los dos pools de hilos (OpenVINO usa todos los núcleos en modo LATENCY y sus hilos quedan esperando activos). Está en el BACKLOG para medir con `INFERENCE_NUM_THREADS` limitado.
- **La ganancia real del total llega con PatchCore en OpenVINO** (BACKLOG). Esta notebook varía bastante entre corridas (temperatura, otros procesos): los números son indicativos, sin pulir.
