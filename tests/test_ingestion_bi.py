"""Tests for data ingestion (CSV/Excel/JSON), validation, missing data cleaning, DB safety, and BI/Custom KPIs."""
import io
import json
import pandas as pd


def _get_admin_token(client) -> str:
    r = client.post(
        "/api/auth/login",
        json={"email": "admin@sentinel.test", "password": "password123"},
    )
    if r.status_code == 200:
        return r.json()["access_token"]
    r = client.post(
        "/api/auth/register",
        json={"email": "admin@sentinel.test", "full_name": "Admin User", "password": "password123"},
    )
    return r.json()["access_token"]


def test_ingestion_formats_cleaning_and_invalid_inputs(client):
    token = _get_admin_token(client)
    headers = {"Authorization": f"Bearer {token}"}

    # 1. Invalid extension rejected
    r_bad_ext = client.post(
        "/api/datasets/upload",
        headers=headers,
        files={"file": ("bad.exe", io.BytesIO(b"MZ"), "application/octet-stream")},
    )
    assert r_bad_ext.status_code == 400

    # 2. Empty file rejected
    r_empty = client.post(
        "/api/datasets/upload",
        headers=headers,
        files={"file": ("empty.csv", io.BytesIO(b""), "text/csv")},
    )
    assert r_empty.status_code == 400

    # 3. Missing data & duplicates CSV -> profiling + auto-clean v2
    dirty_csv = (
        "date,customer_id,product,revenue,profit\n"
        "2025-01-01,C1,Alpha,1000,300\n"
        "2025-01-01,C1,Alpha,1000,300\n"
        "2025-01-05,C2,,1500,\n"
        "not-a-date,C3,Beta,800,200\n"
    ).encode("utf-8")
    r_dirty = client.post(
        "/api/datasets/upload",
        headers=headers,
        files={"file": ("dirty.csv", io.BytesIO(dirty_csv), "text/csv")},
        data={"name": "Dirty Test"},
    )
    assert r_dirty.status_code == 201
    ds = r_dirty.json()
    assert ds["profile"]["duplicate_rows"] == 1
    assert ds["profile"]["total_missing"] >= 2
    assert len(ds["cleaning_recommendations"]) >= 2

    # Auto-clean creates version 2 with 0 duplicates and 0 missing values
    r_clean = client.post(f"/api/datasets/{ds['id']}/clean", headers=headers)
    assert r_clean.status_code == 201
    cleaned = r_clean.json()
    assert cleaned["version"] == 2
    assert cleaned["profile"]["duplicate_rows"] == 0
    assert cleaned["profile"]["total_missing"] == 0
    assert cleaned["row_count"] == 2  # dropped 1 dup + 1 invalid date

    # 4. Excel upload
    df_xl = pd.DataFrame([
        {"date": "2025-01-01", "revenue": 500, "profit": 150, "product": "P1", "customer_id": "C1"},
        {"date": "2025-02-01", "revenue": 700, "profit": 210, "product": "P2", "customer_id": "C2"},
    ])
    buf = io.BytesIO()
    df_xl.to_excel(buf, index=False)
    buf.seek(0)
    r_xl = client.post(
        "/api/datasets/upload",
        headers=headers,
        files={"file": ("test.xlsx", buf, "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")},
        data={"name": "Excel Test"},
    )
    assert r_xl.status_code == 201
    assert r_xl.json()["source_type"] == "excel"
    assert r_xl.json()["row_count"] == 2

    # 5. JSON upload
    json_bytes = json.dumps([
        {"date": "2025-01-01", "revenue": 900, "profit": 300, "customer_id": "C1"},
        {"date": "2025-02-01", "revenue": 1100, "profit": 400, "customer_id": "C2"},
    ]).encode("utf-8")
    r_js = client.post(
        "/api/datasets/upload",
        headers=headers,
        files={"file": ("test.json", io.BytesIO(json_bytes), "application/json")},
        data={"name": "JSON Test"},
    )
    assert r_js.status_code == 201
    assert r_js.json()["source_type"] == "json"

    # 6. External DB unsafe SQL injection attempt rejected before connecting
    r_sql_bad = client.post(
        "/api/datasets/db-import",
        headers=headers,
        json={
            "name": "Bad SQL",
            "db_type": "postgresql",
            "host": "localhost",
            "port": 5432,
            "database": "db",
            "username": "u",
            "password": "p",
            "select_query": "SELECT * FROM orders; DROP TABLE users;",
        },
    )
    assert r_sql_bad.status_code == 400


def test_bi_overview_and_safe_custom_kpi(client):
    token = _get_admin_token(client)
    headers = {"Authorization": f"Bearer {token}"}

    csv_bytes = (
        "date,customer_id,product,region,revenue,cost,profit,quantity\n"
        "2025-01-10,C1,Cloud,NA,1000,600,400,2\n"
        "2025-02-15,C2,Cloud,EU,2000,1400,600,4\n"
    ).encode("utf-8")
    r_up = client.post(
        "/api/datasets/upload",
        headers=headers,
        files={"file": ("bi_check.csv", io.BytesIO(csv_bytes), "text/csv")},
        data={"name": "BI Math Check"},
    )
    ds_id = r_up.json()["id"]

    # Create valid Custom KPI
    r_kpi = client.post(
        f"/api/bi/{ds_id}/kpis",
        headers=headers,
        json={
            "name": "Gross Margin %",
            "formula": "sum(profit) / sum(revenue) * 100",
            "unit": "%",
            "target_value": 30.0,
        },
    )
    assert r_kpi.status_code == 201
    assert abs(r_kpi.json()["computed_value"] - 33.3333) < 0.01

    # Reject unsafe KPI expression
    r_unsafe = client.post(
        f"/api/bi/{ds_id}/kpis",
        headers=headers,
        json={"name": "Hack", "formula": "__import__('os').system('echo hi')"},
    )
    assert r_unsafe.status_code == 400

    # Verify exact BI numbers
    r_bi = client.get(f"/api/bi/{ds_id}/overview", headers=headers)
    assert r_bi.status_code == 200
    bi = r_bi.json()
    assert bi["summary"]["total_revenue"] == 3000.0
    assert bi["summary"]["total_profit"] == 1000.0
    assert bi["summary"]["total_orders"] == 2
    assert any(k["name"] == "Gross Margin %" and abs(k["value"] - 33.33) < 0.05 for k in bi["kpis"])
