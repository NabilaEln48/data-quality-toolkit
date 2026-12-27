# Data Quality Toolkit

A small, dependency-light data quality service: register datasets, ingest
rows (JSON or CSV), profile columns, run weighted validation rule suites,
detect numeric anomalies, and check new batches for schema drift against a
stored baseline.

Statistics are computed with the Python standard library only (`statistics`,
`collections`, `csv`, `sqlite3`) — no pandas/numpy. FastAPI serves the HTTP
API; SQLite is the local store, so nothing external is needed to run or test.

## Concepts

- **Profiling** — per column: inferred type, row/null counts, null %,
  distinct count, top values, and for numeric columns min/max/mean/median/
  stddev/sum plus a simple equal-width histogram.
- **Rules (expectations)** — a suite is a list of rules, each with an optional
  `weight`. Supported types:
  `not_null`, `unique`, `value_range`, `regex`, `allowed_values`,
  `row_count`, `freshness` (newest timestamp age), `referential`
  (values must exist in another dataset's column), `mean_bounds`,
  `stddev_bounds`. Every check returns pass/fail, the observed value, a
  human-readable expectation, the failing-row count, and up to five
  failing-row samples.
- **Quality score** — weighted pass rate of a run, as a percentage
  (`100 * passed weight / total weight`). Runs are stored, so score history
  per dataset is queryable.
- **Anomaly detection** — z-score (configurable threshold) and IQR
  (1.5 × IQR fences by default) over numeric columns.
- **Schema drift** — store a baseline profile, then compare a new batch:
  added/removed columns, retyped columns, and null-rate shifts beyond a
  threshold.

## Architecture

```
app/
  main.py       FastAPI app factory + routes
  models.py     Pydantic request models
  db.py         SQLite store (datasets, rows, suites, runs, baselines)
  inference.py  type inference + CSV parsing/coercion (stdlib)
  profiling.py  column profiles + histograms (stdlib statistics)
  rules.py      expectation engine + weighted quality score
  anomalies.py  z-score and IQR anomaly detection
  drift.py      baseline capture + drift comparison
  seed.py       labelled sample dataset + demo suite
  cli.py        profile / check / anomalies on a CSV file
  config.py     settings (DQ_DB_PATH)
tests/          pytest suite (inference, profiling, rules, anomalies/drift,
                store, API, CLI)
data/           sample_orders.csv + sample_rules.json
```

Rows are stored as JSON documents in SQLite; the inferred schema is kept on
the dataset and refreshed on every ingest.

## Run locally

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
uvicorn app.main:app --reload --port 8000
# interactive docs at http://localhost:8000/docs
```

Set `DQ_DB_PATH` to choose the SQLite file (default `data_quality.db`).

## Run with Docker

```bash
docker compose up --build
# or: docker build -t data-quality-toolkit . && docker run -p 8000:8000 data-quality-toolkit
```

## CLI

```bash
python -m app.cli profile data/sample_orders.csv
python -m app.cli check data/sample_orders.csv --rules data/sample_rules.json
python -m app.cli anomalies data/sample_orders.csv --method iqr
```

`check` prints the full run outcome as JSON and exits `1` if any rule fails
(`0` when all pass), so it can gate a pipeline step. The bundled sample is
labelled demo data with a few intentional problems (a null email, a duplicate
order id, a negative amount, an unknown status), so its demo suite reports
3 of 7 rules passing and a weighted score of 33.3333.

## API reference

| Method | Path | Purpose |
| --- | --- | --- |
| GET | `/health` | service status |
| GET | `/stats` | counts of datasets/rows/suites/runs + average score |
| POST | `/seed` | create the labelled sample dataset + demo suite (idempotent) |
| POST | `/datasets` | register a dataset |
| GET | `/datasets` | list datasets |
| GET | `/datasets/{id}` | one dataset (schema, row count) |
| DELETE | `/datasets/{id}` | delete dataset, rows, suites, runs |
| POST | `/datasets/{id}/rows` | ingest `{"rows": [...]}` or `{"csv_text": "..."}` (`replace` optional) |
| GET | `/datasets/{id}/rows?limit=100` | list stored rows |
| GET | `/datasets/{id}/profile` | column profiles (`top_n`, `bins` query params) |
| POST | `/datasets/{id}/baseline` | snapshot current profile as drift baseline |
| POST | `/datasets/{id}/drift` | compare a new batch (`rows`/`csv_text`) to the baseline |
| GET | `/datasets/{id}/anomalies` | `method=zscore\|iqr`, `threshold`, `column` |
| POST | `/datasets/{id}/suites` | create a rule suite |
| GET | `/datasets/{id}/suites` | list suites |
| GET | `/suites/{id}` | one suite |
| POST | `/suites/{id}/run` | run checks, store and return the run |
| GET | `/datasets/{id}/runs` | run history, newest first |
| GET | `/runs/{id}` | one run with per-rule results |

### Example flow

```bash
curl -X POST localhost:8000/seed
curl -X POST localhost:8000/datasets \
  -H 'Content-Type: application/json' \
  -d '{"name": "orders", "description": "daily orders"}'
curl -X POST localhost:8000/datasets/1/rows \
  -H 'Content-Type: application/json' \
  -d '{"csv_text": "id,email,amount\n1,a@example.com,9.5\n2,,12.0\n"}'
curl localhost:8000/datasets/1/profile
curl -X POST localhost:8000/datasets/1/suites \
  -H 'Content-Type: application/json' \
  -d '{"name": "checks", "rules": [
        {"type": "not_null", "column": "email", "weight": 2},
        {"type": "value_range", "column": "amount", "min": 0, "max": 10000},
        {"type": "row_count", "min": 1}]}'
curl -X POST localhost:8000/suites/1/run
```

Example run response (trimmed):

```json
{
  "id": 1,
  "suite_id": 1,
  "dataset_id": 1,
  "score": 50.0,
  "passed_rules": 2,
  "total_rules": 3,
  "results": [
    {
      "type": "not_null",
      "column": "email",
      "weight": 2.0,
      "passed": false,
      "observed": 1,
      "expected": "all 2 values in 'email' are not null",
      "failing_count": 1,
      "failing_samples": [{"id": 2, "email": null, "amount": 12.0}]
    }
  ],
  "created_at": "2026-12-27T15:00:00+00:00"
}
```

A referential rule points at another registered dataset:

```json
{"type": "referential", "column": "customer_id",
 "ref_dataset_id": 2, "ref_column": "id"}
```

(`ref_dataset_name` is also accepted.) A freshness rule accepts an optional
`reference_time` for deterministic checks; otherwise it uses the current UTC
time:

```json
{"type": "freshness", "column": "ordered_at", "max_age_hours": 24}
```

## Testing

```bash
pip install -r requirements-dev.txt
pytest -q
```

The suite covers type inference and CSV coercion, profiling math, every rule
type, weighted scoring, z-score/IQR anomalies, drift detection, the SQLite
store, the HTTP API end to end, and the CLI. CI (GitHub Actions, Python 3.12)
runs the same command on every push to `main`.

## License

MIT — see [LICENSE](LICENSE).

Made by ELN
