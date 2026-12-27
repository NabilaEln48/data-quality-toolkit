"""Expectation / rule engine.

A rule is a plain dict, e.g.
    {"type": "not_null", "column": "email", "weight": 2}
    {"type": "value_range", "column": "age", "min": 0, "max": 120}
    {"type": "referential", "column": "customer_id",
     "ref_dataset_id": 3, "ref_column": "id"}

Every check returns pass/fail, the observed value, a human-readable
expectation, the failing-row count and up to five failing-row samples.
"""
import re
import statistics
from datetime import datetime, timezone

from .inference import parse_timestamp
from .profiling import _is_number

RULE_TYPES = (
    "not_null", "unique", "value_range", "regex", "allowed_values",
    "row_count", "freshness", "referential", "mean_bounds", "stddev_bounds",
)

MAX_SAMPLES = 5


def _result(rule, passed, observed, expected, failing=None):
    failing = failing or []
    return {
        "type": rule["type"],
        "column": rule.get("column"),
        "weight": float(rule.get("weight", 1)),
        "passed": bool(passed),
        "observed": observed,
        "expected": expected,
        "failing_count": len(failing),
        "failing_samples": failing[:MAX_SAMPLES],
    }


def _is_null(value):
    return value is None or value == ""


def _check_not_null(rows, rule, _resolver):
    col = rule["column"]
    failing = [r for r in rows if _is_null(r.get(col))]
    return _result(rule, not failing, len(rows) - len(failing),
                   f"all {len(rows)} values in '{col}' are not null", failing)


def _check_unique(rows, rule, _resolver):
    col = rule["column"]
    seen, failing = {}, []
    for row in rows:
        value = row.get(col)
        if _is_null(value):
            continue
        key = str(value)
        if key in seen:
            failing.append(row)
        else:
            seen[key] = row
    return _result(rule, not failing, len(seen),
                   f"values in '{col}' are unique", failing)


def _check_value_range(rows, rule, _resolver):
    col, lo, hi = rule["column"], rule.get("min"), rule.get("max")
    failing = []
    for row in rows:
        value = row.get(col)
        if _is_null(value):
            continue
        if not _is_number(value) or (lo is not None and value < lo) or (hi is not None and value > hi):
            failing.append(row)
    numeric = [float(r[col]) for r in rows if _is_number(r.get(col))]
    observed = {"min": min(numeric), "max": max(numeric)} if numeric else None
    return _result(rule, not failing, observed,
                   f"'{col}' within [{lo}, {hi}]", failing)


def _check_regex(rows, rule, _resolver):
    col, pattern = rule["column"], rule["pattern"]
    compiled = re.compile(pattern)
    failing = [r for r in rows
               if not _is_null(r.get(col)) and not compiled.search(str(r.get(col)))]
    checked = sum(1 for r in rows if not _is_null(r.get(col)))
    return _result(rule, not failing, checked - len(failing),
                   f"'{col}' matches /{pattern}/", failing)


def _check_allowed_values(rows, rule, _resolver):
    col = rule["column"]
    allowed = {str(v) for v in rule["values"]}
    failing = [r for r in rows
               if not _is_null(r.get(col)) and str(r.get(col)) not in allowed]
    return _result(rule, not failing, sorted(allowed),
                   f"'{col}' in {sorted(allowed)}", failing)


def _check_row_count(rows, rule, _resolver):
    lo, hi = rule.get("min"), rule.get("max")
    passed = (lo is None or len(rows) >= lo) and (hi is None or len(rows) <= hi)
    return _result(rule, passed, len(rows), f"row count within [{lo}, {hi}]")


def _check_freshness(rows, rule, _resolver):
    col = rule["column"]
    max_age = float(rule["max_age_hours"])
    reference = parse_timestamp(rule.get("reference_time")) or datetime.now(timezone.utc)
    stamps = [parse_timestamp(r.get(col)) for r in rows]
    stamps = [s for s in stamps if s is not None]
    if not stamps:
        return _result(rule, False, None,
                       f"newest '{col}' within {max_age}h", rows[:MAX_SAMPLES])
    newest = max(stamps)
    if newest.tzinfo is None and reference.tzinfo is not None:
        reference = reference.replace(tzinfo=None)
    if newest.tzinfo is not None and reference.tzinfo is None:
        newest = newest.replace(tzinfo=None)
    age_hours = round((reference - newest).total_seconds() / 3600.0, 6)
    return _result(rule, age_hours <= max_age, age_hours,
                   f"newest '{col}' age <= {max_age}h")


def _check_referential(rows, rule, resolver):
    col, ref_col = rule["column"], rule["ref_column"]
    ref_rows = resolver(rule) if resolver else []
    allowed = {str(r.get(ref_col)) for r in ref_rows if not _is_null(r.get(ref_col))}
    failing = [r for r in rows
               if not _is_null(r.get(col)) and str(r.get(col)) not in allowed]
    return _result(rule, not failing, len(allowed),
                   f"'{col}' values exist in reference '{ref_col}'", failing)


def _numeric_values(rows, col):
    return [float(r[col]) for r in rows if _is_number(r.get(col))]


def _bounds_check(rows, rule, observed, label):
    lo, hi = rule.get("min"), rule.get("max")
    passed = observed is not None and (lo is None or observed >= lo) and (hi is None or observed <= hi)
    return _result(rule, passed, observed,
                   f"{label} of '{rule['column']}' within [{lo}, {hi}]")


def _check_mean_bounds(rows, rule, _resolver):
    values = _numeric_values(rows, rule["column"])
    observed = round(statistics.fmean(values), 6) if values else None
    return _bounds_check(rows, rule, observed, "mean")


def _check_stddev_bounds(rows, rule, _resolver):
    values = _numeric_values(rows, rule["column"])
    observed = round(statistics.pstdev(values), 6) if len(values) > 1 else (0.0 if values else None)
    return _bounds_check(rows, rule, observed, "stddev")


_CHECKS = {
    "not_null": _check_not_null,
    "unique": _check_unique,
    "value_range": _check_value_range,
    "regex": _check_regex,
    "allowed_values": _check_allowed_values,
    "row_count": _check_row_count,
    "freshness": _check_freshness,
    "referential": _check_referential,
    "mean_bounds": _check_mean_bounds,
    "stddev_bounds": _check_stddev_bounds,
}


def validate_rule(rule: dict) -> None:
    if not isinstance(rule, dict) or rule.get("type") not in _CHECKS:
        raise ValueError(f"unknown rule type: {rule.get('type') if isinstance(rule, dict) else rule!r}")
    kind = rule["type"]
    if kind != "row_count" and not rule.get("column"):
        raise ValueError(f"rule '{kind}' requires a column")
    if kind == "regex" and not rule.get("pattern"):
        raise ValueError("regex rule requires a pattern")
    if kind == "allowed_values" and not rule.get("values"):
        raise ValueError("allowed_values rule requires values")
    if kind == "freshness" and rule.get("max_age_hours") is None:
        raise ValueError("freshness rule requires max_age_hours")
    if kind == "referential" and not rule.get("ref_column"):
        raise ValueError("referential rule requires ref_column")
    if float(rule.get("weight", 1)) <= 0:
        raise ValueError("rule weight must be positive")


def run_rule(rows, rule, resolver=None) -> dict:
    validate_rule(rule)
    return _CHECKS[rule["type"]](rows, rule, resolver)


def quality_score(results: list[dict]) -> float:
    """Weighted pass rate as a percentage (0-100)."""
    total_weight = sum(r["weight"] for r in results)
    if total_weight == 0:
        return 100.0
    passed_weight = sum(r["weight"] for r in results if r["passed"])
    return round(100.0 * passed_weight / total_weight, 4)


def run_suite(rows, rules, resolver=None) -> dict:
    results = [run_rule(rows, rule, resolver=resolver) for rule in rules]
    passed = sum(1 for r in results if r["passed"])
    return {
        "row_count": len(rows),
        "total_rules": len(results),
        "passed_rules": passed,
        "failed_rules": len(results) - passed,
        "score": quality_score(results),
        "results": results,
    }
