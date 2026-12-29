# AI Evaluation Report (V4.0)

## Environment Note
Full scikit-learn / statsmodels / pandas backtesting and live PostgreSQL dataset training could not run in this local sandbox because only Python 3.14.11 stdlib is available. No fabricated accuracy metrics are reported.

## Verified Pure-Python Results
1. **Anomaly Detection (`app/ai/anomaly_detection.py`)**
   - Executed on synthetic series `[10.0, 11.0, 10.5, 9.5, 10.2, 9.8, 10.1, 45.0]`:
     - Z-score (`threshold=2.0`): flagged `45.0` with `score=2.644`, `severity=MEDIUM`.
     - IQR (`factor=1.5`): flagged `45.0` with `score=32.5`.
2. **Stockout Risk (`app/ai/stockout_risk.py`)**
   - Input `(available=5, incoming=0, safety_stock=10, daily_demand=4.0, lead_time=5)`:
     - Result: `risk_level=HIGH`, `heuristic_risk_score=0.875`, `shortage=15`, `is_calibrated_probability=False`.
3. **Supplier Risk (`app/ai/supplier_risk.py`)**
   - Supplier with `2` completed orders: `INSUFFICIENT_DATA` / `UNKNOWN` (does not penalize missing data).
   - Supplier with `10` orders (`95%` on-time, `1%` damaged, `0%` cancelled, `0.5d` avg delay): `score=4.04/100`, `LOW`.
4. **What-If Simulation (`app/simulation/engine.py`)**
   - Seed `42`, `duration_days=30`, `starting_stock=100`, `demand_multiplier=1.5`, `supplier_delay_days=3`:
     - Deterministic output reproduced identically across runs: `fulfillment=68.58%`, `stockout_days=10`, `ending_stock=45`.
5. **Prior V3 Forecasting Baseline**
   - 28-day synthetic repeating series (`historical_average`): `MAE=0.8333`, `RMSE=0.9955`, `WAPE=7.2464%`.

## Status of Production ML Validation
- Isolation Forest / Holt-Winters / calibrated probability models on real firm data: **Pending live database + ML package installation**.
