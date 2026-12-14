"""Business Intelligence Engine and Safe AST Custom KPI Evaluator."""
import ast
import operator
from typing import Any, Dict, List, Optional
import numpy as np
import pandas as pd
from fastapi import HTTPException, status

from backend.app.db.models import CustomKPI, Dataset
from backend.app.ingestion.service import load_dataset_df

SAFE_BIN_OPS = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Mult: operator.mul,
    ast.Div: operator.truediv,
}
SAFE_UNARY_OPS = {
    ast.UAdd: operator.pos,
    ast.USub: operator.neg,
}
ALLOWED_AGGS = {"sum", "avg", "mean", "min", "max", "count", "nunique"}


def evaluate_kpi_formula(df: pd.DataFrame, formula: str) -> float:
    """
    Safely evaluate a KPI formula such as 'sum(profit) / sum(revenue) * 100'
    using Python AST traversal without eval() or arbitrary code execution.
    """
    try:
        tree = ast.parse(formula.strip(), mode="eval")
    except SyntaxError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Invalid KPI formula syntax: {exc}",
        ) from exc

    def _eval_node(node: ast.AST) -> float:
        if isinstance(node, ast.Expression):
            return _eval_node(node.body)
        if isinstance(node, ast.Constant):
            if isinstance(node.value, (int, float)):
                return float(node.value)
            raise ValueError("Only numeric constants are permitted.")
        if isinstance(node, ast.BinOp):
            op_fn = SAFE_BIN_OPS.get(type(node.op))
            if op_fn is None:
                raise ValueError(f"Unsupported operator: {type(node.op).__name__}")
            left = _eval_node(node.left)
            right = _eval_node(node.right)
            if isinstance(node.op, ast.Div) and abs(right) < 1e-12:
                return 0.0
            return float(op_fn(left, right))
        if isinstance(node, ast.UnaryOp):
            op_fn = SAFE_UNARY_OPS.get(type(node.op))
            if op_fn is None:
                raise ValueError(f"Unsupported unary operator: {type(node.op).__name__}")
            return float(op_fn(_eval_node(node.operand)))
        if isinstance(node, ast.Call):
            if not isinstance(node.func, ast.Name) or node.func.id.lower() not in ALLOWED_AGGS:
                raise ValueError(f"Allowed aggregation functions: {sorted(ALLOWED_AGGS)}")
            if len(node.args) != 1 or not isinstance(node.args[0], ast.Name):
                raise ValueError("Aggregation function requires exactly one column identifier, e.g. sum(revenue).")
            func_name = node.func.id.lower()
            col_name = node.args[0].id
            if col_name not in df.columns:
                raise ValueError(f"Column '{col_name}' does not exist in dataset.")
            series = df[col_name]
            if func_name == "count":
                return float(series.notna().sum())
            if func_name == "nunique":
                return float(series.nunique(dropna=True))
            num_series = pd.to_numeric(series, errors="coerce").dropna()
            if len(num_series) == 0:
                return 0.0
            if func_name == "sum":
                return float(num_series.sum())
            if func_name in {"avg", "mean"}:
                return float(num_series.mean())
            if func_name == "min":
                return float(num_series.min())
            if func_name == "max":
                return float(num_series.max())
        raise ValueError(f"Disallowed expression element: {type(node).__name__}")

    try:
        result = _eval_node(tree)
        return round(float(result), 4)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc


def _resolve_col(mapping: Dict[str, Optional[str]], df: pd.DataFrame, key: str) -> Optional[str]:
    col = mapping.get(key)
    if col and col in df.columns:
        return col
    return None


def _kpi_status(
    value: float,
    target: Optional[float],
    warning: Optional[float],
    critical: Optional[float],
    direction: str = "higher_is_better",
) -> str:
    if critical is not None:
        if (direction == "higher_is_better" and value <= critical) or (
            direction == "lower_is_better" and value >= critical
        ):
            return "critical"
    if warning is not None:
        if (direction == "higher_is_better" and value <= warning) or (
            direction == "lower_is_better" and value >= warning
        ):
            return "warning"
    if target is not None:
        if (direction == "higher_is_better" and value < target) or (
            direction == "lower_is_better" and value > target
        ):
            return "watch"
    return "healthy"


def compute_bi_overview(dataset: Dataset, custom_kpis: Optional[List[CustomKPI]] = None) -> Dict[str, Any]:
    """Compute complete Business Intelligence analytics directly from dataset rows."""
    df = load_dataset_df(dataset)
    mapping = dataset.column_mapping_json or {}

    date_col = _resolve_col(mapping, df, "date")
    rev_col = _resolve_col(mapping, df, "revenue")
    cost_col = _resolve_col(mapping, df, "cost")
    profit_col = _resolve_col(mapping, df, "profit")
    qty_col = _resolve_col(mapping, df, "quantity")
    cust_col = _resolve_col(mapping, df, "customer_id")
    prod_col = _resolve_col(mapping, df, "product")
    cat_col = _resolve_col(mapping, df, "category")
    reg_col = _resolve_col(mapping, df, "region")
    churn_col = _resolve_col(mapping, df, "churned")
    mkt_col = _resolve_col(mapping, df, "marketing_spend")
    deliv_col = _resolve_col(mapping, df, "delivery_cost")

    work = df.copy()
    if rev_col:
        work["_rev"] = pd.to_numeric(work[rev_col], errors="coerce").fillna(0.0)
    else:
        work["_rev"] = 0.0

    if cost_col:
        work["_cost"] = pd.to_numeric(work[cost_col], errors="coerce").fillna(0.0)
    else:
        work["_cost"] = 0.0

    if profit_col:
        work["_profit"] = pd.to_numeric(work[profit_col], errors="coerce").fillna(0.0)
    elif rev_col and cost_col:
        work["_profit"] = work["_rev"] - work["_cost"]
    else:
        work["_profit"] = 0.0

    if qty_col:
        work["_qty"] = pd.to_numeric(work[qty_col], errors="coerce").fillna(1.0)
    else:
        work["_qty"] = 1.0

    total_revenue = float(work["_rev"].sum())
    total_cost = float(work["_cost"].sum())
    total_profit = float(work["_profit"].sum())
    profit_margin_pct = round((total_profit / total_revenue * 100.0) if total_revenue else 0.0, 2)
    total_orders = int(len(work))
    total_units = float(work["_qty"].sum())
    avg_order_value = round((total_revenue / total_orders) if total_orders else 0.0, 2)
    loss_making_tx = int((work["_profit"] < 0).sum())

    total_customers = int(work[cust_col].nunique()) if cust_col else 0
    revenue_per_customer = round((total_revenue / total_customers) if total_customers else 0.0, 2)

    # Trends (monthly)
    monthly_trends: List[Dict[str, Any]] = []
    revenue_growth_mom_pct = 0.0
    if date_col and work[date_col].notna().any():
        ts_df = work[work[date_col].notna()].copy()
        ts_df["_month"] = ts_df[date_col].dt.to_period("M").astype(str)
        agg = (
            ts_df.groupby("_month", as_index=False)
            .agg(
                revenue=("_rev", "sum"),
                cost=("_cost", "sum"),
                profit=("_profit", "sum"),
                units=("_qty", "sum"),
                orders=("_rev", "count"),
            )
            .sort_values("_month")
        )
        for _, r in agg.iterrows():
            rev_v = float(r["revenue"])
            prof_v = float(r["profit"])
            monthly_trends.append(
                {
                    "period": str(r["_month"]),
                    "revenue": round(rev_v, 2),
                    "cost": round(float(r["cost"]), 2),
                    "profit": round(prof_v, 2),
                    "margin_pct": round((prof_v / rev_v * 100.0) if rev_v else 0.0, 2),
                    "units": int(round(float(r["units"]))),
                    "orders": int(r["orders"]),
                }
            )
        if len(monthly_trends) >= 2:
            prev_rev = monthly_trends[-2]["revenue"]
            curr_rev = monthly_trends[-1]["revenue"]
            if prev_rev > 0:
                revenue_growth_mom_pct = round((curr_rev - prev_rev) / prev_rev * 100.0, 2)

    # Product performance + recent vs prior quarter margin drift
    product_performance: List[Dict[str, Any]] = []
    if prod_col:
        grp_cols = [prod_col] + ([cat_col] if cat_col and cat_col != prod_col else [])
        prod_agg = (
            work.groupby(prod_col, as_index=False)
            .agg(
                revenue=("_rev", "sum"),
                cost=("_cost", "sum"),
                profit=("_profit", "sum"),
                units=("_qty", "sum"),
                orders=("_rev", "count"),
            )
            .sort_values("revenue", ascending=False)
        )
        cat_map = {}
        if cat_col and cat_col != prod_col:
            cat_map = work.groupby(prod_col)[cat_col].first().to_dict()

        # Recent vs earlier margin trend
        recent_margin_map: Dict[str, Optional[float]] = {}
        prior_margin_map: Dict[str, Optional[float]] = {}
        if date_col and work[date_col].notna().any():
            max_dt = work[date_col].max()
            cutoff_recent = max_dt - pd.Timedelta(days=90)
            cutoff_prior = max_dt - pd.Timedelta(days=180)
            recent_df = work[work[date_col] > cutoff_recent]
            prior_df = work[(work[date_col] <= cutoff_recent) & (work[date_col] > cutoff_prior)]
            for p_name, sub in recent_df.groupby(prod_col):
                r_s = float(sub["_rev"].sum())
                recent_margin_map[str(p_name)] = round(float(sub["_profit"].sum()) / r_s * 100.0, 2) if r_s else 0.0
            for p_name, sub in prior_df.groupby(prod_col):
                r_s = float(sub["_rev"].sum())
                prior_margin_map[str(p_name)] = round(float(sub["_profit"].sum()) / r_s * 100.0, 2) if r_s else 0.0

        for _, r in prod_agg.iterrows():
            p_name = str(r[prod_col])
            rev_v = float(r["revenue"])
            prof_v = float(r["profit"])
            margin_v = round((prof_v / rev_v * 100.0) if rev_v else 0.0, 2)
            rec_m = recent_margin_map.get(p_name)
            pri_m = prior_margin_map.get(p_name)
            margin_delta = round(rec_m - pri_m, 2) if (rec_m is not None and pri_m is not None) else 0.0
            product_performance.append(
                {
                    "product": p_name,
                    "category": str(cat_map.get(r[prod_col], "General")),
                    "revenue": round(rev_v, 2),
                    "cost": round(float(r["cost"]), 2),
                    "profit": round(prof_v, 2),
                    "margin_pct": margin_v,
                    "recent_margin_pct": rec_m if rec_m is not None else margin_v,
                    "margin_trend_pts": margin_delta,
                    "units": int(round(float(r["units"]))),
                    "orders": int(r["orders"]),
                    "unprofitability_risk": bool(margin_v < 5.0 or (rec_m is not None and rec_m < 2.0) or margin_delta < -4.0),
                }
            )

    # Regional performance
    regional_performance: List[Dict[str, Any]] = []
    if reg_col:
        reg_agg = (
            work.groupby(reg_col, as_index=False)
            .agg(
                revenue=("_rev", "sum"),
                cost=("_cost", "sum"),
                profit=("_profit", "sum"),
                orders=("_rev", "count"),
            )
            .sort_values("revenue", ascending=False)
        )
        cust_by_reg = work.groupby(reg_col)[cust_col].nunique().to_dict() if cust_col else {}
        for _, r in reg_agg.iterrows():
            reg_name = str(r[reg_col])
            rev_v = float(r["revenue"])
            prof_v = float(r["profit"])
            regional_performance.append(
                {
                    "region": reg_name,
                    "revenue": round(rev_v, 2),
                    "profit": round(prof_v, 2),
                    "margin_pct": round((prof_v / rev_v * 100.0) if rev_v else 0.0, 2),
                    "revenue_share_pct": round((rev_v / total_revenue * 100.0) if total_revenue else 0.0, 2),
                    "orders": int(r["orders"]),
                    "customers": int(cust_by_reg.get(r[reg_col], 0)),
                }
            )

    # Customer analysis & retention cohorts
    customer_summary: Dict[str, Any] = {
        "total_customers": total_customers,
        "repeat_customer_rate_pct": 0.0,
        "churn_rate_pct": None,
        "retention_rate_pct": None,
        "top_20_pct_revenue_share": 0.0,
        "top_customers": [],
        "cohorts": [],
    }
    if cust_col:
        cust_agg = (
            work.groupby(cust_col, as_index=False)
            .agg(
                revenue=("_rev", "sum"),
                profit=("_profit", "sum"),
                orders=("_rev", "count"),
            )
            .sort_values("revenue", ascending=False)
        )
        repeat_count = int((cust_agg["orders"] > 1).sum())
        customer_summary["repeat_customer_rate_pct"] = round(
            (repeat_count / total_customers * 100.0) if total_customers else 0.0, 2
        )
        top_n_20 = max(1, int(np.ceil(len(cust_agg) * 0.2)))
        top_20_rev = float(cust_agg.head(top_n_20)["revenue"].sum())
        customer_summary["top_20_pct_revenue_share"] = round(
            (top_20_rev / total_revenue * 100.0) if total_revenue else 0.0, 2
        )

        if churn_col:
            cust_churn = work.groupby(cust_col)[churn_col].max()
            churn_rate = float(pd.to_numeric(cust_churn, errors="coerce").fillna(0).mean() * 100.0)
            customer_summary["churn_rate_pct"] = round(churn_rate, 2)
            customer_summary["retention_rate_pct"] = round(100.0 - churn_rate, 2)

        customer_summary["top_customers"] = [
            {
                "customer_id": str(r[cust_col]),
                "revenue": round(float(r["revenue"]), 2),
                "profit": round(float(r["profit"]), 2),
                "orders": int(r["orders"]),
            }
            for _, r in cust_agg.head(10).iterrows()
        ]

        # Quarterly cohort retention
        if date_col and work[date_col].notna().any():
            c_df = work[work[date_col].notna()][[cust_col, date_col]].copy()
            c_df["order_q"] = c_df[date_col].dt.to_period("Q")
            first_q = c_df.groupby(cust_col)["order_q"].min().rename("cohort_q")
            c_df = c_df.join(first_q, on=cust_col)
            c_df["q_offset"] = (c_df["order_q"] - c_df["cohort_q"]).apply(lambda x: x.n)
            cohort_counts = c_df.groupby(["cohort_q", "q_offset"])[cust_col].nunique().unstack(fill_value=0)
            cohorts_list = []
            for cohort_label, row in cohort_counts.sort_index().tail(8).iterrows():
                base = int(row.get(0, 0))
                if base == 0:
                    continue
                periods = {}
                for offset in sorted(cohort_counts.columns):
                    if 0 <= int(offset) <= 5:
                        periods[f"Q+{int(offset)}"] = round(float(row.get(offset, 0)) / base * 100.0, 1)
                cohorts_list.append(
                    {
                        "cohort": str(cohort_label),
                        "customers": base,
                        "retention": periods,
                    }
                )
            customer_summary["cohorts"] = cohorts_list

    # Built-in + Custom KPIs
    kpis: List[Dict[str, Any]] = [
        {
            "id": "builtin_revenue",
            "name": "Total Revenue",
            "value": round(total_revenue, 2),
            "unit": "$",
            "status": "healthy" if total_revenue > 0 else "warning",
            "is_custom": False,
        },
        {
            "id": "builtin_profit",
            "name": "Total Profit",
            "value": round(total_profit, 2),
            "unit": "$",
            "status": "healthy" if total_profit > 0 else "critical",
            "is_custom": False,
        },
        {
            "id": "builtin_margin",
            "name": "Profit Margin",
            "value": profit_margin_pct,
            "unit": "%",
            "status": _kpi_status(profit_margin_pct, target=20.0, warning=12.0, critical=5.0),
            "is_custom": False,
        },
        {
            "id": "builtin_aov",
            "name": "Average Order Value",
            "value": avg_order_value,
            "unit": "$",
            "status": "healthy",
            "is_custom": False,
        },
    ]

    if customer_summary["churn_rate_pct"] is not None:
        kpis.append(
            {
                "id": "builtin_churn",
                "name": "Customer Churn Rate",
                "value": customer_summary["churn_rate_pct"],
                "unit": "%",
                "status": _kpi_status(
                    customer_summary["churn_rate_pct"],
                    target=10.0,
                    warning=18.0,
                    critical=28.0,
                    direction="lower_is_better",
                ),
                "is_custom": False,
            }
        )

    for ck in (custom_kpis or []):
        try:
            val = evaluate_kpi_formula(df, ck.formula)
            kpis.append(
                {
                    "id": f"custom_{ck.id}",
                    "db_id": ck.id,
                    "name": ck.name,
                    "description": ck.description,
                    "formula": ck.formula,
                    "value": round(val, 2),
                    "unit": ck.unit,
                    "target_value": ck.target_value,
                    "status": _kpi_status(
                        val,
                        ck.target_value,
                        ck.warning_threshold,
                        ck.critical_threshold,
                        ck.direction,
                    ),
                    "is_custom": True,
                }
            )
        except HTTPException:
            continue

    marketing_total = float(pd.to_numeric(work[mkt_col], errors="coerce").fillna(0).sum()) if mkt_col else 0.0
    delivery_total = float(pd.to_numeric(work[deliv_col], errors="coerce").fillna(0).sum()) if deliv_col else 0.0

    return {
        "dataset_id": dataset.id,
        "dataset_name": dataset.name,
        "fact_label": "OBSERVED_HISTORICAL_DATA",
        "summary": {
            "total_revenue": round(total_revenue, 2),
            "total_cost": round(total_cost, 2),
            "total_profit": round(total_profit, 2),
            "profit_margin_pct": profit_margin_pct,
            "total_orders": total_orders,
            "total_units": int(round(total_units)),
            "avg_order_value": avg_order_value,
            "revenue_growth_mom_pct": revenue_growth_mom_pct,
            "total_customers": total_customers,
            "revenue_per_customer": revenue_per_customer,
            "loss_making_transactions": loss_making_tx,
            "marketing_spend_total": round(marketing_total, 2),
            "delivery_cost_total": round(delivery_total, 2),
        },
        "kpis": kpis,
        "monthly_trends": monthly_trends,
        "product_performance": product_performance,
        "regional_performance": regional_performance,
        "customer_analysis": customer_summary,
    }
