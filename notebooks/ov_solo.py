
import time, numpy as np, openvino as ov
core = ov.Core()
xml = r"notebooks\man_02_out\patchcore_ov\weights\openvino\patchcore_screws_square.xml"
m = core.compile_model(xml, "CPU", {"PERFORMANCE_HINT": "LATENCY"})
x = np.random.rand(1, 3, 256, 256).astype(np.float32)
for _ in range(3): m(x)
t = []
for _ in range(20):
    t0 = time.perf_counter(); m(x); t.append((time.perf_counter() - t0) * 1000)
print(f"PatchCore OpenVINO solo: {np.median(t):.0f} ms")