# Model Evaluation Report (V3.0)

## Metrics Used
- **MAE** (Mean Absolute Error)
- **RMSE** (Root Mean Squared Error)
- **WAPE** (Weighted Absolute Percentage Error — safe when individual actual days equal `0`)

## Evaluation Execution Status
No real corporate law firm production consumption history exists in this repository, and `pandas`/`statsmodels`/`pytest` are not installed in this sandbox environment.

### Actual Executed Synthetic Backtest (Python 3.14.11, stdlib baselines)
Executed directly on a deterministic 28-day synthetic repeating series (`[10, 12, 11, 13, 10, 11, 12] * 4`) using chronological 80/20 split:
- Selected model: `historical_average`
- `MAE`: `0.8333`
- `RMSE`: `0.9955`
- `WAPE`: `7.2464%`
- Insufficient-data test (`[5.0, 6.0, 4.0]`): `is_insufficient_data = True`, `model_name = historical_average_fallback`, horizons `{7, 30, 60, 90}` returned cleanly.

These are **synthetic verification results**, not production corporate law firm accuracy claims.
