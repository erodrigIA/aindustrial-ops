# Industrial AI Operations Copilot

End-to-end industrial inspection demo: screw images → defect detection (YOLO + PatchCore) →
FastAPI/MQTT → n8n/PostgreSQL → RAG and LangGraph agents → human approval → logged action.

> Work in progress. Week 1 of 6: computer vision and MLflow.

## Status

| Week | Focus | State |
|------|-------|-------|
| S1 | Vision baseline (PatchCore on MVTec AD screw, YOLO), MLflow | in progress |
| S2 | FastAPI, MQTT, Docker, OpenVINO | pending |
| S3 | n8n, PostgreSQL, RAG | pending |
| S4 | RAG evaluation, LangGraph agent, Langfuse | pending |
| S5 | Human approval, two-agent review | pending |
| S6 | Integration, CI, C4 docs | pending |

## Layout

```
notebooks/          Colab: training and experiments (T4, not on this PC)
src/aindustrial/
  vision/           PatchCore, YOLO, inference
tests/              pytest, from week 1
configs/            model and path YAML
docs/               architecture, decisions (ADRs), reports
data/               local only, git-ignored (lives in Google Drive)
services/api/       S2: FastAPI
infra/              S2+: Docker, Mosquitto, n8n, PostgreSQL
agents/             S4-S5: RAG and LangGraph
edge/               S7: Jetson and TensorRT
```

## Setup

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
pytest
```

## Hardware

- Training: Google Colab (T4); Kaggle as backup. The dev PC has no NVIDIA GPU.
- PC inference: CPU or OpenVINO (Intel Iris Xe).
- Edge: NVIDIA Jetson Orin Nano 8 GB, inference only.

## Limitations

Demo project. Own photos are for the demo; MVTec AD *screw* is the comparable benchmark.
No claim of certified industrial readiness.
