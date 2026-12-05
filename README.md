# مشروع التخرج — Offline Location Tracking & Navigation Platform

An offline-first, device-agnostic Location Tracking & Navigation Platform built with **Python (FastAPI + SQLite WAL)** and **React + TypeScript + MapLibre GL JS + PMTiles**.

## Quick Start

### Backend
```bash
cd backend
uv sync --dev
uv run uvicorn app.main:app --host 127.0.0.1 --port 8000
```

### Frontend
```bash
cd frontend
npm install
npm run dev
```

### Raspberry Pi Simulator
```bash
./backend/.venv/Scripts/python.exe simulate_rpi.py
```

See [PROJECT_MASTER_BLUEPRINT.md](./PROJECT_MASTER_BLUEPRINT.md) for the full system architecture and specifications.
