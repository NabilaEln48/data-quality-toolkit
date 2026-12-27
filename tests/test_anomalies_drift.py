import pytest

from app.anomalies import detect_anomalies, iqr_anomalies, zscore_anomalies
from app.drift import detect_drift, make_baseline

OUTLIER_ROWS = [{"amount": float(v)} for v in
                [10, 11, 9, 10, 12, 10, 11, 9, 10, 11, 10, 500]]


def test_zscore_finds_outlier():
    found = zscore_anomalies(OUTLIER_ROWS, "amount", threshold=2.0)
    assert len(found) == 1
    assert found[0]["value"] == 500.0 and found[0]["row_index"] == 11


def test_zscore_no_variance_no_anomalies():
    assert zscore_anomalies([{"x": 5}] * 10, "x") == []


def test_iqr_finds_outlier():
    found = iqr_anomalies(OUTLIER_ROWS, "amount")
    assert [f["value"] for f in found] == [500.0]
    assert found[0]["upper_bound"] < 500


def test_detect_anomalies_all_columns_and_bad_method():
    result = detect_anomalies(OUTLIER_ROWS, method="iqr")
    assert result["anomaly_count"] == 1 and result["method"] == "iqr"
    with pytest.raises(ValueError):
        detect_anomalies(OUTLIER_ROWS, method="magic")


BASE = [{"id": 1, "email": "a@example.com", "amount": 10.0},
        {"id": 2, "email": "b@example.com", "amount": 20.0}]


def test_drift_none_when_same_shape():
    result = detect_drift(make_baseline(BASE), list(BASE))
    assert result["drift_detected"] is False


def test_drift_added_and_removed_columns():
    changed = [{"id": 1, "amount": 10.0, "coupon": "X"},
               {"id": 2, "amount": 20.0, "coupon": "Y"}]
    result = detect_drift(make_baseline(BASE), changed)
    assert result["drift_detected"] is True
    assert result["added_columns"] == ["coupon"]
    assert result["removed_columns"] == ["email"]


def test_drift_retyped_column():
    changed = [{"id": "one", "email": "a@example.com", "amount": 10.0},
               {"id": "two", "email": "b@example.com", "amount": 20.0}]
    result = detect_drift(make_baseline(BASE), changed)
    assert result["retyped_columns"] == [
        {"column": "id", "baseline_type": "integer", "current_type": "string"}]


def test_drift_null_rate_shift():
    changed = [{"id": 1, "email": None, "amount": 10.0},
               {"id": 2, "email": None, "amount": 20.0}]
    result = detect_drift(make_baseline(BASE), changed,
                          null_rate_threshold_pct=10.0)
    assert result["drift_detected"] is True
    shift = result["null_rate_shifts"][0]
    assert shift["column"] == "email" and shift["delta_pct"] == 100.0
