"""Tests for ML models, evaluation metrics, versioning, leakage checks, and edge cases."""
import io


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


def test_ml_suite_training_evaluation_and_versioning(client):
    token = _get_admin_token(client)
    headers = {"Authorization": f"Bearer {token}"}

    # Load realistic 24-month sample dataset
    r_sample = client.post("/api/datasets/load-sample", headers=headers)
    assert r_sample.status_code == 201
    ds_id = r_sample.json()["id"]

    # Train all 5 ML models
    r_all = client.post(f"/api/ml/{ds_id}/train-all", headers=headers)
    assert r_all.status_code == 200
    body = r_all.json()
    assert len(body["skipped_or_errors"]) == 0
    trained = body["trained"]
    assert set(trained.keys()) == {
        "revenue_forecast",
        "churn_prediction",
        "customer_segmentation",
        "demand_forecast",
        "anomaly_detection",
    }

    # 1. Revenue Forecast checks
    rf = trained["revenue_forecast"]
    assert rf["evaluation"]["rmse"] > 0
    assert rf["evaluation"]["mape"] < 40.0
    assert all(lc["passed"] for lc in rf["leakage_checks"])
    for pt in rf["predictions"]["forecast"]:
        assert pt["ci_lower_95"] <= pt["predicted_revenue"] <= pt["ci_upper_95"]

    # 2. Churn Prediction checks
    cp = trained["churn_prediction"]
    assert cp["evaluation"]["roc_auc"] >= 0.70
    assert cp["evaluation"]["precision"] is not None
    assert cp["evaluation"]["recall"] is not None
    assert cp["evaluation"]["f1_score"] is not None
    assert cp["predictions"]["high_risk_count"] > 0
    assert all(lc["passed"] for lc in cp["leakage_checks"])

    # 3. Customer Segmentation checks
    seg = trained["customer_segmentation"]
    assert seg["evaluation"]["silhouette_score"] > 0.1
    seg_custs = sum(s["customer_count"] for s in seg["predictions"]["segments"])
    assert seg_custs == seg["predictions"]["total_customers"]

    # 4. Product Demand Forecast checks (detects margin-eroding products)
    dem = trained["demand_forecast"]
    assert dem["evaluation"]["rmse"] >= 0
    at_risk_names = {p["product"] for p in dem["predictions"]["at_risk_unprofitable_products"]}
    assert len(at_risk_names) >= 1

    # 5. Anomaly Detection checks (catches injected anomalies)
    anom = trained["anomaly_detection"]
    assert anom["predictions"]["flagged_transaction_count"] >= 5

    # Retrain revenue forecast -> verify version increments to v2
    r_v2 = client.post(f"/api/ml/{ds_id}/train/revenue_forecast", headers=headers, json={"horizon_periods": 3})
    assert r_v2.status_code == 200
    assert r_v2.json()["version"] == 2
    assert len(r_v2.json()["predictions"]["forecast"]) == 3


def test_ml_sparse_unseen_data_returns_clean_400(client):
    token = _get_admin_token(client)
    headers = {"Authorization": f"Bearer {token}"}

    tiny_csv = b"date,revenue\n2025-01-01,100\n2025-01-02,120\n"
    r_up = client.post(
        "/api/datasets/upload",
        headers=headers,
        files={"file": ("tiny.csv", io.BytesIO(tiny_csv), "text/csv")},
        data={"name": "Tiny Unseen"},
    )
    ds_id = r_up.json()["id"]

    r_rf = client.post(f"/api/ml/{ds_id}/train/revenue_forecast", headers=headers)
    assert r_rf.status_code == 400
    r_ch = client.post(f"/api/ml/{ds_id}/train/churn_prediction", headers=headers)
    assert r_ch.status_code == 400
