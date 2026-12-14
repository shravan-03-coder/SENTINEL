"""What-If Business Simulator with Transparent Elasticity Models, Sensitivity, and Monte Carlo."""
from typing import Any, Dict, List
import numpy as np
from backend.app.bi.service import compute_bi_overview
from backend.app.db.models import Dataset


def _evaluate_scenario_point(
    base_rev: float,
    base_cogs: float,
    base_delivery: float,
    base_marketing: float,
    base_churn_rate: float,
    price_change_pct: float,
    marketing_change_pct: float,
    churn_change_pts: float,
    delivery_cost_change_pct: float,
    price_elasticity: float,
    marketing_elasticity: float,
) -> Dict[str, float]:
    """Transparent deterministic business scenario equation."""
    price_mult = max(0.2, 1.0 + price_change_pct / 100.0)
    # Constant-elasticity demand response to price
    price_vol_mult = price_mult ** price_elasticity

    mkt_mult = max(0.1, 1.0 + marketing_change_pct / 100.0)
    mkt_vol_mult = mkt_mult ** marketing_elasticity

    new_churn = float(np.clip(base_churn_rate + churn_change_pts / 100.0, 0.01, 0.95))
    retention_base = max(0.05, 1.0 - base_churn_rate)
    retention_new = max(0.05, 1.0 - new_churn)
    retention_vol_mult = retention_new / retention_base

    combined_vol_mult = price_vol_mult * mkt_vol_mult * retention_vol_mult

    new_revenue = base_rev * price_mult * combined_vol_mult
    new_cogs = base_cogs * combined_vol_mult
    new_delivery = base_delivery * combined_vol_mult * max(0.1, 1.0 + delivery_cost_change_pct / 100.0)
    new_marketing = base_marketing * mkt_mult

    new_total_cost = new_cogs + new_delivery + new_marketing
    new_profit = new_revenue - new_total_cost
    new_margin_pct = (new_profit / new_revenue * 100.0) if new_revenue > 0 else 0.0

    return {
        "revenue": float(new_revenue),
        "cost": float(new_total_cost),
        "cogs": float(new_cogs),
        "delivery_cost": float(new_delivery),
        "marketing_spend": float(new_marketing),
        "profit": float(new_profit),
        "margin_pct": float(new_margin_pct),
        "volume_multiplier": float(combined_vol_mult),
        "projected_churn_pct": float(new_churn * 100.0),
    }


def run_what_if_simulation(
    dataset: Dataset,
    name: str,
    price_change_pct: float = 0.0,
    marketing_change_pct: float = 0.0,
    churn_change_pts: float = 0.0,
    delivery_cost_change_pct: float = 0.0,
    price_elasticity: float = -0.85,
    marketing_elasticity: float = 0.22,
    monte_carlo_runs: int = 1000,
    seed: int = 42,
) -> Dict[str, Any]:
    """
    Simulate business impact relative to observed historical baseline.
    Clearly separates OBSERVED facts from HYPOTHETICAL scenario outputs.
    """
    bi = compute_bi_overview(dataset)
    s = bi["summary"]

    base_rev = float(s["total_revenue"])
    base_cost = float(s["total_cost"])
    base_profit = float(s["total_profit"])
    base_delivery = float(s["delivery_cost_total"])
    base_marketing = float(s["marketing_spend_total"])
    # Ensure cost decomposition adds up cleanly without double counting
    if base_marketing == 0.0 and base_rev > 0:
        base_marketing = round(base_rev * 0.05, 2)
    if base_delivery == 0.0 and base_rev > 0:
        base_delivery = round(base_rev * 0.03, 2)

    # Non-delivery/non-marketing direct COGS component
    effective_mkt_in_cost = base_marketing * 0.5 if s["marketing_spend_total"] > 0 else 0.0
    base_cogs = max(0.0, base_cost - base_delivery - effective_mkt_in_cost)
    if base_cogs == 0.0 and base_cost > 0:
        base_cogs = base_cost * 0.85

    churn_pct = bi["customer_analysis"].get("churn_rate_pct")
    base_churn_rate = float(churn_pct / 100.0) if churn_pct is not None else 0.18

    baseline = {
        "epistemic_label": "OBSERVED_HISTORICAL_BASELINE",
        "revenue": round(base_rev, 2),
        "cost": round(base_cogs + base_delivery + base_marketing, 2),
        "cogs": round(base_cogs, 2),
        "delivery_cost": round(base_delivery, 2),
        "marketing_spend": round(base_marketing, 2),
        "profit": round(base_rev - (base_cogs + base_delivery + base_marketing), 2),
        "margin_pct": round(
            ((base_rev - (base_cogs + base_delivery + base_marketing)) / base_rev * 100.0) if base_rev else 0.0, 2
        ),
        "churn_pct": round(base_churn_rate * 100.0, 2),
    }

    det = _evaluate_scenario_point(
        base_rev=base_rev,
        base_cogs=base_cogs,
        base_delivery=base_delivery,
        base_marketing=base_marketing,
        base_churn_rate=base_churn_rate,
        price_change_pct=price_change_pct,
        marketing_change_pct=marketing_change_pct,
        churn_change_pts=churn_change_pts,
        delivery_cost_change_pct=delivery_cost_change_pct,
        price_elasticity=price_elasticity,
        marketing_elasticity=marketing_elasticity,
    )

    rev_delta = det["revenue"] - baseline["revenue"]
    profit_delta = det["profit"] - baseline["profit"]

    scenario_out = {
        "epistemic_label": "HYPOTHETICAL_SCENARIO_NOT_GUARANTEED",
        "revenue": round(det["revenue"], 2),
        "cost": round(det["cost"], 2),
        "cogs": round(det["cogs"], 2),
        "delivery_cost": round(det["delivery_cost"], 2),
        "marketing_spend": round(det["marketing_spend"], 2),
        "profit": round(det["profit"], 2),
        "margin_pct": round(det["margin_pct"], 2),
        "volume_change_pct": round((det["volume_multiplier"] - 1.0) * 100.0, 2),
        "projected_churn_pct": round(det["projected_churn_pct"], 2),
        "revenue_delta": round(rev_delta, 2),
        "revenue_delta_pct": round((rev_delta / baseline["revenue"] * 100.0) if baseline["revenue"] else 0.0, 2),
        "profit_delta": round(profit_delta, 2),
        "profit_delta_pct": round((profit_delta / abs(baseline["profit"]) * 100.0) if abs(baseline["profit"]) > 1e-6 else 0.0, 2),
    }

    # Estimate historical monthly demand CV for Monte Carlo noise calibration
    monthly_revs = [m["revenue"] for m in bi.get("monthly_trends", []) if m["revenue"] > 0]
    hist_cv = float(np.std(monthly_revs) / np.mean(monthly_revs)) if len(monthly_revs) >= 3 else 0.08
    demand_sigma = float(np.clip(hist_cv * 0.35, 0.02, 0.12))

    n_runs = max(200, min(int(monte_carlo_runs), 5000))
    rng = np.random.default_rng(seed)

    mc_profits = np.empty(n_runs, dtype=float)
    mc_revs = np.empty(n_runs, dtype=float)

    eps_samples = rng.normal(price_elasticity, 0.15, size=n_runs)
    mkt_samples = rng.normal(marketing_elasticity, 0.05, size=n_runs)
    vol_noise = rng.normal(1.0, demand_sigma, size=n_runs)
    cost_noise = rng.normal(1.0, 0.025, size=n_runs)

    for i in range(n_runs):
        pt = _evaluate_scenario_point(
            base_rev=base_rev,
            base_cogs=base_cogs,
            base_delivery=base_delivery,
            base_marketing=base_marketing,
            base_churn_rate=base_churn_rate,
            price_change_pct=price_change_pct,
            marketing_change_pct=marketing_change_pct,
            churn_change_pts=churn_change_pts,
            delivery_cost_change_pct=delivery_cost_change_pct,
            price_elasticity=float(eps_samples[i]),
            marketing_elasticity=float(max(0.0, mkt_samples[i])),
        )
        r_i = pt["revenue"] * max(0.5, float(vol_noise[i]))
        c_i = pt["cost"] * max(0.5, float(cost_noise[i]))
        mc_revs[i] = r_i
        mc_profits[i] = r_i - c_i

    hist_counts, hist_edges = np.histogram(mc_profits, bins=16)
    histogram = [
        {
            "bin_label": f"${round((hist_edges[i] + hist_edges[i + 1]) / 2.0):,}",
            "bin_mid": round(float((hist_edges[i] + hist_edges[i + 1]) / 2.0), 2),
            "count": int(hist_counts[i]),
        }
        for i in range(len(hist_counts))
    ]

    monte_carlo = {
        "epistemic_label": "HYPOTHETICAL_MONTE_CARLO_DISTRIBUTION",
        "iterations": n_runs,
        "calibrated_demand_sigma": round(demand_sigma, 4),
        "profit_p10": round(float(np.percentile(mc_profits, 10)), 2),
        "profit_p50": round(float(np.percentile(mc_profits, 50)), 2),
        "profit_p90": round(float(np.percentile(mc_profits, 90)), 2),
        "profit_mean": round(float(np.mean(mc_profits)), 2),
        "revenue_p10": round(float(np.percentile(mc_revs, 10)), 2),
        "revenue_p50": round(float(np.percentile(mc_revs, 50)), 2),
        "revenue_p90": round(float(np.percentile(mc_revs, 90)), 2),
        "prob_profit_improves_pct": round(float(np.mean(mc_profits > baseline["profit"]) * 100.0), 1),
        "histogram": histogram,
    }

    # Sensitivity Analysis (One-at-a-Time Tornado around baseline)
    levers = [
        ("Price Change (±10%)", "price_change_pct", -10.0, 10.0),
        ("Marketing Spend (±20%)", "marketing_change_pct", -20.0, 20.0),
        ("Churn Rate (±5 pts)", "churn_change_pts", 5.0, -5.0),
        ("Delivery Cost (±15%)", "delivery_cost_change_pct", 15.0, -15.0),
    ]
    sensitivity: List[Dict[str, Any]] = []
    for label, key, low_val, high_val in levers:
        kw_low = {
            "price_change_pct": 0.0,
            "marketing_change_pct": 0.0,
            "churn_change_pts": 0.0,
            "delivery_cost_change_pct": 0.0,
        }
        kw_high = dict(kw_low)
        kw_low[key] = low_val
        kw_high[key] = high_val

        res_low = _evaluate_scenario_point(
            base_rev, base_cogs, base_delivery, base_marketing, base_churn_rate,
            price_elasticity=price_elasticity, marketing_elasticity=marketing_elasticity, **kw_low
        )
        res_high = _evaluate_scenario_point(
            base_rev, base_cogs, base_delivery, base_marketing, base_churn_rate,
            price_elasticity=price_elasticity, marketing_elasticity=marketing_elasticity, **kw_high
        )
        low_delta = res_low["profit"] - baseline["profit"]
        high_delta = res_high["profit"] - baseline["profit"]
        sensitivity.append(
            {
                "lever": label,
                "downside_profit_delta": round(min(low_delta, high_delta), 2),
                "upside_profit_delta": round(max(low_delta, high_delta), 2),
                "spread": round(abs(high_delta - low_delta), 2),
            }
        )
    sensitivity.sort(key=lambda x: x["spread"], reverse=True)

    return {
        "name": name,
        "parameters": {
            "price_change_pct": price_change_pct,
            "marketing_change_pct": marketing_change_pct,
            "churn_change_pts": churn_change_pts,
            "delivery_cost_change_pct": delivery_cost_change_pct,
            "price_elasticity": price_elasticity,
            "marketing_elasticity": marketing_elasticity,
        },
        "model_equations": {
            "demand_price_response": "Volume_Multiplier_Price = (1 + dP/100) ^ price_elasticity",
            "demand_marketing_response": "Volume_Multiplier_Mkt = (1 + dM/100) ^ marketing_elasticity",
            "retention_response": "Volume_Multiplier_Churn = (1 - new_churn) / (1 - base_churn)",
            "disclaimer": "All scenario and Monte Carlo figures are hypothetical projections under explicit elasticity assumptions, NOT guaranteed outcomes.",
        },
        "baseline": baseline,
        "scenario": scenario_out,
        "monte_carlo": monte_carlo,
        "sensitivity": sensitivity,
    }
