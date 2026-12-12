# Industrial AI Operations Copilot

End-to-end industrial inspection demo: screw images → defect detection (YOLO + PatchCore) →
FastAPI/MQTT → n8n/PostgreSQL → RAG and LangGraph agents → human approval → logged action.

> Work in progress. Weeks 1–5 of 6 done (S5 closed 2026-12-12).

## Status

| Week | Focus | State |
|------|-------|-------|
| S1 | Vision baseline (PatchCore on MVTec AD screw, YOLO), MLflow | done |
| S2 | FastAPI, MQTT, OpenVINO, live inspection (Docker moved to S6) | done |
| S3 | n8n, PostgreSQL analytics (RAG moved to S4) | done |
| S4 | RAG + evaluation (20/20), LangGraph agent, inspection report, Langfuse | done |
| S5 | Human approval: proposer + reviewer agents, reference manual, approve/reject console, MQTT actions | done |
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
agents/             S4-S5: RAG, LangGraph agent, traces
tools/              CLI: rag_indexar, preguntar, evaluar, informe, acciones
eval/               S4-S5: RAG questions, action cases and results
edge/               S7: Jetson and TensorRT
```

## Setup

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
pytest
```

## Ask, agent and report (S4)

Needs the `infra/` stack up and `ANTHROPIC_API_KEY` in `infra/.env` (see `infra/.env.example`). Default model:
Claude Haiku 5.5 (`RAG_MODELO`). Everything is read-only except the report row.

```powershell
python tools/rag_indexar.py                                   # index docs into pgvector (re-running adds no duplicates)
python tools/preguntar.py "¿Qué hago si un lote tiene NOK alto?"   # RAG answer with citations
python tools/preguntar.py --agente "¿% NOK del lote SCR-261209-01?"  # LangGraph agent: docs, inspection data, device status
python tools/evaluar.py                                       # 20 questions → eval/resultados_<date>.md
python tools/informe.py --lote SCR-261209-01 [--idioma en]    # report: md + PDF in data/informes/, row in inspeccion.informes
python tools/preguntar.py --costos                            # API cost summary
```

- Agent tools: `buscar_docs` (pgvector), `consultar_inspeccion` (fixed SQL, read-only user `aiops_lectura`),
  `estado_equipos` (down = 3 missed heartbeats per device; KNOT and sensor from BigQuery).
- Report: all numbers come from SQL; one Claude call writes only the diagnosis and recommendations, citing the manual.
- Langfuse (optional): set `LANGFUSE_PUBLIC_KEY`, `LANGFUSE_SECRET_KEY`, `LANGFUSE_BASE_URL` in `infra/.env`.
  Each run prints its trace link; without keys or network everything works without traces.

## Hardware

- Training: Google Colab (T4); Kaggle as backup. The dev PC has no NVIDIA GPU.
- PC inference: CPU or OpenVINO (Intel Iris Xe).
- Edge: NVIDIA Jetson Orin Nano 8 GB, inference only.

## Limitations

Demo project. Own photos are for the demo; MVTec AD *screw* is the comparable benchmark.
No claim of certified industrial readiness.
