# AI Demand Forecasting Pipeline

```mermaid
flowchart LR
    DATA["Fulfilled Reservations & Movements"] --> CLEAN["Validate & Aggregate Daily/Warehouse"]
    CLEAN --> SPLIT["Chronological Train/Test Split"]
    SPLIT --> MODELS["Baselines: Avg / Moving Avg / Exp Smoothing / Holt-Winters"]
    MODELS --> EVAL["Backtest Metrics: MAE, RMSE, WAPE"]
    EVAL --> SELECT["Select Lowest-Error Model (or Fallback)"]
    SELECT --> FCST["Generate 7 / 30 / 60 / 90-Day Forecasts"]
    FCST --> STORE["Persist forecast_model_runs & demand_forecasts"]
    STORE --> REORDER["Smart Reorder Engine (ROP + Safety Stock)"]
```
