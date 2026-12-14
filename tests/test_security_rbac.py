"""Tests for authentication, RBAC permissions, dataset isolation, and audit logs."""
import io


def _auth_header(token: str) -> dict:
    return {"Authorization": f"Bearer {token}"}


def test_auth_rbac_and_dataset_isolation(client, admin_auth):
    # Health endpoint check
    r_health = client.get("/api/health")
    assert r_health.status_code == 200
    assert r_health.json()["status"] == "ok"

    # Unauthenticated request must fail
    r_unauth = client.get("/api/datasets")
    assert r_unauth.status_code == 401

    admin_token = admin_auth["access_token"]
    assert admin_auth["user"]["role"] == "admin"

    # Register Analyst A
    r_a = client.post(
        "/api/auth/register",
        json={
            "email": "rbac_analyst_a@sentinel.test",
            "full_name": "Analyst A",
            "password": "password123",
            "role": "analyst",
        },
    )
    assert r_a.status_code == 201
    token_a = r_a.json()["access_token"]
    assert r_a.json()["user"]["role"] == "analyst"

    # Register Analyst B
    r_b = client.post(
        "/api/auth/register",
        json={
            "email": "rbac_analyst_b@sentinel.test",
            "full_name": "Analyst B",
            "password": "password123",
            "role": "analyst",
        },
    )
    assert r_b.status_code == 201
    token_b = r_b.json()["access_token"]

    # Register Viewer
    r_v = client.post(
        "/api/auth/register",
        json={
            "email": "rbac_viewer@sentinel.test",
            "full_name": "Viewer User",
            "password": "password123",
            "role": "viewer",
        },
    )
    assert r_v.status_code == 201
    token_v = r_v.json()["access_token"]
    assert r_v.json()["user"]["role"] == "viewer"

    # Analyst A uploads a private dataset
    csv_bytes = b"date,revenue,profit,customer_id,product\n2025-01-01,1000,300,C1,Widget\n2025-02-01,1200,350,C2,Widget\n"
    r_up = client.post(
        "/api/datasets/upload",
        headers=_auth_header(token_a),
        files={"file": ("private.csv", io.BytesIO(csv_bytes), "text/csv")},
        data={"name": "Private Dataset A", "is_shared_org": "false"},
    )
    assert r_up.status_code == 201
    ds_id = r_up.json()["id"]

    # Analyst B must NOT see or access Analyst A's private dataset
    r_b_get = client.get(f"/api/datasets/{ds_id}", headers=_auth_header(token_b))
    assert r_b_get.status_code == 403

    # Admin CAN access and view audit logs
    r_adm_get = client.get(f"/api/datasets/{ds_id}", headers=_auth_header(admin_token))
    assert r_adm_get.status_code == 200

    # Viewer CANNOT upload or delete datasets or train models
    r_v_up = client.post(
        "/api/datasets/upload",
        headers=_auth_header(token_v),
        files={"file": ("v.csv", io.BytesIO(csv_bytes), "text/csv")},
        data={"name": "Viewer Upload"},
    )
    assert r_v_up.status_code == 403

    r_v_del = client.delete(f"/api/datasets/{ds_id}", headers=_auth_header(token_v))
    assert r_v_del.status_code == 403

    # Non-admin cannot view audit logs or user list
    assert client.get("/api/admin/audit-logs", headers=_auth_header(token_a)).status_code == 403
    assert client.get("/api/admin/users", headers=_auth_header(token_a)).status_code == 403
    assert client.get("/api/admin/audit-logs", headers=_auth_header(admin_token)).status_code == 200
    assert client.get("/api/admin/users", headers=_auth_header(admin_token)).status_code == 200

    # Invalid login rejected
    r_bad = client.post("/api/auth/login", json={"email": "rbac_analyst_a@sentinel.test", "password": "wrong"})
    assert r_bad.status_code == 401

    # Analyst A can delete their own dataset
    r_a_del = client.delete(f"/api/datasets/{ds_id}", headers=_auth_header(token_a))
    assert r_a_del.status_code == 200
    assert r_a_del.json()["deleted"] is True
