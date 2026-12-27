def _make_dataset(client, rows):
    created = client.post("/datasets", json={"name": "orders", "description": "demo"})
    assert created.status_code == 201
    dataset_id = created.json()["id"]
    ingested = client.post(f"/datasets/{dataset_id}/rows", json={"rows": rows})
    assert ingested.status_code == 200
    return dataset_id


def test_health_and_stats(client):
    health = client.get("/health")
    assert health.status_code == 200 and health.json()["status"] == "ok"
    stats = client.get("/stats").json()
    assert stats["datasets"] == 0 and stats["average_score"] is None


def test_dataset_crud_and_duplicate_name(client, rows):
    dataset_id = _make_dataset(client, rows)
    assert client.post("/datasets", json={"name": "orders"}).status_code == 409
    listed = client.get("/datasets").json()
    assert len(listed) == 1 and listed[0]["row_count"] == 4
    assert listed[0]["schema"]["amount"] == "float"
    assert client.get(f"/datasets/{dataset_id}").status_code == 200
    assert client.get("/datasets/9999").status_code == 404
    assert client.delete(f"/datasets/{dataset_id}").status_code == 200
    assert client.get(f"/datasets/{dataset_id}").status_code == 404


def test_ingest_csv_text(client):
    dataset_id = client.post("/datasets", json={"name": "csv_ds"}).json()["id"]
    response = client.post(
        f"/datasets/{dataset_id}/rows",
        json={"csv_text": "id,amount\n1,9.5\n2,10.5\n"})
    assert response.status_code == 200
    assert response.json()["ingested"] == 2
    rows = client.get(f"/datasets/{dataset_id}/rows").json()["rows"]
    assert rows[0] == {"id": 1, "amount": 9.5}


def test_ingest_requires_rows_or_csv(client):
    dataset_id = client.post("/datasets", json={"name": "empty_ds"}).json()["id"]
    assert client.post(f"/datasets/{dataset_id}/rows", json={}).status_code == 422


def test_profile_endpoint(client, rows):
    dataset_id = _make_dataset(client, rows)
    profile = client.get(f"/datasets/{dataset_id}/profile").json()
    assert profile["row_count"] == 4
    amount = next(c for c in profile["columns"] if c["column"] == "amount")
    assert amount["numeric"]["mean"] == 25.0
    assert sum(b["count"] for b in amount["histogram"]) == 4


def test_suite_run_and_history(client, rows):
    dataset_id = _make_dataset(client, rows)
    suite = client.post(f"/datasets/{dataset_id}/suites", json={
        "name": "checks",
        "rules": [{"type": "not_null", "column": "email", "weight": 1},
                  {"type": "row_count", "min": 1, "weight": 1}],
    })
    assert suite.status_code == 201
    suite_id = suite.json()["id"]
    run = client.post(f"/suites/{suite_id}/run")
    assert run.status_code == 200
    body = run.json()
    assert body["score"] == 50.0 and body["passed_rules"] == 1
    history = client.get(f"/datasets/{dataset_id}/runs").json()
    assert len(history) == 1 and history[0]["id"] == body["id"]
    detail = client.get(f"/runs/{body['id']}").json()
    assert len(detail["results"]) == 2
    assert client.get("/runs/9999").status_code == 404


def test_suite_rejects_invalid_rule(client, rows):
    dataset_id = _make_dataset(client, rows)
    response = client.post(f"/datasets/{dataset_id}/suites", json={
        "name": "bad", "rules": [{"type": "nope", "column": "x"}]})
    assert response.status_code == 422


def test_referential_rule_via_api(client, rows):
    customers_id = client.post("/datasets", json={"name": "customers"}).json()["id"]
    client.post(f"/datasets/{customers_id}/rows",
                json={"rows": [{"id": 1}, {"id": 2}, {"id": 3}, {"id": 4}]})
    orders_id = _make_dataset(client, rows)
    suite_id = client.post(f"/datasets/{orders_id}/suites", json={
        "name": "fk", "rules": [{"type": "referential", "column": "id",
                                 "ref_dataset_id": customers_id,
                                 "ref_column": "id"}]}).json()["id"]
    run = client.post(f"/suites/{suite_id}/run").json()
    assert run["score"] == 100.0


def test_baseline_and_drift_endpoints(client, rows):
    dataset_id = _make_dataset(client, rows)
    drift_before = client.post(f"/datasets/{dataset_id}/drift", json={"rows": rows})
    assert drift_before.status_code == 409
    assert client.post(f"/datasets/{dataset_id}/baseline").status_code == 200
    same = client.post(f"/datasets/{dataset_id}/drift", json={"rows": rows}).json()
    assert same["drift_detected"] is False
    changed = [dict(r, coupon="X") for r in rows]
    drifted = client.post(f"/datasets/{dataset_id}/drift",
                          json={"rows": changed}).json()
    assert drifted["drift_detected"] is True
    assert drifted["added_columns"] == ["coupon"]


def test_anomalies_endpoint(client):
    dataset_id = client.post("/datasets", json={"name": "metrics"}).json()["id"]
    values = [10, 11, 9, 10, 12, 10, 11, 9, 10, 11, 10, 500]
    client.post(f"/datasets/{dataset_id}/rows",
                json={"rows": [{"amount": float(v)} for v in values]})
    result = client.get(f"/datasets/{dataset_id}/anomalies",
                        params={"method": "iqr"}).json()
    assert result["anomaly_count"] == 1
    bad = client.get(f"/datasets/{dataset_id}/anomalies",
                     params={"method": "magic"})
    assert bad.status_code == 422


def test_seed_endpoint_is_idempotent(client):
    first = client.post("/seed").json()
    assert first["created"] is True
    assert first["dataset"]["name"] == "sample_orders"
    assert first["dataset"]["row_count"] == 8
    second = client.post("/seed").json()
    assert second["created"] is False
    suite_id = first["suite"]["id"]
    run = client.post(f"/suites/{suite_id}/run").json()
    # The labelled sample intentionally fails several checks.
    assert run["total_rules"] == 7
    assert 0 < run["score"] < 100
