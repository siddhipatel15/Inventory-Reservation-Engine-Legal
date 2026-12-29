"""Statistical demand forecasting pipeline with chronological backtesting.

Always distinguishes actual historical consumption from requests and falls back cleanly
when historical data is insufficient. Zero fabricated accuracy metrics.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Any

HORIZONS: tuple[int, ...] = (7, 30, 60, 90)
MIN_POINTS_FOR_BACKTEST = 14
MIN_POINTS_FOR_SEASONAL = 28


@dataclass(frozen=True)
class ForecastMetrics:
    mae: float
    rmse: float
    wape: float


@dataclass(frozen=True)
class ForecastResult:
    model_name: str
    model_version: str
    data_points: int
    is_insufficient_data: bool
    metrics: ForecastMetrics | None
    horizons: dict[int, dict[str, float]]
    comparison: dict[str, dict[str, float]]


def compute_metrics(actual: list[float], predicted: list[float]) -> ForecastMetrics:
    """Calculate MAE, RMSE, and WAPE (robust when individual actuals are zero)."""
    if not actual or len(actual) != len(predicted):
        raise ValueError("actual and predicted must be non-empty and equal length")
    n = len(actual)
    abs_errors = [abs(a - p) for a, p in zip(actual, predicted, strict=True)]
    sq_errors = [(a - p) ** 2 for a, p in zip(actual, predicted, strict=True)]
    mae = sum(abs_errors) / n
    rmse = math.sqrt(sum(sq_errors) / n)
    total_actual = sum(abs(a) for a in actual)
    wape = (sum(abs_errors) / total_actual) * 100.0 if total_actual > 0 else 0.0
    return ForecastMetrics(mae=round(mae, 4), rmse=round(rmse, 4), wape=round(wape, 4))


def _historical_average(series: list[float], horizon: int) -> list[float]:
    avg = sum(series) / len(series) if series else 0.0
    return [max(0.0, avg)] * horizon


def _moving_average(series: list[float], horizon: int, window: int = 7) -> list[float]:
    tail = series[-min(window, len(series)) :]
    avg = sum(tail) / len(tail) if tail else 0.0
    return [max(0.0, avg)] * horizon


def _exponential_smoothing(series: list[float], horizon: int, alpha: float = 0.3) -> list[float]:
    if not series:
        return [0.0] * horizon
    level = series[0]
    for val in series[1:]:
        level = alpha * val + (1.0 - alpha) * level
    return [max(0.0, level)] * horizon


def _holt_winters_optional(series: list[float], horizon: int) -> list[float] | None:
    """Run statsmodels ExponentialSmoothing when installed and enough seasonal data exists."""
    if len(series) < MIN_POINTS_FOR_SEASONAL:
        return None
    try:
        from statsmodels.tsa.holtwinters import ExponentialSmoothing  # type: ignore[import-untyped]

        model = ExponentialSmoothing(series, trend="add", seasonal="add", seasonal_periods=7)
        fit = model.fit(optimized=True)
        return [max(0.0, float(v)) for v in fit.forecast(horizon)]
    except Exception:
        return None


def _build_horizon_summary(daily_preds: list[float], residual_std: float) -> dict[str, float]:
    total = sum(daily_preds)
    margin = 1.645 * residual_std * math.sqrt(len(daily_preds))
    return {
        "predicted_demand": round(total, 2),
        "lower_bound": round(max(0.0, total - margin), 2),
        "upper_bound": round(total + margin, 2),
    }


def run_forecast_pipeline(daily_series: list[float]) -> ForecastResult:
    """Chronologically evaluate baseline models and produce 7/30/60/90-day forecasts."""
    cleaned = [max(0.0, float(v)) for v in daily_series]
    n = len(cleaned)

    if n < MIN_POINTS_FOR_BACKTEST:
        avg = sum(cleaned) / n if n > 0 else 0.0
        horizons = {
            h: {
                "predicted_demand": round(avg * h, 2),
                "lower_bound": round(max(0.0, avg * h * 0.7), 2),
                "upper_bound": round(avg * h * 1.3, 2),
            }
            for h in HORIZONS
        }
        return ForecastResult(
            model_name="historical_average_fallback",
            model_version="v3.0",
            data_points=n,
            is_insufficient_data=True,
            metrics=None,
            horizons=horizons,
            comparison={},
        )

    # Chronological 80/20 split (never random split for time series).
    split_idx = max(7, int(n * 0.8))
    train = cleaned[:split_idx]
    test = cleaned[split_idx:]
    test_len = len(test)

    candidates: dict[str, Any] = {
        "historical_average": _historical_average,
        "moving_average_7d": _moving_average,
        "exponential_smoothing": _exponential_smoothing,
    }
    if _holt_winters_optional(train, test_len) is not None:
        candidates["holt_winters_weekly"] = _holt_winters_optional

    comparison: dict[str, dict[str, float]] = {}
    best_name = "historical_average"
    best_metrics: ForecastMetrics | None = None

    for name, fn in candidates.items():
        preds = fn(train, test_len)
        if preds is None:
            continue
        metrics = compute_metrics(test, preds)
        comparison[name] = {
            "mae": metrics.mae,
            "rmse": metrics.rmse,
            "wape": metrics.wape,
        }
        if best_metrics is None or metrics.mae < best_metrics.mae:
            best_metrics = metrics
            best_name = name

    chosen_fn = candidates[best_name]
    max_h = max(HORIZONS)
    full_preds = chosen_fn(cleaned, max_h) or _historical_average(cleaned, max_h)
    residual_std = best_metrics.rmse if best_metrics else 0.0
    horizons = {h: _build_horizon_summary(full_preds[:h], residual_std) for h in HORIZONS}

    return ForecastResult(
        model_name=best_name,
        model_version="v3.0",
        data_points=n,
        is_insufficient_data=False,
        metrics=best_metrics,
        horizons=horizons,
        comparison=comparison,
    )
