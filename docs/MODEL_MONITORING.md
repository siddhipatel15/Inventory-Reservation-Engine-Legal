# Model & Intelligence Monitoring (V4.0)

## What to Monitor in Production
- **Forecast Error Drift:** Track rolling `MAE`, `RMSE`, and `WAPE` per warehouse/category as actual fulfilled consumption arrives.
- **Anomaly Review Rate:** Monitor `FALSE_POSITIVE` / `DISMISSED` ratio in `inventory_anomalies` to tune Z-score and IQR thresholds.
- **Supplier Data Completeness:** Track proportion of suppliers in `INSUFFICIENT_DATA` state vs. `ASSESSED`.
- **Simulation Latency & Concurrency:** Bound concurrent jobs via `SIMULATION_MAX_CONCURRENT_JOBS` and monitor Celery queue depth.
- **External AI Circuit Breaker:** Track `CircuitBreaker` state transitions (`CLOSED`/`OPEN`/`HALF_OPEN`) and timeout rate for Gemini API calls.

## Recommended Cadence
- Weekly anomaly threshold review.
- Monthly forecasting backtest comparison against simple moving/historical average baselines.
- Quarterly review of supplier risk scoring weights.
