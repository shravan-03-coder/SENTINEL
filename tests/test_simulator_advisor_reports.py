"""Tests for What-If Simulator, LangGraph AI Advisor, and PDF/Excel Report Generation."""
import io
import openpyxl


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


def _get_or_load_sample_dataset(client, headers) -> int:
    r_list = client.get("/api/datasets", headers=headers)
    for d in r_list.json()["datasets"]:
        if "Sample" in d["name"]:
            return d["id"]
    r_sample = client.post("/api/datasets/load-sample", headers=headers)
    return r_sample.json()["id"]


def test_what_if_simulator_calculations_and_monte_carlo(client):
    token = _get_admin_token(client)
    headers = {"Authorization": f"Bearer {token}"}
    ds_id = _get_or_load_sample_dataset(client, headers)

    # Zero-change baseline scenario must match baseline closely
    r_zero = client.post(
        f"/api/simulator/{ds_id}/run",
        headers=headers,
        json={
            "name": "Zero Change Check",
            "price_change_pct": 0.0,
            "marketing_change_pct": 0.0,
            "churn_change_pts": 0.0,
            "delivery_cost_change_pct": 0.0,
            "monte_carlo_runs": 400,
        },
    )
    assert r_zero.status_code == 200
    z = r_zero.json()
    assert abs(z["scenario"]["profit_delta"]) < 1.0
    assert z["baseline"]["epistemic_label"] == "OBSERVED_HISTORICAL_BASELINE"
    assert z["scenario"]["epistemic_label"] == "HYPOTHETICAL_SCENARIO_NOT_GUARANTEED"

    # Delivery cost increase (+25%) must decrease profit relative to baseline
    r_deliv = client.post(
        f"/api/simulator/{ds_id}/run",
        headers=headers,
        json={
            "name": "Delivery Cost Shock +25%",
            "delivery_cost_change_pct": 25.0,
            "monte_carlo_runs": 500,
        },
    )
    assert r_deliv.status_code == 200
    d = r_deliv.json()
    assert d["scenario"]["profit_delta"] < 0
    mc = d["monte_carlo"]
    assert mc["profit_p10"] <= mc["profit_p50"] <= mc["profit_p90"]
    assert len(d["sensitivity"]) == 4

    # Churn reduction (-5 pts) must increase profit
    r_churn = client.post(
        f"/api/simulator/{ds_id}/run",
        headers=headers,
        json={
            "name": "Churn Reduction -5 pts",
            "churn_change_pts": -5.0,
            "monte_carlo_runs": 500,
        },
    )
    assert r_churn.status_code == 200
    assert r_churn.json()["scenario"]["profit_delta"] > 0


def test_langgraph_advisor_workflow_and_report_exports(client):
    token = _get_admin_token(client)
    headers = {"Authorization": f"Bearer {token}"}
    ds_id = _get_or_load_sample_dataset(client, headers)

    # Ask AI Advisor
    r_adv = client.post(
        f"/api/advisor/{ds_id}/ask",
        headers=headers,
        json={"question": "Which products are likely to become unprofitable next quarter?"},
    )
    assert r_adv.status_code == 200
    adv = r_adv.json()
    agent_names = [a["agent"] for a in adv["agent_trace"]]
    assert agent_names == [
        "Business Analyst Agent",
        "Forecasting Agent",
        "Risk Detection Agent",
        "Scenario Simulation Agent",
        "Recommendation Agent",
        "Reporting Agent",
    ]
    assert len(adv["report"]["observed_facts"]) >= 1
    assert len(adv["report"]["recommendations"]) >= 1
    assert len(adv["report"]["direct_answer"]) > 20

    # Generate and download all 4 report types in both PDF and Excel
    for r_type in ("executive", "forecast", "customer_risk", "scenario"):
        for fmt in ("pdf", "xlsx"):
            r_gen = client.post(
                f"/api/reports/{ds_id}/generate",
                headers=headers,
                json={"report_type": r_type, "format": fmt},
            )
            assert r_gen.status_code == 201
            dl_url = r_gen.json()["download_url"]
            r_dl = client.get(dl_url, headers=headers)
            assert r_dl.status_code == 200
            if fmt == "pdf":
                assert r_dl.content[:4] == b"%PDF"
                assert len(r_dl.content) > 1000
            else:
                wb = openpyxl.load_workbook(io.BytesIO(r_dl.content))
                assert "Summary" in wb.sheetnames
