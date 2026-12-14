# SENTINEL Deployment Guide

## 1. Environment Variables & Credentials
Copy `.env.example` to `.env` and configure:
- `SECRET_KEY`: Strong 64+ character random secret for JWT signing.
- `DATABASE_URL`:
  - Production PostgreSQL: `postgresql+psycopg2://sentinel:password@postgres:5432/sentinel`
  - Local Development SQLite: `sqlite:///./sentinel.db`
- **Optional External LLM Credentials (AI Business Advisor)**:
  - `LLM_PROVIDER=openai`
  - `OPENAI_API_KEY=<your-key>`
  - `OPENAI_MODEL=gpt-4o-mini`
  - **Safe Local Alternative**: Leave `LLM_PROVIDER=none` and `OPENAI_API_KEY=` empty. SENTINEL executes the complete 6-agent LangGraph `StateGraph` in `local_analytical` mode, producing structured reports grounded strictly in verified BI, ML, and Simulator outputs without external API calls.

## 2. Local Development Execution
```bash
# 1. Create virtual environment and install Python dependencies
python -m venv --system-site-packages .venv
.\.venv\Scripts\activate   # Windows (or source .venv/bin/activate on Linux/macOS)
pip install -r requirements.txt

# 2. Build React TypeScript frontend
cd frontend
npm install
npm run build
cd ..

# 3. Start unified FastAPI + Frontend server
uvicorn backend.app.main:app --host 0.0.0.0 --port 8000
```
Open `http://localhost:8000` in your browser.

For hot-reload frontend development, run `npm run dev` inside `frontend/` (proxies `/api` to `http://127.0.0.1:8000`).

## 3. Docker & PostgreSQL Production Deployment
```bash
docker compose up --build -d
```
Services started:
- `postgres`: PostgreSQL 16 with persistent volume `sentinel_pgdata`
- `sentinel`: Multi-stage production build serving FastAPI + React SPA on port `8000` with persistent volumes `sentinel_storage` and `sentinel_logs`.
