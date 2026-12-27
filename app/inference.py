"""Type inference and CSV parsing using only the standard library."""
import csv
import io
import re
from datetime import datetime

_INT_RE = re.compile(r"^[+-]?\d+$")
_FLOAT_RE = re.compile(r"^[+-]?(\d+\.\d*|\.\d+|\d+)([eE][+-]?\d+)?$")
_TIMESTAMP_FORMATS = (
    "%Y-%m-%dT%H:%M:%S%z",
    "%Y-%m-%dT%H:%M:%S",
    "%Y-%m-%d %H:%M:%S",
    "%Y-%m-%d",
)


def parse_timestamp(value):
    """Return an aware/naive datetime for ISO-like strings, else None."""
    if isinstance(value, datetime):
        return value
    if not isinstance(value, str):
        return None
    text = value.strip()
    if text.endswith("Z"):
        text = text[:-1] + "+00:00"
    try:
        return datetime.fromisoformat(text)
    except ValueError:
        pass
    for fmt in _TIMESTAMP_FORMATS:
        try:
            return datetime.strptime(value.strip(), fmt)
        except ValueError:
            continue
    return None


def infer_value_type(value) -> str:
    if value is None:
        return "null"
    if isinstance(value, bool):
        return "boolean"
    if isinstance(value, int):
        return "integer"
    if isinstance(value, float):
        return "float"
    if isinstance(value, str):
        text = value.strip()
        if text == "":
            return "null"
        if text.lower() in ("true", "false"):
            return "boolean"
        if _INT_RE.match(text):
            return "integer"
        if _FLOAT_RE.match(text) and ("." in text or "e" in text.lower()):
            return "float"
        if parse_timestamp(text) is not None and re.search(r"\d{4}-\d{2}-\d{2}", text):
            return "timestamp"
        return "string"
    return "string"


def coerce_value(value):
    """Coerce a CSV string cell to a typed Python value; pass others through."""
    if not isinstance(value, str):
        return value
    text = value.strip()
    if text == "" or text.lower() in ("null", "none", "nan"):
        return None
    kind = infer_value_type(text)
    if kind == "boolean":
        return text.lower() == "true"
    if kind == "integer":
        return int(text)
    if kind == "float":
        return float(text)
    return text


def infer_column_type(values) -> str:
    kinds = {infer_value_type(v) for v in values if v is not None and v != ""}
    if not kinds:
        return "null"
    if kinds == {"integer"}:
        return "integer"
    if kinds <= {"integer", "float"}:
        return "float"
    if len(kinds) == 1:
        return kinds.pop()
    return "string"


def infer_schema(rows: list[dict]) -> dict:
    columns: list[str] = []
    for row in rows:
        for key in row:
            if key not in columns:
                columns.append(key)
    return {
        col: infer_column_type([row.get(col) for row in rows]) for col in columns
    }


def parse_csv_text(csv_text: str) -> list[dict]:
    reader = csv.DictReader(io.StringIO(csv_text.strip()))
    if reader.fieldnames is None:
        return []
    rows = []
    for raw in reader:
        rows.append({k: coerce_value(v) for k, v in raw.items() if k is not None})
    return rows


def columns_of(rows: list[dict]) -> list[str]:
    columns: list[str] = []
    for row in rows:
        for key in row:
            if key not in columns:
                columns.append(key)
    return columns
