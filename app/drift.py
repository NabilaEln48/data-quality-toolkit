"""Schema / profile drift detection against a stored baseline."""
from .profiling import profile_dataset


def make_baseline(rows: list[dict]) -> dict:
    profile = profile_dataset(rows)
    return {
        "row_count": profile["row_count"],
        "columns": {
            col["column"]: {"type": col["type"], "null_pct": col["null_pct"]}
            for col in profile["columns"]
        },
    }


def detect_drift(baseline: dict, rows: list[dict],
                 null_rate_threshold_pct: float = 10.0) -> dict:
    current = make_baseline(rows)
    base_cols = baseline.get("columns", {})
    cur_cols = current["columns"]
    added = sorted(set(cur_cols) - set(base_cols))
    removed = sorted(set(base_cols) - set(cur_cols))
    retyped = [
        {"column": col, "baseline_type": base_cols[col]["type"],
         "current_type": cur_cols[col]["type"]}
        for col in sorted(set(base_cols) & set(cur_cols))
        if base_cols[col]["type"] != cur_cols[col]["type"]
    ]
    null_shifts = []
    for col in sorted(set(base_cols) & set(cur_cols)):
        delta = round(cur_cols[col]["null_pct"] - base_cols[col]["null_pct"], 4)
        if abs(delta) >= null_rate_threshold_pct:
            null_shifts.append({
                "column": col,
                "baseline_null_pct": base_cols[col]["null_pct"],
                "current_null_pct": cur_cols[col]["null_pct"],
                "delta_pct": delta,
            })
    drift = bool(added or removed or retyped or null_shifts)
    return {
        "drift_detected": drift,
        "baseline_row_count": baseline.get("row_count"),
        "current_row_count": current["row_count"],
        "added_columns": added,
        "removed_columns": removed,
        "retyped_columns": retyped,
        "null_rate_shifts": null_shifts,
        "null_rate_threshold_pct": null_rate_threshold_pct,
    }
