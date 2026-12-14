# ML Methodology, Reproducibility & Documented Model Limitations

## 1. Leakage Prevention & Validation Strategy
- **Revenue Forecasting (`revenue_forecast`)**: Uses a strict chronological holdout split (final 20% of periods held out; zero random shuffling) plus expanding-window walk-forward validation. Compares Statsmodels Holt-Winters Exponential Smoothing vs. Scikit-learn Ridge Seasonal Trend (`StandardScaler` inside `Pipeline`).
- **Customer Churn Prediction (`churn_prediction`)**: Uses stratified 75/25 train/test split and training-only Stratified K-Fold CV. Target columns and post-outcome identifiers are explicitly excluded from predictors. When an explicit `churned` column is absent, SENTINEL derives a leakage-free temporal observation/outcome window (first 75% features predicting inactivity in final 25%). Compares Balanced Logistic Regression vs. XGBoost Classifier.
- **Customer Segmentation (`customer_segmentation`)**: Evaluates K-Means across `k=2..6` on standardized RFM + margin features using Silhouette Score optimization.
- **Product Demand Forecasting (`demand_forecast`)**: Uses a chronological panel split with strictly past lag features (`t-1` and `t-3` rolling averages). Compares Ridge Panel Demand vs. XGBoost Panel Regressor.
- **Anomaly Detection (`anomaly_detection`)**: Combines multivariate `RobustScaler` + `IsolationForest` with a strictly lagged (`t-1` and earlier) 14-day rolling Z-score detector.

## 2. Documented Limitations
1. **Structural Breaks**: Time-series models extrapolate historical trend and seasonality; sudden macroeconomic shocks, supply chain halts, or competitor disruptions outside historical patterns are not captured.
2. **Unobserved Churn Signals**: Transactional and support-ticket churn predictors cannot observe off-platform signals (e.g., executive turnover or private competitor negotiations).
3. **Constant Elasticity Assumption**: The What-If Simulator uses constant-elasticity demand curves (`(1 + dP/100)^elasticity`). Extreme price changes (>30%) may behave non-linearly in real markets.
4. **Minimum Data Thresholds**: Datasets with fewer than 6 time periods (for forecasting) or fewer than 20 customers with both classes (for churn) will return explicit 400 validation errors rather than fitting unreliable models.
