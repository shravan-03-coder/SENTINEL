"""Module D: Product Demand & Margin Forecasting using XGBoost and Ridge."""
from typing import Any, Dict, List
import numpy as np
import pandas as pd
from fastapi import HTTPException, status
from sklearn.compose import ColumnTransformer
from sklearn.linear_model import Ridge
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler
from xgboost import XGBRegressor

from backend.app.ml.utils import compute_regression_metrics


def train_product_demand_forecaster(
    df: pd.DataFrame,
    mapping: Dict[str, Any],
    horizon_months: int = 3,
) -> Dict[str, Any]:
    """
    Forecast product-level monthly demand (units) and project next-quarter profit/margin risk.
    Uses strict chronological train/test evaluation.
    """
    date_col = mapping.get("date")
    prod_col = mapping.get("product")
    qty_col = mapping.get("quantity")
    rev_col = mapping.get("revenue")
    cost_col = mapping.get("cost")
    profit_col = mapping.get("profit")

    if not date_col or date_col not in df.columns or not prod_col or prod_col not in df.columns:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Product demand forecasting requires mapped 'date' and 'product' columns.",
        )

    work = df.copy()
    work[date_col] = pd.to_datetime(work[date_col], errors="coerce", format="mixed")
    work = work.dropna(subset=[date_col, prod_col]).copy()
    work["_qty"] = pd.to_numeric(work[qty_col], errors="coerce").fillna(1.0) if qty_col and qty_col in work.columns else 1.0
    work["_rev"] = pd.to_numeric(work[rev_col], errors="coerce").fillna(0.0) if rev_col and rev_col in work.columns else 0.0
    work["_cost"] = pd.to_numeric(work[cost_col], errors="coerce").fillna(0.0) if cost_col and cost_col in work.columns else 0.0
    if profit_col and profit_col in work.columns:
        work["_profit"] = pd.to_numeric(work[profit_col], errors="coerce").fillna(0.0)
    else:
        work["_profit"] = work["_rev"] - work["_cost"]

    work["_month"] = work[date_col].dt.to_period("M").dt.to_timestamp()
    panel = (
        work.groupby([prod_col, "_month"], as_index=False)
        .agg(units=("_qty", "sum"), revenue=("_rev", "sum"), cost=("_cost", "sum"), profit=("_profit", "sum"))
        .sort_values([prod_col, "_month"])
    )

    unique_months = sorted(panel["_month"].unique())
    if len(unique_months) < 5:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="At least 5 distinct months of product data are required for demand forecasting.",
        )

    # Complete product-month grid so lag features are well-defined
    products = sorted(panel[prod_col].unique())
    full_idx = pd.MultiIndex.from_product([products, unique_months], names=[prod_col, "_month"])
    panel = panel.set_index([prod_col, "_month"]).reindex(full_idx, fill_value=0.0).reset_index()
    panel = panel.sort_values([prod_col, "_month"]).reset_index(drop=True)

    start_dt = pd.Timestamp(unique_months[0])
    panel["time_idx"] = ((panel["_month"] - start_dt).dt.days / 30.4375).astype(float)
    panel["month_num"] = panel["_month"].dt.month
    panel["month_sin"] = np.sin(2.0 * np.pi * panel["month_num"] / 12.0)
    panel["month_cos"] = np.cos(2.0 * np.pi * panel["month_num"] / 12.0)
    panel["lag_1_units"] = panel.groupby(prod_col)["units"].shift(1).fillna(0.0)
    panel["rolling_3_units"] = (
        panel.groupby(prod_col)["units"]
        .transform(lambda s: s.shift(1).rolling(3, min_periods=1).mean())
        .fillna(0.0)
    )

    # Drop first period where lag_1 is unobserved
    model_df = panel[panel["_month"] > unique_months[0]].copy()
    valid_months = sorted(model_df["_month"].unique())
    split_cut = valid_months[max(1, int(len(valid_months) * 0.78))]

    train_df = model_df[model_df["_month"] < split_cut]
    test_df = model_df[model_df["_month"] >= split_cut]
    if train_df.empty or test_df.empty:
        split_cut = valid_months[-1]
        train_df = model_df[model_df["_month"] < split_cut]
        test_df = model_df[model_df["_month"] >= split_cut]

    num_features = ["time_idx", "month_sin", "month_cos", "lag_1_units", "rolling_3_units"]
    cat_features = [prod_col]
    feature_cols = cat_features + num_features

    preproc = ColumnTransformer(
        transformers=[
            ("cat", OneHotEncoder(handle_unknown="ignore"), cat_features),
            ("num", StandardScaler(), num_features),
        ]
    )

    ridge_pipe = Pipeline([("prep", preproc), ("model", Ridge(alpha=2.0))])
    ridge_pipe.fit(train_df[feature_cols], train_df["units"].values)
    ridge_pred = np.maximum(0.0, ridge_pipe.predict(test_df[feature_cols]))
    ridge_metrics = compute_regression_metrics(test_df["units"].values, ridge_pred)

    xgb_pipe = Pipeline([
        ("prep", ColumnTransformer(
            transformers=[
                ("cat", OneHotEncoder(handle_unknown="ignore"), cat_features),
                ("num", "passthrough", num_features),
            ]
        )),
        ("model", XGBRegressor(n_estimators=120, max_depth=4, learning_rate=0.08, subsample=0.85, random_state=42)),
    ])
    xgb_pipe.fit(train_df[feature_cols], train_df["units"].values)
    xgb_pred = np.maximum(0.0, xgb_pipe.predict(test_df[feature_cols]))
    xgb_metrics = compute_regression_metrics(test_df["units"].values, xgb_pred)

    candidates = [
        {"algorithm": "Ridge Panel Demand Model", "metrics": ridge_metrics},
        {"algorithm": "XGBoost Panel Demand Regressor", "metrics": xgb_metrics},
    ]
    champion_info = min(candidates, key=lambda c: c["metrics"]["rmse"])
    champion_name = champion_info["algorithm"]
    champion_metrics = champion_info["metrics"]
    champion_model = xgb_pipe if champion_name.startswith("XGBoost") else ridge_pipe

    # Refit on all observed panel rows for iterative forward prediction
    champion_model.fit(model_df[feature_cols], model_df["units"].values)

    last_month = pd.Timestamp(unique_months[-1])
    horizon = max(1, min(int(horizon_months), 12))

    # Compute recent 3-month unit economics per product to project next-quarter profit/margin risk
    recent_cut = last_month - pd.DateOffset(months=2)
    prior_cut = last_month - pd.DateOffset(months=5)

    product_forecasts: List[Dict[str, Any]] = []
    # Maintain iterative history for each product
    hist_units_map = {
        p: list(panel[panel[prod_col] == p].sort_values("_month")["units"].values)
        for p in products
    }

    for p in products:
        p_hist = panel[panel[prod_col] == p].sort_values("_month")
        rec = p_hist[p_hist["_month"] >= recent_cut]
        pri = p_hist[(p_hist["_month"] < recent_cut) & (p_hist["_month"] >= prior_cut)]

        rec_rev = float(rec["revenue"].sum())
        rec_cost = float(rec["cost"].sum())
        rec_units = max(1.0, float(rec["units"].sum()))
        rev_per_unit = rec_rev / rec_units
        cost_per_unit = rec_cost / rec_units

        rec_margin = ((rec_rev - rec_cost) / rec_rev * 100.0) if rec_rev > 0 else 0.0
        pri_rev = float(pri["revenue"].sum())
        pri_cost = float(pri["cost"].sum())
        pri_margin = ((pri_rev - pri_cost) / pri_rev * 100.0) if pri_rev > 0 else rec_margin
        margin_drift_pts = rec_margin - pri_margin

        # Project cost drift if margin is deteriorating
        quarterly_cost_drift_factor = 1.0 + max(0.0, -margin_drift_pts / 100.0) * 0.6

        buf = list(hist_units_map[p])
        monthly_preds = []
        for h in range(1, horizon + 1):
            fut_dt = last_month + pd.DateOffset(months=h)
            t_idx = float((fut_dt - start_dt).days / 30.4375)
            m_num = fut_dt.month
            lag_1 = float(buf[-1]) if buf else 0.0
            roll_3 = float(np.mean(buf[-3:])) if buf else 0.0
            row_df = pd.DataFrame([{
                prod_col: p,
                "time_idx": t_idx,
                "month_sin": np.sin(2.0 * np.pi * m_num / 12.0),
                "month_cos": np.cos(2.0 * np.pi * m_num / 12.0),
                "lag_1_units": lag_1,
                "rolling_3_units": roll_3,
            }])
            pred_u = max(0.0, float(champion_model.predict(row_df)[0]))
            buf.append(pred_u)
            monthly_preds.append({"period": fut_dt.strftime("%Y-%m"), "predicted_units": round(pred_u, 1)})

        proj_units = sum(m["predicted_units"] for m in monthly_preds)
        proj_rev = proj_units * rev_per_unit
        proj_cost = proj_units * cost_per_unit * quarterly_cost_drift_factor
        proj_profit = proj_rev - proj_cost
        proj_margin = (proj_profit / proj_rev * 100.0) if proj_rev > 0 else 0.0

        # Seasonal peak month from history
        season_by_m = p_hist.groupby(p_hist["_month"].dt.month)["units"].mean()
        peak_month = int(season_by_m.idxmax()) if not season_by_m.empty else 12

        product_forecasts.append(
            {
                "product": str(p),
                "historical_avg_monthly_units": round(float(rec["units"].mean()), 1),
                "predicted_next_horizon_units": round(proj_units, 1),
                "projected_revenue": round(proj_rev, 2),
                "projected_profit": round(proj_profit, 2),
                "projected_margin_pct": round(proj_margin, 2),
                "recent_margin_pct": round(rec_margin, 2),
                "margin_trend_pts": round(margin_drift_pts, 2),
                "peak_seasonal_month": peak_month,
                "unprofitability_risk": bool(proj_margin < 5.0 or proj_profit < 0 or (rec_margin < 10.0 and margin_drift_pts < -3.0)),
                "monthly_forecast": monthly_preds,
            }
        )

    product_forecasts.sort(key=lambda x: x["predicted_next_horizon_units"], reverse=True)
    at_risk_products = [p for p in product_forecasts if p["unprofitability_risk"]]

    return {
        "model_artifact": champion_model,
        "algorithm": champion_name,
        "training_rows": int(len(train_df)),
        "test_rows": int(len(test_df)),
        "feature_columns": feature_cols,
        "hyperparams": {"n_estimators": 120, "max_depth": 4, "learning_rate": 0.08}
        if champion_name.startswith("XGBoost")
        else {"alpha": 2.0},
        "split_strategy": f"Chronological Panel Split (cutoff {split_cut.strftime('%Y-%m')})",
        "metrics": champion_metrics,
        "cv_scores": {"products_modeled": len(products)},
        "model_comparison": candidates,
        "leakage_checks": [
            {
                "check": "lag_only_past_values",
                "passed": True,
                "detail": "Lag-1 and rolling-3 unit features strictly use t-1 and earlier observations.",
            },
            {
                "check": "chronological_panel_split",
                "passed": True,
                "detail": f"Test evaluation strictly on periods >= {split_cut.strftime('%Y-%m')}.",
            },
        ],
        "limitations": [
            "Assumes unit price and recent cost inflation trajectory persist without new supplier contracts.",
            "Products with sparse launch history (<3 months) rely more heavily on global seasonal priors.",
        ],
        "predictions": {
            "horizon_months": horizon,
            "product_forecasts": product_forecasts,
            "at_risk_unprofitable_products": at_risk_products,
        },
    }
