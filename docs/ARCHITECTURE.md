# SENTINEL Architecture

## System Overview
SENTINEL is a layered Predictive Business Intelligence and Decision Intelligence platform built around a Python/FastAPI backend, SQLAlchemy relational persistence (PostgreSQL in production, SQLite for local dev/testing), Scikit-learn/XGBoost/Statsmodels ML pipelines, a transparent mathematical What-If Simulator, a 6-agent LangGraph AI Business Advisor, ReportLab/OpenPyXL report exporters, and a React + TypeScript + Tailwind CSS + Recharts frontend.

```
+-------------------------------------------------------------------+
|               React + TypeScript + Tailwind + Recharts            |
|  Ingestion | BI Overview | Forecast | Churn/Seg | Products | Risk |
|         What-If Simulator | LangGraph Advisor | Models/Reports    |
+---------------------------------+---------------------------------+
                                  | HTTPS / REST + JWT Bearer + RBAC
+---------------------------------v---------------------------------+
|                        FastAPI Application                        |
|  SlowAPI Rate Limiting | Input Validation | Audit Logging         |
+----+------------+------------+-------------+-------------+--------+
     |            |            |             |             |
+----v----+ +-----v----+ +-----v-----+ +-----v------+ +----v------+
|Ingestion| |BI Engine | | ML Engine | | What-If    | | LangGraph |
|CSV/XLSX | |Revenue,  | |Revenue    | | Elasticity | | 6-Agent   |
|JSON/SQL | |Profit,   | |Churn      | | Sensitivity| | Decision  |
|Profiler | |Cohorts,  | |K-Means    | | Monte Carlo| | Pipeline  |
|Cleaner  | |AST KPIs  | |Demand/Anom| | Simulator  | | (OpenAI/  |
+----+----+ +-----+----+ +-----+-----+ +-----+------+ |  Local)   |
     |            |            |             |        +----+------+
+----v------------v------------v-------------v-------------v--------+
|  SQLAlchemy ORM (PostgreSQL / SQLite) + Joblib/CSV/PDF/XLSX Store |
+-------------------------------------------------------------------+
```

## Database Schema
- `users`: accounts, bcrypt password hashes, RBAC role (`admin`, `analyst`, `viewer`).
- `datasets`: dataset metadata, source type, mapped canonical columns, statistical profile JSON, cleaning recommendations, quality score, parent version lineage, and `is_shared_org` isolation flag.
- `custom_kpis`: user-defined safe AST KPI formulas, units, and warning/critical thresholds.
- `ml_model_versions`: versioned model artifacts (`joblib`), hyperparameters, leakage check logs, limitations, and cached predictions.
- `model_evaluations`: split strategy, regression (`MAE`, `RMSE`, `MAPE`, `R2`), classification (`Precision`, `Recall`, `F1`, `ROC-AUC`), clustering (`Silhouette`), CV scores, and candidate model comparisons.
- `scenario_runs`: saved What-If configurations, observed baseline, hypothetical scenario projections, Monte Carlo percentiles, and sensitivity tornado tables.
- `advisor_sessions`: LangGraph 6-agent traces, structured Pydantic reports, and synthesis mode (`local_analytical` or `openai:<model>`).
- `report_records`: generated PDF and Excel report file registry.
- `audit_logs`: security and operational audit trail.

## Security Controls
1. **Authentication & RBAC**: JWT bearer tokens (`HS256`), bcrypt password hashing, and role enforcement (`admin`, `analyst`, `viewer`).
2. **Dataset Isolation**: Non-admin users can only access datasets they own or datasets explicitly marked organization-shared; only owners and admins can mutate or train on a dataset.
3. **No Unrestricted Code/SQL Execution**:
   - External DB imports validate table identifiers (`^[A-Za-z_][A-Za-z0-9_]*$`) or restrict custom queries to single read-only `SELECT` statements wrapped with `LIMIT`.
   - Custom KPI formulas are parsed via Python `ast` with an explicit node/function whitelist (`sum`, `avg`, `mean`, `min`, `max`, `count`, `nunique`) — never `eval()`.
4. **Epistemic Separation**: All outputs tag `OBSERVED`, `MODEL_PREDICTION`, or `HYPOTHETICAL_SCENARIO` so predictions and hypotheticals are never presented as guaranteed outcomes.
