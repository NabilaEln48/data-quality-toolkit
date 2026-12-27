import pytest

from app.rules import quality_score, run_rule, run_suite, validate_rule


def test_not_null_fails_with_sample(rows):
    result = run_rule(rows, {"type": "not_null", "column": "email"})
    assert result["passed"] is False
    assert result["observed"] == 3
    assert result["failing_count"] == 1
    assert result["failing_samples"][0]["id"] == 3


def test_not_null_passes(rows):
    assert run_rule(rows, {"type": "not_null", "column": "id"})["passed"] is True


def test_unique_detects_duplicate(rows):
    dup = rows + [dict(rows[0])]
    result = run_rule(dup, {"type": "unique", "column": "id"})
    assert result["passed"] is False and result["failing_count"] == 1


def test_value_range(rows):
    assert run_rule(rows, {"type": "value_range", "column": "amount",
                           "min": 0, "max": 50})["passed"] is True
    result = run_rule(rows, {"type": "value_range", "column": "amount",
                             "min": 0, "max": 25})
    assert result["passed"] is False
    assert result["observed"] == {"min": 10.0, "max": 40.0}
    assert result["failing_count"] == 2


def test_regex_rule(rows):
    result = run_rule(rows, {"type": "regex", "column": "email",
                             "pattern": r"^[^@]+@example\.com$"})
    assert result["passed"] is True and result["observed"] == 3
    bad = rows + [{"id": 9, "email": "nope", "status": "paid", "amount": 1.0}]
    assert run_rule(bad, {"type": "regex", "column": "email",
                          "pattern": r"@"})["passed"] is False


def test_allowed_values(rows):
    assert run_rule(rows, {"type": "allowed_values", "column": "status",
                           "values": ["paid", "shipped"]})["passed"] is True
    assert run_rule(rows, {"type": "allowed_values", "column": "status",
                           "values": ["paid"]})["passed"] is False


def test_row_count_bounds(rows):
    assert run_rule(rows, {"type": "row_count", "min": 1, "max": 10})["passed"] is True
    result = run_rule(rows, {"type": "row_count", "min": 5})
    assert result["passed"] is False and result["observed"] == 4


def test_freshness_with_reference_time(rows):
    fresh = run_rule(rows, {"type": "freshness", "column": "ordered_at",
                            "max_age_hours": 24,
                            "reference_time": "2026-12-27T12:00:00"})
    assert fresh["passed"] is True and fresh["observed"] == 23.0
    stale = run_rule(rows, {"type": "freshness", "column": "ordered_at",
                            "max_age_hours": 1,
                            "reference_time": "2026-12-27T12:00:00"})
    assert stale["passed"] is False


def test_referential_rule(rows):
    customers = [{"id": 1}, {"id": 2}, {"id": 3}]
    rule = {"type": "referential", "column": "id", "ref_column": "id",
            "ref_dataset_id": 99}
    result = run_rule(rows, rule, resolver=lambda r: customers)
    assert result["passed"] is False and result["failing_count"] == 1
    ok = run_rule(rows[:3], rule, resolver=lambda r: customers)
    assert ok["passed"] is True


def test_mean_and_stddev_bounds(rows):
    mean = run_rule(rows, {"type": "mean_bounds", "column": "amount",
                           "min": 20, "max": 30})
    assert mean["passed"] is True and mean["observed"] == 25.0
    std = run_rule(rows, {"type": "stddev_bounds", "column": "amount", "max": 5})
    assert std["passed"] is False and std["observed"] > 5


def test_weighted_quality_score():
    results = [{"passed": True, "weight": 3.0}, {"passed": False, "weight": 1.0}]
    assert quality_score(results) == 75.0
    assert quality_score([]) == 100.0


def test_run_suite_summary(rows):
    outcome = run_suite(rows, [
        {"type": "not_null", "column": "id", "weight": 1},
        {"type": "not_null", "column": "email", "weight": 1},
    ])
    assert outcome["total_rules"] == 2
    assert outcome["passed_rules"] == 1 and outcome["failed_rules"] == 1
    assert outcome["score"] == 50.0


def test_validate_rule_rejects_bad_rules():
    with pytest.raises(ValueError):
        validate_rule({"type": "nope", "column": "x"})
    with pytest.raises(ValueError):
        validate_rule({"type": "not_null"})
    with pytest.raises(ValueError):
        validate_rule({"type": "regex", "column": "x"})
    with pytest.raises(ValueError):
        validate_rule({"type": "row_count", "weight": 0})


def test_failing_samples_capped_at_five():
    many = [{"id": i, "email": None} for i in range(20)]
    result = run_rule(many, {"type": "not_null", "column": "email"})
    assert result["failing_count"] == 20
    assert len(result["failing_samples"]) == 5
