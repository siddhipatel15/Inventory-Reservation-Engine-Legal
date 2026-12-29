"""Explainable statistical inventory anomaly detection (advisory only)."""

from __future__ import annotations

import math
from dataclasses import dataclass

ALLOWED_ANOMALY_TRANSITIONS: dict[str, frozenset[str]] = {
    "DETECTED": frozenset({"UNDER_REVIEW", "DISMISSED", "FALSE_POSITIVE"}),
    "UNDER_REVIEW": frozenset({"CONFIRMED", "DISMISSED", "FALSE_POSITIVE"}),
    "CONFIRMED": frozenset({"RESOLVED"}),
    "RESOLVED": frozenset(),
    "DISMISSED": frozenset(),
    "FALSE_POSITIVE": frozenset(),
}


@dataclass(frozen=True)
class AnomalyFinding:
    index: int
    value: float
    method: str
    score: float
    severity: str
    explanation: str


def _severity_from_z(z_abs: float) -> str:
    if z_abs >= 4.0:
        return "CRITICAL"
    if z_abs >= 3.0:
        return "HIGH"
    if z_abs >= 2.5:
        return "MEDIUM"
    return "LOW"


def detect_anomalies_zscore(values: list[float], *, threshold: float = 2.5) -> list[AnomalyFinding]:
    """Detect outliers using interpretable Z-score thresholds."""
    if len(values) < 4:
        return []
    mean = sum(values) / len(values)
    variance = sum((v - mean) ** 2 for v in values) / len(values)
    std = math.sqrt(variance)
    if std == 0:
        return []

    findings: list[AnomalyFinding] = []
    for idx, val in enumerate(values):
        z = (val - mean) / std
        if abs(z) >= threshold:
            findings.append(
                AnomalyFinding(
                    index=idx,
                    value=val,
                    method="z_score",
                    score=round(abs(z), 4),
                    severity=_severity_from_z(abs(z)),
                    explanation=(
                        f"Observed value {val:.2f} deviates by {abs(z):.2f} standard deviations "
                        f"from mean {mean:.2f} (std={std:.2f}). Requires human review."
                    ),
                )
            )
    return findings


def detect_anomalies_iqr(values: list[float], *, factor: float = 1.5) -> list[AnomalyFinding]:
    """Detect outliers using robust Interquartile Range (IQR) fences."""
    if len(values) < 4:
        return []
    ordered = sorted(values)
    n = len(ordered)
    q1 = ordered[n // 4]
    q3 = ordered[(3 * n) // 4]
    iqr = q3 - q1
    if iqr == 0:
        return []
    lower = q1 - factor * iqr
    upper = q3 + factor * iqr

    findings: list[AnomalyFinding] = []
    for idx, val in enumerate(values):
        if val < lower or val > upper:
            dist = max(lower - val, val - upper) / iqr
            sev = "HIGH" if dist >= 2.5 else "MEDIUM"
            findings.append(
                AnomalyFinding(
                    index=idx,
                    value=val,
                    method="iqr",
                    score=round(dist, 4),
                    severity=sev,
                    explanation=(
                        f"Observed value {val:.2f} lies outside IQR fence [{lower:.2f}, {upper:.2f}] "
                        f"(Q1={q1:.2f}, Q3={q3:.2f})."
                    ),
                )
            )
    return findings
