"""FastAPI application for the Data Quality Toolkit."""
import sqlite3

from fastapi import FastAPI, HTTPException, Query

from . import __version__
from .anomalies import detect_anomalies
from .config import get_settings
from .db import Store
from .drift import detect_drift, make_baseline
from .inference import parse_csv_text
from .models import DatasetCreate, DriftRequest, IngestRequest, SuiteCreate
from .profiling import profile_dataset
from .rules import run_suite, validate_rule
from .seed import seed


def _rows_from(payload) -> list[dict]:
    if payload.rows is not None:
        return payload.rows
    if payload.csv_text:
        return parse_csv_text(payload.csv_text)
    raise HTTPException(status_code=422, detail="provide either rows or csv_text")


def create_app(db_path: str | None = None) -> FastAPI:
    settings = get_settings()
    store = Store(db_path or settings.db_path)
    app = FastAPI(title=settings.app_name, version=__version__)
    app.state.store = store

    def dataset_or_404(dataset_id: int) -> dict:
        dataset = store.get_dataset(dataset_id)
        if dataset is None:
            raise HTTPException(status_code=404, detail="dataset not found")
        return dataset

    def resolver(rule: dict) -> list[dict]:
        ref_id = rule.get("ref_dataset_id")
        ref_name = rule.get("ref_dataset_name")
        ref = None
        if ref_id is not None:
            ref = store.get_dataset(int(ref_id))
        elif ref_name:
            ref = store.get_dataset_by_name(ref_name)
        if ref is None:
            raise HTTPException(status_code=422,
                                detail="referential rule needs a known ref dataset")
        return store.get_rows(ref["id"])

    @app.get("/health")
    def health():
        return {"status": "ok", "service": settings.app_name, "version": __version__}

    @app.get("/stats")
    def stats():
        return store.stats()

    @app.post("/seed")
    def seed_sample():
        return seed(store)

    @app.post("/datasets", status_code=201)
    def create_dataset(payload: DatasetCreate):
        try:
            return store.create_dataset(payload.name, payload.description)
        except sqlite3.IntegrityError:
            raise HTTPException(status_code=409, detail="dataset name already exists")

    @app.get("/datasets")
    def list_datasets():
        return store.list_datasets()

    @app.get("/datasets/{dataset_id}")
    def get_dataset(dataset_id: int):
        return dataset_or_404(dataset_id)

    @app.delete("/datasets/{dataset_id}")
    def delete_dataset(dataset_id: int):
        if not store.delete_dataset(dataset_id):
            raise HTTPException(status_code=404, detail="dataset not found")
        return {"deleted": dataset_id}

    @app.post("/datasets/{dataset_id}/rows")
    def ingest_rows(dataset_id: int, payload: IngestRequest):
        dataset_or_404(dataset_id)
        rows = _rows_from(payload)
        added = store.add_rows(dataset_id, rows, replace=payload.replace)
        dataset = store.get_dataset(dataset_id)
        return {"dataset_id": dataset_id, "ingested": added,
                "row_count": dataset["row_count"], "schema": dataset["schema"]}

    @app.get("/datasets/{dataset_id}/rows")
    def list_rows(dataset_id: int, limit: int = Query(100, ge=1, le=10000)):
        dataset_or_404(dataset_id)
        rows = store.get_rows(dataset_id, limit=limit)
        return {"dataset_id": dataset_id, "returned": len(rows), "rows": rows}

    @app.get("/datasets/{dataset_id}/profile")
    def profile(dataset_id: int, top_n: int = Query(5, ge=1, le=50),
                bins: int = Query(5, ge=1, le=50)):
        dataset_or_404(dataset_id)
        result = profile_dataset(store.get_rows(dataset_id), top_n=top_n, bins=bins)
        result["dataset_id"] = dataset_id
        return result

    @app.post("/datasets/{dataset_id}/baseline")
    def set_baseline(dataset_id: int):
        dataset_or_404(dataset_id)
        baseline = make_baseline(store.get_rows(dataset_id))
        store.set_baseline(dataset_id, baseline)
        return {"dataset_id": dataset_id, "baseline": baseline}

    @app.post("/datasets/{dataset_id}/drift")
    def drift(dataset_id: int, payload: DriftRequest):
        dataset_or_404(dataset_id)
        baseline = store.get_baseline(dataset_id)
        if baseline is None:
            raise HTTPException(status_code=409,
                                detail="no baseline stored; POST /baseline first")
        result = detect_drift(baseline, _rows_from(payload),
                              null_rate_threshold_pct=payload.null_rate_threshold_pct)
        result["dataset_id"] = dataset_id
        return result

    @app.get("/datasets/{dataset_id}/anomalies")
    def anomalies(dataset_id: int, method: str = "zscore",
                  threshold: float = 3.0, column: str | None = None):
        dataset_or_404(dataset_id)
        try:
            result = detect_anomalies(store.get_rows(dataset_id), method=method,
                                      threshold=threshold, column=column)
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc))
        result["dataset_id"] = dataset_id
        return result

    @app.post("/datasets/{dataset_id}/suites", status_code=201)
    def create_suite(dataset_id: int, payload: SuiteCreate):
        dataset_or_404(dataset_id)
        try:
            for rule in payload.rules:
                validate_rule(rule)
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc))
        return store.create_suite(dataset_id, payload.name, payload.rules)

    @app.get("/datasets/{dataset_id}/suites")
    def list_suites(dataset_id: int):
        dataset_or_404(dataset_id)
        return store.list_suites(dataset_id)

    @app.get("/suites/{suite_id}")
    def get_suite(suite_id: int):
        suite = store.get_suite(suite_id)
        if suite is None:
            raise HTTPException(status_code=404, detail="suite not found")
        return suite

    @app.post("/suites/{suite_id}/run")
    def run(suite_id: int):
        suite = store.get_suite(suite_id)
        if suite is None:
            raise HTTPException(status_code=404, detail="suite not found")
        rows = store.get_rows(suite["dataset_id"])
        try:
            outcome = run_suite(rows, suite["rules"], resolver=resolver)
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc))
        return store.record_run(suite_id, suite["dataset_id"], outcome)

    @app.get("/datasets/{dataset_id}/runs")
    def list_runs(dataset_id: int):
        dataset_or_404(dataset_id)
        return store.list_runs(dataset_id)

    @app.get("/runs/{run_id}")
    def get_run(run_id: int):
        run_record = store.get_run(run_id)
        if run_record is None:
            raise HTTPException(status_code=404, detail="run not found")
        return run_record

    return app


app = create_app()
