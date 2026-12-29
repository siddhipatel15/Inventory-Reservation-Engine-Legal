# AI Demand Forecasting Guide (V3.0)

## 1. Objective & Data Sources
Forecast future demand over **7, 30, 60, and 90-day** horizons using **actual fulfilled/confirmed consumption** (`reservations.status IN ('CONFIRMED','FULFILLED')`), never raw unfulfilled requests.

## 2. Candidate Models
1. `historical_average` — Global daily mean baseline.
2. `moving_average_7d` — Trailing 7-day average.
3. `exponential_smoothing` — Simple exponential smoothing (`alpha = 0.3`).
4. `holt_winters_weekly` — Additive trend + 7-day seasonality via `statsmodels` when `>= 28` observations exist and `statsmodels` is installed.
5. `historical_average_fallback` — Explicitly flagged fallback (`is_insufficient_data = true`) when fewer than 14 daily data points exist.

## 3. Pipeline
Chronological 80/20 split (never random shuffling) → fit candidate baselines → compute `MAE`, `RMSE`, `WAPE` on the held-out tail → select lowest-`MAE` model → generate 7/30/60/90-day predictions with interval bounds (`±1.645 * RMSE * sqrt(h)`) → persist `forecast_model_runs` and `demand_forecasts`.

## 4. Limitations
- Forecasts are advisory planning inputs, never guaranteed outcomes.
- Stockout censoring is not yet imputed automatically; zero-stock periods may understate latent demand.
