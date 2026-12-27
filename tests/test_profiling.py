import math

from app.profiling import histogram, profile_column, profile_dataset


def test_profile_numeric_math(rows):
    profile = profile_column(rows, "amount")
    numeric = profile["numeric"]
    assert numeric["min"] == 10.0 and numeric["max"] == 40.0
    assert numeric["mean"] == 25.0 and numeric["median"] == 25.0
    assert math.isclose(numeric["stddev"], math.sqrt(125.0), rel_tol=1e-6)
    assert numeric["sum"] == 100.0


def test_profile_nulls_and_distinct(rows):
    profile = profile_column(rows, "email")
    assert profile["row_count"] == 4
    assert profile["null_count"] == 1
    assert profile["null_pct"] == 25.0
    assert profile["distinct_count"] == 3


def test_profile_top_values(rows):
    profile = profile_column(rows, "status")
    assert profile["top_values"][0] == {"value": "paid", "count": 3}


def test_profile_dataset_shape(rows):
    profile = profile_dataset(rows)
    assert profile["row_count"] == 4 and profile["column_count"] == 5
    assert {c["column"] for c in profile["columns"]} == {
        "id", "email", "status", "amount", "ordered_at"}


def test_histogram_buckets_sum_to_count():
    buckets = histogram([1, 2, 3, 4, 5, 6, 7, 8, 9, 10], bins=5)
    assert len(buckets) == 5
    assert sum(b["count"] for b in buckets) == 10
    assert buckets[0]["lower"] == 1 and buckets[-1]["upper"] == 10


def test_histogram_single_value():
    assert histogram([7, 7, 7]) == [{"lower": 7, "upper": 7, "count": 3}]
    assert histogram([]) == []


def test_profile_empty_rows():
    profile = profile_dataset([])
    assert profile["row_count"] == 0 and profile["columns"] == []
