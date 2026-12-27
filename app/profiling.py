"""Column profiling with stdlib statistics only."""
import statistics
from collections import Counter

from .inference import columns_of, infer_column_type


def _is_number(value) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def histogram(values: list[float], bins: int = 5) -> list[dict]:
    if not values or bins < 1:
        return []
    lo, hi = min(values), max(values)
    if lo == hi:
        return [{"lower": lo, "upper": hi, "count": len(values)}]
    width = (hi - lo) / bins
    buckets = [
        {"lower": round(lo + i * width, 6), "upper": round(lo + (i + 1) * width, 6), "count": 0}
        for i in range(bins)
    ]
    for value in values:
        idx = int((value - lo) / width)
        if idx >= bins:
            idx = bins - 1
        buckets[idx]["count"] += 1
    return buckets


def profile_column(rows: list[dict], column: str, top_n: int = 5, bins: int = 5) -> dict:
    values = [row.get(column) for row in rows]
    non_null = [v for v in values if v is not None and v != ""]
    null_count = len(values) - len(non_null)
    numeric = [float(v) for v in non_null if _is_number(v)]
    counter = Counter(str(v) for v in non_null)
    profile = {
        "column": column,
        "type": infer_column_type(non_null),
        "row_count": len(rows),
        "null_count": null_count,
        "null_pct": round(100.0 * null_count / len(rows), 4) if rows else 0.0,
        "distinct_count": len({str(v) for v in non_null}),
        "top_values": [
            {"value": value, "count": count}
            for value, count in counter.most_common(top_n)
        ],
        "numeric": None,
        "histogram": [],
    }
    if numeric:
        profile["numeric"] = {
            "count": len(numeric),
            "min": min(numeric),
            "max": max(numeric),
            "mean": round(statistics.fmean(numeric), 6),
            "median": round(statistics.median(numeric), 6),
            "stddev": round(statistics.pstdev(numeric), 6) if len(numeric) > 1 else 0.0,
            "sum": round(sum(numeric), 6),
        }
        profile["histogram"] = histogram(numeric, bins=bins)
    elif non_null:
        # Lexicographic bounds are still useful for strings/timestamps.
        as_text = sorted(str(v) for v in non_null)
        profile["min"] = as_text[0]
        profile["max"] = as_text[-1]
    return profile


def profile_dataset(rows: list[dict], top_n: int = 5, bins: int = 5) -> dict:
    columns = columns_of(rows)
    return {
        "row_count": len(rows),
        "column_count": len(columns),
        "columns": [profile_column(rows, col, top_n=top_n, bins=bins) for col in columns],
    }
