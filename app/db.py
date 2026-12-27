"""SQLite-backed store for datasets, rows, rule suites and runs."""
import json
import sqlite3
import threading
from datetime import datetime, timezone

from .inference import infer_schema


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


SCHEMA = """
CREATE TABLE IF NOT EXISTS datasets (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL UNIQUE,
    description TEXT NOT NULL DEFAULT '',
    schema_json TEXT NOT NULL DEFAULT '{}',
    baseline_json TEXT,
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS dataset_rows (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    dataset_id INTEGER NOT NULL REFERENCES datasets(id) ON DELETE CASCADE,
    row_index INTEGER NOT NULL,
    data_json TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS suites (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    dataset_id INTEGER NOT NULL REFERENCES datasets(id) ON DELETE CASCADE,
    name TEXT NOT NULL,
    rules_json TEXT NOT NULL,
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS runs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    suite_id INTEGER NOT NULL REFERENCES suites(id) ON DELETE CASCADE,
    dataset_id INTEGER NOT NULL,
    score REAL NOT NULL,
    passed_rules INTEGER NOT NULL,
    total_rules INTEGER NOT NULL,
    results_json TEXT NOT NULL,
    created_at TEXT NOT NULL
);
"""


class Store:
    def __init__(self, db_path: str = "data_quality.db"):
        self.db_path = db_path
        self._lock = threading.Lock()
        self._conn = sqlite3.connect(db_path, check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._conn.execute("PRAGMA foreign_keys = ON")
        self._conn.executescript(SCHEMA)
        self._conn.commit()

    def close(self):
        self._conn.close()

    # -- datasets ---------------------------------------------------------
    def create_dataset(self, name: str, description: str = "") -> dict:
        with self._lock:
            cur = self._conn.execute(
                "INSERT INTO datasets (name, description, created_at) VALUES (?, ?, ?)",
                (name, description, _now()),
            )
            self._conn.commit()
            return self.get_dataset(cur.lastrowid)

    def get_dataset(self, dataset_id: int) -> dict | None:
        row = self._conn.execute(
            "SELECT * FROM datasets WHERE id = ?", (dataset_id,)).fetchone()
        return self._dataset_dict(row) if row else None

    def get_dataset_by_name(self, name: str) -> dict | None:
        row = self._conn.execute(
            "SELECT * FROM datasets WHERE name = ?", (name,)).fetchone()
        return self._dataset_dict(row) if row else None

    def list_datasets(self) -> list[dict]:
        rows = self._conn.execute("SELECT * FROM datasets ORDER BY id").fetchall()
        return [self._dataset_dict(r) for r in rows]

    def delete_dataset(self, dataset_id: int) -> bool:
        with self._lock:
            self._conn.execute("DELETE FROM dataset_rows WHERE dataset_id = ?", (dataset_id,))
            self._conn.execute(
                "DELETE FROM runs WHERE dataset_id = ?", (dataset_id,))
            self._conn.execute("DELETE FROM suites WHERE dataset_id = ?", (dataset_id,))
            cur = self._conn.execute("DELETE FROM datasets WHERE id = ?", (dataset_id,))
            self._conn.commit()
            return cur.rowcount > 0

    def _dataset_dict(self, row) -> dict:
        count = self._conn.execute(
            "SELECT COUNT(*) AS c FROM dataset_rows WHERE dataset_id = ?",
            (row["id"],)).fetchone()["c"]
        return {
            "id": row["id"], "name": row["name"], "description": row["description"],
            "schema": json.loads(row["schema_json"]),
            "has_baseline": row["baseline_json"] is not None,
            "row_count": count, "created_at": row["created_at"],
        }

    # -- rows -------------------------------------------------------------
    def add_rows(self, dataset_id: int, rows: list[dict], replace: bool = False) -> int:
        with self._lock:
            if replace:
                self._conn.execute(
                    "DELETE FROM dataset_rows WHERE dataset_id = ?", (dataset_id,))
                start = 0
            else:
                start = self._conn.execute(
                    "SELECT COALESCE(MAX(row_index) + 1, 0) AS n FROM dataset_rows "
                    "WHERE dataset_id = ?", (dataset_id,)).fetchone()["n"]
            self._conn.executemany(
                "INSERT INTO dataset_rows (dataset_id, row_index, data_json) VALUES (?, ?, ?)",
                [(dataset_id, start + i, json.dumps(r)) for i, r in enumerate(rows)],
            )
            all_rows = self.get_rows(dataset_id)
            self._conn.execute(
                "UPDATE datasets SET schema_json = ? WHERE id = ?",
                (json.dumps(infer_schema(all_rows)), dataset_id))
            self._conn.commit()
            return len(rows)

    def get_rows(self, dataset_id: int, limit: int | None = None) -> list[dict]:
        sql = ("SELECT data_json FROM dataset_rows WHERE dataset_id = ? "
               "ORDER BY row_index")
        params: list = [dataset_id]
        if limit is not None:
            sql += " LIMIT ?"
            params.append(limit)
        return [json.loads(r["data_json"])
                for r in self._conn.execute(sql, params).fetchall()]

    # -- baseline ---------------------------------------------------------
    def set_baseline(self, dataset_id: int, baseline: dict) -> None:
        with self._lock:
            self._conn.execute(
                "UPDATE datasets SET baseline_json = ? WHERE id = ?",
                (json.dumps(baseline), dataset_id))
            self._conn.commit()

    def get_baseline(self, dataset_id: int) -> dict | None:
        row = self._conn.execute(
            "SELECT baseline_json FROM datasets WHERE id = ?", (dataset_id,)).fetchone()
        if row is None or row["baseline_json"] is None:
            return None
        return json.loads(row["baseline_json"])

    # -- suites & runs ----------------------------------------------------
    def create_suite(self, dataset_id: int, name: str, rules: list[dict]) -> dict:
        with self._lock:
            cur = self._conn.execute(
                "INSERT INTO suites (dataset_id, name, rules_json, created_at) "
                "VALUES (?, ?, ?, ?)",
                (dataset_id, name, json.dumps(rules), _now()))
            self._conn.commit()
            return self.get_suite(cur.lastrowid)

    def get_suite(self, suite_id: int) -> dict | None:
        row = self._conn.execute(
            "SELECT * FROM suites WHERE id = ?", (suite_id,)).fetchone()
        return self._suite_dict(row) if row else None

    def list_suites(self, dataset_id: int) -> list[dict]:
        rows = self._conn.execute(
            "SELECT * FROM suites WHERE dataset_id = ? ORDER BY id",
            (dataset_id,)).fetchall()
        return [self._suite_dict(r) for r in rows]

    @staticmethod
    def _suite_dict(row) -> dict:
        return {"id": row["id"], "dataset_id": row["dataset_id"], "name": row["name"],
                "rules": json.loads(row["rules_json"]), "created_at": row["created_at"]}

    def record_run(self, suite_id: int, dataset_id: int, outcome: dict) -> dict:
        with self._lock:
            cur = self._conn.execute(
                "INSERT INTO runs (suite_id, dataset_id, score, passed_rules, "
                "total_rules, results_json, created_at) VALUES (?, ?, ?, ?, ?, ?, ?)",
                (suite_id, dataset_id, outcome["score"], outcome["passed_rules"],
                 outcome["total_rules"], json.dumps(outcome["results"]), _now()))
            self._conn.commit()
            return self.get_run(cur.lastrowid)

    def get_run(self, run_id: int) -> dict | None:
        row = self._conn.execute(
            "SELECT * FROM runs WHERE id = ?", (run_id,)).fetchone()
        return self._run_dict(row) if row else None

    def list_runs(self, dataset_id: int) -> list[dict]:
        rows = self._conn.execute(
            "SELECT * FROM runs WHERE dataset_id = ? ORDER BY id DESC",
            (dataset_id,)).fetchall()
        return [self._run_dict(r) for r in rows]

    @staticmethod
    def _run_dict(row) -> dict:
        return {"id": row["id"], "suite_id": row["suite_id"],
                "dataset_id": row["dataset_id"], "score": row["score"],
                "passed_rules": row["passed_rules"], "total_rules": row["total_rules"],
                "results": json.loads(row["results_json"]),
                "created_at": row["created_at"]}

    def stats(self) -> dict:
        def count(table):
            return self._conn.execute(f"SELECT COUNT(*) AS c FROM {table}").fetchone()["c"]
        avg = self._conn.execute("SELECT AVG(score) AS a FROM runs").fetchone()["a"]
        return {
            "datasets": count("datasets"), "rows": count("dataset_rows"),
            "suites": count("suites"), "runs": count("runs"),
            "average_score": round(avg, 4) if avg is not None else None,
        }
