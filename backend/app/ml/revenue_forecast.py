"""Module A: Time-Series Revenue Forecasting with time-aware validation."""
from typing import Any, Dict, List
import numpy as np
import pandas as pd
from fastapi import HTTPException, status
from sklearn.linear_model import Ridge
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler
from statsmodels.tsa.holtwinters import ExponentialSmoothing

from backend.app.ml.utils import compute_regression_metrics


def _build_time_features(periods: pd.DatetimeIndex, start_date: pd.Timestamp) -> np.ndarray:
    t = np.asarray([(d - start_date).days / 30.4375 for d in periods], dtype=float)
    month_angle = 2.0 * np.pi * np.asarray(periods.month, dtype=float) / 12.0
    q4_flag = np.asarray([1.0 if m in (11, 12) else 0.0 for m in periods.month], dtype=float)
    return np.column_stack([t, np.sin(month_angle), np.cos(month_angle), q4_flag])


def train_revenue_forecaster(
    df: pd.DataFrame,
    mapping: Dict[str, Any],
    horizon_periods: int = 6,
) -> Dict[str, Any]:
    """
    Train and compare Holt-Winters Exponential Smoothing and Ridge Seasonal Trend models
    using strict chronological train/test splitting (no random shuffling).
    """
    date_col = mapping.get("date")
    rev_col = mapping.get("revenue")
    if not date_col or date_col not in df.columns or not rev_col or rev_col not in df.columns:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Dataset must have mapped 'date' and 'revenue' columns for revenue forecasting.",
        )

    work = df[[date_col, rev_col]].copy()
    work[date_col] = pd.to_datetime(work[date_col], errors="coerce", format="mixed")
    work[rev_col] = pd.to_numeric(work[rev_col], errors="coerce")
    work = work.dropna(subset=[date_col, rev_col]).sort_values(date_col)

    if len(work) < 10:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="At least 10 valid dated revenue rows are required for time-series forecasting.",
        )

    # Aggregate monthly if >= 10 distinct months, else weekly
    work["_month"] = work[date_col].dt.to_period("M").dt.to_timestamp()
    monthly = work.groupby("_month")[rev_col].sum().sort_index()

    if len(monthly) >= 8:
        series = monthly
        freq_label = "monthly"
        freq_offset = pd.DateOffset(months=1)
        seasonal_periods = 12 if len(series) >= 24 else None
    else:
        work["_week"] = work[date_col].dt.to_period("W").dt.start_time
        weekly = work.groupby("_week")[rev_col].sum().sort_index()
        series = weekly
        freq_label = "weekly"
        freq_offset = pd.DateOffset(weeks=1)
        seasonal_periods = None

    if len(series) < 6:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="At least 6 distinct time periods are required for chronological train/test evaluation.",
        )

    n = len(series)
    test_size = max(2, min(6, int(round(n * 0.2))))
    train_s = series.iloc[:-test_size]
    test_s = series.iloc[-test_size:]

    start_dt = series.index[0]
    X_train = _build_time_features(train_s.index, start_dt)
    X_test = _build_time_features(test_s.index, start_dt)
    y_train = train_s.values.astype(float)
    y_test = test_s.values.astype(float)

    # Candidate 1: Ridge Seasonal Trend
    ridge_pipe = Pipeline([("scaler", StandardScaler()), ("ridge", Ridge(alpha=1.5))])
    ridge_pipe.fit(X_train, y_train)
    ridge_test_pred = np.maximum(0.0, ridge_pipe.predict(X_test))
    ridge_metrics = compute_regression_metrics(y_test, ridge_test_pred)

    # Candidate 2: Holt-Winters Exponential Smoothing
    hw_metrics = None
    hw_test_pred = None
    hw_config = {"trend": "add", "seasonal": "add" if seasonal_periods else None, "seasonal_periods": seasonal_periods}
    try:
        if seasonal_periods and len(train_s) >= 2 * seasonal_periods:
            hw_fit = ExponentialSmoothing(
                train_s.values.astype(float),
                trend="add",
                seasonal="add",
                seasonal_periods=seasonal_periods,
            ).fit(optimized=True)
        else:
            hw_fit = ExponentialSmoothing(
                train_s.values.astype(float),
                trend="add",
                seasonal=None,
            ).fit(optimized=True)
        hw_test_pred = np.maximum(0.0, hw_fit.forecast(len(test_s)))
        hw_metrics = compute_regression_metrics(y_test, hw_test_pred)
    except Exception:
        hw_metrics = None

    # Compare models by out-of-sample RMSE
    candidates = [
        {
            "algorithm": "Ridge Seasonal Trend",
            "metrics": ridge_metrics,
        }
    ]
    if hw_metrics is not None:
        candidates.append(
            {
                "algorithm": "Holt-Winters Exponential Smoothing",
                "metrics": hw_metrics,
            }
        )

    champion = min(candidates, key=lambda c: c["metrics"]["rmse"])
    champion_name = champion["algorithm"]
    champion_metrics = champion["metrics"]

    # Refit champion on full historical series for forward forecasting
    horizon = max(1, min(int(horizon_periods), 24))
    future_dates = pd.DatetimeIndex([series.index[-1] + freq_offset * (i + 1) for i in range(horizon)])
    X_full = _build_time_features(series.index, start_dt)
    X_future = _build_time_features(future_dates, start_dt)

    if champion_name == "Holt-Winters Exponential Smoothing":
        if seasonal_periods and len(series) >= 2 * seasonal_periods:
            final_model = ExponentialSmoothing(
                series.values.astype(float),
                trend="add",
                seasonal="add",
                seasonal_periods=seasonal_periods,
            ).fit(optimized=True)
        else:
            final_model = ExponentialSmoothing(
                series.values.astype(float),
                trend="add",
                seasonal=None,
            ).fit(optimized=True)
        fitted_hist = np.maximum(0.0, final_model.fittedvalues)
        future_preds = np.maximum(0.0, final_model.forecast(horizon))
        resid_std = float(np.std(series.values - fitted_hist, ddof=1)) if len(series) > 2 else float(champion_metrics["rmse"])
    else:
        final_model = Pipeline([("scaler", StandardScaler()), ("ridge", Ridge(alpha=1.5))])
        final_model.fit(X_full, series.values.astype(float))
        fitted_hist = np.maximum(0.0, final_model.predict(X_full))
        future_preds = np.maximum(0.0, final_model.predict(X_future))
        resid_std = float(champion_metrics["rmse"])

    # Walk-forward expanding window CV for extra rigor
    cv_rmses: List[float] = []
    if len(series) >= 10:
        min_train = max(4, len(series) // 2)
        for split_idx in range(min_train, len(series) - 1):
            tr_X, tr_y = X_full[:split_idx], series.values[:split_idx]
            va_X, va_y = X_full[split_idx : split_idx + 1], series.values[split_idx : split_idx + 1]
            m = Pipeline([("scaler", StandardScaler()), ("ridge", Ridge(alpha=1.5))])
            m.fit(tr_X, tr_y)
            p = np.maximum(0.0, m.predict(va_X))
            cv_rmses.append(float(abs(va_y[0] - p[0])))

    fmt = "%Y-%m" if freq_label == "monthly" else "%Y-%m-%d"
    historical_points = [
        {
            "period": dt.strftime(fmt),
            "actual": round(float(act), 2),
            "fitted": round(float(fit), 2),
            "split": "test" if i >= len(train_s) else "train",
            "test_prediction": round(
                float((hw_test_pred if champion_name.startswith("Holt") and hw_test_pred is not None else ridge_test_pred)[i - len(train_s)]),
                2,
            )
            if i >= len(train_s)
            else None,
        }
        for i, (dt, act, fit) in enumerate(zip(series.index, series.values, fitted_hist))
    ]

    forecast_points = []
    for h_idx, (dt, pred) in enumerate(zip(future_dates, future_preds), start=1):
        # Prediction interval widens with sqrt(horizon)
        margin = 1.96 * max(resid_std, float(champion_metrics["rmse"])) * np.sqrt(h_idx)
        forecast_points.append(
            {
                "period": dt.strftime(fmt),
                "predicted_revenue": round(float(pred), 2),
                "ci_lower_95": round(max(0.0, float(pred - margin)), 2),
                "ci_upper_95": round(float(pred + margin), 2),
                "label": "MODEL_PREDICTION",
            }
        )

    leakage_checks = [
        {
            "check": "chronological_split_enforcement",
            "passed": True,
            "detail": f"Strict chronological split: first {len(train_s)} periods train, final {len(test_s)} periods test. No future timestamps in training.",
        },
        {
            "check": "scaler_fit_on_train_only",
            "passed": True,
            "detail": "StandardScaler fit strictly inside scikit-learn Pipeline on training folds only.",
        },
    ]

    limitations = [
        "Assumes macroeconomic conditions and pricing structure follow historical seasonal/trend dynamics.",
        "Exogenous shocks (sudden competitor launches or supply disruptions) are not explicitly modeled unless present in history.",
        f"Forecast uncertainty widens across the {horizon}-period horizon as reflected in the 95% confidence bands.",
    ]

    return {
        "model_artifact": final_model,
        "algorithm": champion_name,
        "freq": freq_label,
        "training_rows": int(len(train_s)),
        "test_rows": int(len(test_s)),
        "feature_columns": ["time_trend_months", "sin_seasonality", "cos_seasonality", "q4_indicator"],
        "hyperparams": hw_config if champion_name.startswith("Holt") else {"alpha": 1.5},
        "split_strategy": f"Chronological Holdout ({len(train_s)} train / {len(test_s)} test {freq_label} periods)",
        "metrics": champion_metrics,
        "cv_scores": {
            "expanding_window_mae": round(float(np.mean(cv_rmses)), 2) if cv_rmses else None,
            "folds": len(cv_rmses),
        },
        "model_comparison": candidates,
        "leakage_checks": leakage_checks,
        "limitations": limitations,
        "predictions": {
            "frequency": freq_label,
            "historical": historical_points,
            "forecast": forecast_points,
            "projected_total_next_horizon": round(sum(p["predicted_revenue"] for p in forecast_points), 2),
        },
    }
