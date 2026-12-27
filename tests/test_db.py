from app.db import Store


def test_store_round_trip(tmp_path, rows):
    store = Store(str(tmp_path / "store.db"))
    dataset = store.create_dataset("orders", "demo")
    store.add_rows(dataset["id"], rows)
    fetched = store.get_dataset(dataset["id"])
    assert fetched["row_count"] == 4
    assert fetched["schema"]["id"] == "integer"
    assert store.get_rows(dataset["id"])[0]["email"] == "a@example.com"
    assert store.get_dataset_by_name("orders")["id"] == dataset["id"]


def test_store_replace_rows(tmp_path, rows):
    store = Store(str(tmp_path / "store.db"))
    dataset = store.create_dataset("orders")
    store.add_rows(dataset["id"], rows)
    store.add_rows(dataset["id"], rows[:1], replace=True)
    assert store.get_dataset(dataset["id"])["row_count"] == 1


def test_store_suite_run_and_stats(tmp_path, rows):
    store = Store(str(tmp_path / "store.db"))
    dataset = store.create_dataset("orders")
    store.add_rows(dataset["id"], rows)
    suite = store.create_suite(dataset["id"], "checks",
                               [{"type": "row_count", "min": 1}])
    run = store.record_run(suite["id"], dataset["id"],
                           {"score": 100.0, "passed_rules": 1,
                            "total_rules": 1, "results": []})
    assert store.get_run(run["id"])["score"] == 100.0
    assert len(store.list_runs(dataset["id"])) == 1
    stats = store.stats()
    assert stats["datasets"] == 1 and stats["runs"] == 1
    assert stats["average_score"] == 100.0
