# SENTINEL — Predictive Business Intelligence & Decision Intelligence Platform

<p align="center">
  <strong>Enterprise AI-Powered Decision Intelligence, Predictive Analytics, What-If Simulation & Executive Reporting Platform</strong>
</p>

SENTINEL is a full-stack predictive analytics and decision intelligence application built with **Python (FastAPI, SQLAlchemy, Pandas, NumPy, Scikit-learn, XGBoost, Statsmodels, LangGraph, ReportLab, OpenPyXL)** and **React + TypeScript + Tailwind CSS + Recharts**.

Unlike static BI dashboards, SENTINEL allows organizations to upload or connect live business data, profile and auto-clean datasets, monitor observed KPIs, train and evaluate five separate machine learning pipelines, run Monte Carlo What-If simulations, query a 6-agent LangGraph AI Business Advisor, and export executive PDF and multi-sheet Excel reports.

---

## Key Features & Modules

### 1. Data Ingestion, Validation & Profiling
- **Multi-Source Ingestion**:
  - **File Upload**: CSV (`.csv`), Excel (`.xlsx`, `.xls`), and JSON (`.json` array, `{data/records/rows/items}`, or NDJSON) with size limits, extension checks, and filename sanitization.
  - **Database Connectors**: Safe, parameterized read-only ingestion from **PostgreSQL** and **MySQL** (validated table identifiers or read-only `SELECT` queries wrapped with row limits; DDL/DML and multi-statement queries are blocked).
  - **Built-in Enterprise Sample Dataset**: One-click generation/loading of a reproducible 24-month, 4,232-transaction B2B/B2C multi-region dataset (`data/samples/`).
- **Automated Profiling & Quality Scoring**: Missing value counts/percentages, duplicate row detection, numeric IQR outlier counts, date span detection, and a 0–100 Data Quality Score.
- **Versioned Auto-Cleaning & Column Mapping**: Actionable cleaning recommendations, one-click auto-cleaning that creates a new preserved dataset version (`v1` → `v2`), and interactive semantic column mapping.

### 2. Business Intelligence Engine & Safe Custom KPIs
- **Observed Performance Analytics**: Revenue, cost, net profit, profit margin %, MoM revenue growth, average order value (AOV), loss-making transaction counts, product performance with recent-vs-prior quarter margin drift, regional performance breakdown, and quarterly customer cohort retention matrices.
- **Custom KPI Builder**: Users can define custom KPIs (e.g., `sum(profit) / sum(revenue) * 100`) with target, warning, and critical thresholds. Formulas are parsed via a strict **Python AST whitelist evaluator** (`sum`, `avg`, `mean`, `min`, `max`, `count`, `nunique`, and `+ - * /`) — never `eval()`.

### 3. Machine Learning Engine (5 Dedicated Modules)
All models are trained on connected dataset data, evaluated with leakage-prevention checks, and persisted as versioned `.joblib` artifacts with metrics stored in SQLAlchemy:
- **A. Revenue Forecasting** (`backend/app/ml/revenue_forecast.py`): Compares **Statsmodels Holt-Winters Exponential Smoothing** vs. **Scikit-learn Ridge Seasonal Trend** using strict chronological holdout splitting and expanding-window walk-forward validation (`RMSE`, `MAE`, `MAPE`), generating forward forecasts with 95% confidence intervals.
- **B. Customer Churn Prediction** (`backend/app/ml/churn_model.py`): Stratified 75/25 split + Stratified K-Fold CV comparing **Balanced Logistic Regression** vs. **XGBoost Classifier** (`Precision`, `Recall`, `F1`, `ROC-AUC`), feature importances, and account-level risk tiers (`High`, `Medium`, `Low`). Includes a leakage-free 75%/25% temporal observation/outcome window fallback when an explicit `churned` label is absent.
- **C. Customer Segmentation** (`backend/app/ml/segmentation_model.py`): **K-Means** clustering on standardized RFM + margin features with Silhouette Score optimization (`k=2..6`), 2D PCA projection, and dynamic segment profiling.
- **D. Product Demand Forecasting** (`backend/app/ml/demand_forecast.py`): Chronological panel demand & margin forecasting (**Ridge** vs. **XGBoost**) using strictly lagged historical features (`lag_1_units`, `rolling_3_units`) to project next-quarter demand and flag SKUs at risk of becoming unprofitable.
- **E. Anomaly Detection** (`backend/app/ml/anomaly_detection.py`): Combines multivariate **Isolation Forest** (with robust Z-score diagnostics) and a lagged 14-day rolling Z-score detector for daily revenue spikes and drops.

### 4. What-If Business Simulator & Monte Carlo Engine
- **Interactive Levers**: Price change %, marketing spend change %, customer churn change (percentage points), delivery cost change %, and configurable price/marketing elasticities.
- **Transparent Math**: Constant-elasticity demand equations and retention multipliers are exposed directly in the UI and API response.
- **Monte Carlo Simulation & Sensitivity Analysis**: Configurable 200–5,000 trial simulation calibrated to historical monthly demand volatility, outputting `P10`, `P50` (Median), `P90`, profit improvement probability, histogram bins, and a one-at-a-time sensitivity tornado chart.
- **Epistemic Clarity**: Strictly tags `OBSERVED_HISTORICAL_BASELINE`, `MODEL_PREDICTION`, and `HYPOTHETICAL_SCENARIO_NOT_GUARANTEED`.

### 5. LangGraph 6-Agent AI Business Advisor
- Built as a compiled `StateGraph` in `backend/app/advisor/graph.py` with six sequential specialized nodes:
  1. **Business Analyst Agent** — inspects observed BI totals, growth, and margin-eroding products.
  2. **Forecasting Agent** — inspects Revenue and Product Demand ML predictions.
  3. **Risk Detection Agent** — inspects churn exposure and statistical anomalies.
  4. **Scenario Simulation Agent** — runs targeted What-If stress/mitigation scenarios relevant to the user's question.
  5. **Recommendation Agent** — synthesizes prioritized (`P1`/`P2`/`P3`) recommendations citing real metrics.
  6. **Reporting Agent** — produces a structured Pydantic `AdvisorStructuredReport` separating observed facts, model predictions, hypothetical scenarios, and caveats.
- Supports OpenAI / OpenAI-compatible structured outputs (`LLM_PROVIDER=openai` + `OPENAI_API_KEY`) as well as a **deterministic `local_analytical` synthesis mode** requiring zero external LLM API keys.

### 6. Executive Report Generation (PDF & Excel)
- **PDF Reports** (ReportLab) & **Multi-Sheet Excel Workbooks** (OpenPyXL) for:
  - **Executive Summary**
  - **Forecast Report**
  - **Customer Risk Report**
  - **Scenario Comparison Report**

### 7. Security, Reliability & Governance
- JWT (`HS256`) authentication, bcrypt password hashing, RBAC (`admin`, `analyst`, `viewer`), per-owner dataset isolation (`is_shared_org` toggle), SlowAPI rate limiting, audit logging, and strict input validation.

---

## Architecture & Project Structure

```text
SENTINEL/
├── backend/
│   └── app/
│       ├── main.py                  # FastAPI entry point, lifespan, CORS, SPA serving
│       ├── core/                    # Config, JWT/bcrypt/RBAC security, rate limiter, logging
│       ├── db/                      # SQLAlchemy engine & ORM models
│       ├── ingestion/               # CSV/Excel/JSON/PostgreSQL/MySQL ingestion, profiler, cleaner, sample generator
│       ├── bi/                      # BI analytics engine & safe AST custom KPI evaluator
│       ├── ml/                      # Revenue, Churn, Segmentation, Demand, Anomaly, Model Registry
│       ├── simulator/               # What-If elasticity engine, sensitivity tornado, Monte Carlo
│       ├── advisor/                 # LangGraph 6-agent StateGraph workflow
│       ├── reports/                 # ReportLab PDF & OpenPyXL Excel report generators
│       └── api/                     # FastAPI routers (auth, datasets, bi, ml, simulator, advisor, reports, admin)
├── frontend/
│   ├── src/
│   │   ├── App.tsx                  # Main enterprise shell & navigation
│   │   ├── api.ts                   # Typed fetch client + file download helper
│   │   ├── types.ts                 # TypeScript domain interfaces
│   │   ├── components/Badge.tsx     # Epistemic badges (OBSERVED / MODEL PREDICTION / HYPOTHETICAL)
│   │   └── pages/                   # Auth + all 9 operational dashboards
│   ├── package.json
│   └── vite.config.ts
├── data/samples/                    # Reproducible sample CSV, Excel, and JSON datasets
├── tests/                           # Automated pytest suite (security/RBAC, ingestion/BI, ML, simulator/advisor/reports)
├── docs/                            # ARCHITECTURE.md, DEPLOYMENT.md, MODEL_LIMITATIONS.md
├── .github/workflows/ci.yml         # GitHub Actions CI (pytest + TypeScript/Vite build)
├── Dockerfile                       # Multi-stage Node + Python 3.13 container build
├── docker-compose.yml               # PostgreSQL 16 + SENTINEL production stack
├── requirements.txt                 # Python dependencies
├── .env.example                     # Configuration template
└── DEVELOPMENT_STATUS.md            # Module completion, test results & deployment status
```

See [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) and [docs/MODEL_LIMITATIONS.md](docs/MODEL_LIMITATIONS.md) for deeper technical documentation.

---

## Quick Start

### Option 1: Local Development (Unified Python + Built React UI)

**Prerequisites**: Python 3.11+ (tested on 3.13.1), Node.js 20+ (for building the frontend).

```bash
# 1. Clone the repository
git clone https://github.com/shravan-03-coder/SENTINEL.git
cd SENTINEL

# 2. Create a Python virtual environment and install dependencies
python -m venv .venv
# Windows:
.\.venv\Scripts\activate
# Linux / macOS:
# source .venv/bin/activate

pip install -r requirements.txt

# 3. Build the React + TypeScript frontend
cd frontend
npm install
npm run build
cd ..

# 4. (Optional) Configure environment variables
cp .env.example .env

# 5. Start SENTINEL
uvicorn backend.app.main:app --host 127.0.0.1 --port 8000
```

Open **http://127.0.0.1:8000** in your browser (Swagger API docs available at **http://127.0.0.1:8000/docs**).

For frontend hot-reload development, run `npm run dev` inside `frontend/` (configured to proxy `/api` to `http://127.0.0.1:8000`).

### Option 2: Docker Compose (PostgreSQL 16 + SENTINEL)

```bash
cp .env.example .env
docker compose up --build -d
```

This starts PostgreSQL 16 (`sentinel-postgres`) and the multi-stage SENTINEL container (`sentinel-app`) on port `8000` with persistent volumes for database data, uploaded datasets, trained model artifacts, generated reports, and logs.

---

## Environment Variables & Credentials

| Variable | Default | Description |
| :--- | :--- | :--- |
| `SECRET_KEY` | dev default | Strong 64+ char secret used to sign JWT tokens (required in production) |
| `DATABASE_URL` | `sqlite:///./sentinel.db` | SQLAlchemy URI (`postgresql+psycopg2://user:pass@host:5432/db` in production) |
| `DATA_STORAGE_DIR` | `./storage` | Directory for persisted datasets, `.joblib` models, and generated PDF/XLSX reports |
| `CORS_ORIGINS` | `http://localhost:5173,...` | Comma-separated allowed CORS origins |
| `LLM_PROVIDER` | `none` | Set to `openai` to enable LLM-enhanced structured narration in the Reporting Agent |
| `OPENAI_API_KEY` | *(empty)* | Optional API key; when omitted, LangGraph runs in verified `local_analytical` mode |
| `OPENAI_MODEL` | `gpt-4o-mini` | Model name used when `LLM_PROVIDER=openai` |
| `OPENAI_BASE_URL` | *(empty)* | Optional OpenAI-compatible base URL |

---

## Running the Automated Test Suite

```bash
pytest -v tests
```

The test suite verifies:
- Authentication, JWT validation, RBAC (`admin`/`analyst`/`viewer`), dataset isolation, and audit logs (`tests/test_security_rbac.py`).
- CSV/Excel/JSON ingestion, malformed/empty file rejection, missing/duplicate auto-cleaning, SQL injection rejection on external DB imports, BI metrics accuracy, and safe AST custom KPIs (`tests/test_ingestion_bi.py`).
- All 5 ML pipelines (Revenue Forecast, Churn Prediction, K-Means Segmentation, Product Demand Forecast, Anomaly Detection), leakage checks, version incrementing, and sparse-data validation (`tests/test_ml_pipeline.py`).
- What-If elasticity calculations, Monte Carlo `P10 <= P50 <= P90` invariants, LangGraph 6-agent advisor execution, and PDF/Excel report generation (`tests/test_simulator_advisor_reports.py`).

---

## License

Provided for enterprise analytics and decision intelligence deployment.
