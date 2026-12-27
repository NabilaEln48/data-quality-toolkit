"""Anomaly detection on numeric columns: z-score and IQR methods."""
import statistics

from .inference import columns_of
from .profiling import _is_number


def _numeric_series(rows, column):
    return [
        (idx, float(row[column]))
        for idx, row in enumerate(rows)
        if _is_number(row.get(column))
    ]


def zscore_anomalies(rows, column, threshold: float = 3.0) -> list[dict]:
    series = _numeric_series(rows, column)
    if len(series) < 3:
        return []
    values = [v for _, v in series]
    mean = statistics.fmean(values)
    stddev = statistics.pstdev(values)
    if stddev == 0:
        return []
    found = []
    for idx, value in series:
        z = (value - mean) / stddev
        if abs(z) >= threshold:
            found.append({
                "column": column, "row_index": idx, "value": value,
                "method": "zscore", "score": round(z, 6),
                "mean": round(mean, 6), "stddev": round(stddev, 6),
            })
    return found


def iqr_anomalies(rows, column, k: float = 1.5) -> list[dict]:
    series = _numeric_series(rows, column)
    if len(series) < 4:
        return []
    values = sorted(v for _, v in series)
    q1, _median, q3 = statistics.quantiles(values, n=4, method="inclusive")
    iqr = q3 - q1
    lower, upper = q1 - k * iqr, q3 + k * iqr
    return [
        {
            "column": column, "row_index": idx, "value": value,
            "method": "iqr", "lower_bound": round(lower, 6),
            "upper_bound": round(upper, 6), "q1": round(q1, 6), "q3": round(q3, 6),
        }
        for idx, value in series
        if value < lower or value > upper
    ]


def detect_anomalies(rows, method: str = "zscore", threshold: float = 3.0,
                     column: str | None = None) -> dict:
    if method not in ("zscore", "iqr"):
        raise ValueError(f"unknown anomaly method: {method}")
    columns = [column] if column else columns_of(rows)
    anomalies: list[dict] = []
    for col in columns:
        if method == "zscore":
            anomalies.extend(zscore_anomalies(rows, col, threshold=threshold))
        else:
            anomalies.extend(iqr_anomalies(rows, col, k=threshold if threshold != 3.0 else 1.5))
    return {
        "method": method,
        "threshold": threshold,
        "row_count": len(rows),
        "anomaly_count": len(anomalies),
        "anomalies": anomalies,
    }
