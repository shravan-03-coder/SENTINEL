"""Deterministic generator for realistic enterprise sample datasets."""
from pathlib import Path
import numpy as np
import pandas as pd


def generate_enterprise_sample_df(seed: int = 42) -> pd.DataFrame:
    """
    Generate 24 months (2024-01-01 to 2025-12-31) of multi-region B2B/B2C enterprise
    transactions with seasonal cycles, product margin drift, customer churn signals,
    and realistic revenue/order anomalies.
    """
    rng = np.random.default_rng(seed)

    regions = ["North America", "Europe", "Asia Pacific", "Latin America", "Middle East"]
    region_weights = [0.36, 0.27, 0.21, 0.10, 0.06]
    region_growth = {
        "North America": 1.00,
        "Europe": 1.04,
        "Asia Pacific": 1.14,
        "Latin America": 0.96,
        "Middle East": 1.08,
    }

    products = [
        ("CloudCore Suite", "SaaS", 420.0, 110.0, 0.02),
        ("Sentinel Telemetry", "SaaS", 290.0, 85.0, 0.01),
        ("EdgeGate Router X1", "Hardware", 680.0, 440.0, -0.01),
        ("DataVault Appliance", "Hardware", 1250.0, 810.0, 0.00),
        ("Legacy Tape Bridge", "Hardware", 310.0, 275.0, -0.18),   # trending unprofitable
        ("Budget Connector Pack", "Add-on", 95.0, 82.0, -0.15),     # trending unprofitable
        ("AI Ops Copilot", "SaaS", 540.0, 135.0, 0.05),
        ("FlowSync API", "SaaS", 210.0, 58.0, 0.03),
        ("Enterprise SLA Gold", "Services", 890.0, 390.0, 0.01),
        ("Onboarding Pro", "Services", 450.0, 240.0, -0.04),
        ("SecureMesh Node", "Hardware", 520.0, 315.0, 0.00),
        ("Analytics Studio", "SaaS", 360.0, 92.0, 0.04),
    ]

    # Build 360 customers with latent churn propensity
    n_customers = 360
    customer_ids = [f"CUST-{1000 + i}" for i in range(n_customers)]
    cust_regions = rng.choice(regions, size=n_customers, p=region_weights)
    cust_tiers = rng.choice(["Enterprise", "Mid-Market", "SMB"], size=n_customers, p=[0.22, 0.43, 0.35])
    # ~24% customers exhibit churned status with realistic behavioral drivers
    cust_churn_latent = rng.beta(1.8, 5.2, size=n_customers)
    cust_support_tickets = rng.poisson(1.4 + 4.0 * cust_churn_latent)
    cust_tenure_months = np.clip(rng.normal(22 - 12 * cust_churn_latent, 8).round().astype(int), 1, 60)

    dates = pd.date_range("2024-01-01", "2025-12-31", freq="D")
    rows = []
    tx_counter = 10000

    for d in dates:
        day_idx = (d - dates[0]).days
        # Seasonal wave + moderate annual growth (~16% YoY)
        seasonal = 1.0 + 0.18 * np.sin(2 * np.pi * d.dayofyear / 365.25 - 0.5)
        q4_boost = 1.22 if d.month in (11, 12) else 1.0
        trend = 1.0 + 0.16 * (day_idx / 730.0)
        n_orders = int(np.clip(rng.poisson(5.2 * seasonal * q4_boost * trend), 1, 22))

        for _ in range(n_orders):
            tx_counter += 1
            c_idx = int(rng.integers(0, n_customers))
            # Churned customers drop off sharply in last 90 days
            if cust_churn_latent[c_idx] > 0.46 and day_idx > 610 and rng.random() < 0.88:
                c_idx = int(rng.integers(0, n_customers // 2))

            p_idx = int(rng.integers(0, len(products)))
            p_name, p_cat, base_price, base_cost, margin_drift = products[p_idx]

            tier = cust_tiers[c_idx]
            tier_qty_mult = {"Enterprise": 3.0, "Mid-Market": 1.6, "SMB": 1.0}[tier]
            qty = int(np.clip(rng.poisson(2.2 * tier_qty_mult), 1, 25))

            # Time-varying cost inflation on hardware/low-margin products
            cost_inflation = 1.0 + max(0.0, -margin_drift) * (day_idx / 365.0) * 1.4
            discount_pct = float(np.round(np.clip(rng.normal(0.06 + 0.08 * cust_churn_latent[c_idx], 0.04), 0.0, 0.30), 3))
            unit_price = float(np.round(base_price * region_growth[cust_regions[c_idx]] * rng.normal(1.0, 0.03), 2))
            unit_cost = float(np.round(base_cost * cost_inflation * rng.normal(1.0, 0.02), 2))

            gross_rev = unit_price * qty
            revenue = float(np.round(gross_rev * (1.0 - discount_pct), 2))
            delivery_cost = float(np.round((14.0 + 4.5 * qty if p_cat == "Hardware" else 2.5) * (1.0 + 0.12 * (day_idx / 730.0)), 2))
            marketing_spend = float(np.round(revenue * rng.uniform(0.06, 0.13), 2))
            cogs = float(np.round(unit_cost * qty, 2))
            total_cost = float(np.round(cogs + delivery_cost + marketing_spend * 0.5, 2))
            profit = float(np.round(revenue - total_cost, 2))

            is_churned = int(
                (cust_churn_latent[c_idx] > 0.42)
                or (cust_support_tickets[c_idx] >= 5 and discount_pct > 0.14)
            )

            rows.append(
                {
                    "transaction_id": f"TX-{tx_counter}",
                    "date": d.strftime("%Y-%m-%d"),
                    "customer_id": customer_ids[c_idx],
                    "customer_tier": tier,
                    "region": cust_regions[c_idx],
                    "product": p_name,
                    "category": p_cat,
                    "quantity": qty,
                    "unit_price": unit_price,
                    "unit_cost": unit_cost,
                    "discount_pct": discount_pct,
                    "delivery_cost": delivery_cost,
                    "marketing_spend": marketing_spend,
                    "revenue": revenue,
                    "cost": total_cost,
                    "profit": profit,
                    "support_tickets": int(cust_support_tickets[c_idx]),
                    "tenure_months": int(cust_tenure_months[c_idx]),
                    "churned": is_churned,
                }
            )

    df = pd.DataFrame(rows)

    # Inject 6 clear statistical anomalies for anomaly detection validation
    anomaly_indices = [120, 480, 950, 1620, 2340, 3100]
    for idx in anomaly_indices:
        if idx < len(df):
            if idx % 2 == 0:
                df.loc[idx, "quantity"] = int(df.loc[idx, "quantity"] * 9)
                df.loc[idx, "revenue"] = round(float(df.loc[idx, "revenue"]) * 8.5, 2)
                df.loc[idx, "profit"] = round(float(df.loc[idx, "revenue"]) - float(df.loc[idx, "cost"]), 2)
            else:
                df.loc[idx, "delivery_cost"] = round(float(df.loc[idx, "delivery_cost"]) * 12.0, 2)
                df.loc[idx, "cost"] = round(float(df.loc[idx, "cost"]) + float(df.loc[idx, "delivery_cost"]), 2)
                df.loc[idx, "profit"] = round(float(df.loc[idx, "revenue"]) - float(df.loc[idx, "cost"]), 2)

    return df


def export_sample_files(sample_dir: Path) -> dict:
    """Create reproducible CSV, Excel, and JSON sample datasets on disk."""
    sample_dir.mkdir(parents=True, exist_ok=True)
    df = generate_enterprise_sample_df(seed=42)

    csv_path = sample_dir / "enterprise_sales_transactions.csv"
    df.to_csv(csv_path, index=False)

    xlsx_path = sample_dir / "retail_multi_region_subset.xlsx"
    df.head(800).to_excel(xlsx_path, index=False)

    json_path = sample_dir / "b2b_subscriptions_sample.json"
    df[df["category"] == "SaaS"].head(600).to_json(json_path, orient="records", indent=2)

    return {
        "csv": str(csv_path),
        "xlsx": str(xlsx_path),
        "json": str(json_path),
        "rows": len(df),
    }
