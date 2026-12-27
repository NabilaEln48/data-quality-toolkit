from app.inference import (
    coerce_value, infer_column_type, infer_schema, infer_value_type,
    parse_csv_text, parse_timestamp,
)


def test_infer_integer_string():
    assert infer_value_type("42") == "integer"


def test_infer_float_string():
    assert infer_value_type("4.25") == "float"
    assert infer_value_type("1e3") == "float"


def test_infer_boolean_and_null():
    assert infer_value_type("true") == "boolean"
    assert infer_value_type("") == "null"
    assert infer_value_type(None) == "null"
    assert infer_value_type(True) == "boolean"


def test_infer_timestamp():
    assert infer_value_type("2026-12-26T10:00:00") == "timestamp"
    assert infer_value_type("hello") == "string"


def test_coerce_csv_cells():
    assert coerce_value("42") == 42
    assert coerce_value("4.5") == 4.5
    assert coerce_value("false") is False
    assert coerce_value("") is None
    assert coerce_value(" paid ") == "paid"


def test_column_type_mixed_numeric_is_float():
    assert infer_column_type([1, 2.5, None]) == "float"
    assert infer_column_type([1, "x"]) == "string"
    assert infer_column_type([None, None]) == "null"


def test_infer_schema():
    schema = infer_schema([{"id": 1, "email": "a@example.com"}, {"id": 2, "email": None}])
    assert schema == {"id": "integer", "email": "string"}


def test_parse_csv_text_types_and_nulls():
    rows = parse_csv_text("id,amount,active,note\n1,9.5,true,hi\n2,,false,\n")
    assert rows[0] == {"id": 1, "amount": 9.5, "active": True, "note": "hi"}
    assert rows[1]["amount"] is None and rows[1]["note"] is None


def test_parse_timestamp_zulu():
    parsed = parse_timestamp("2026-12-26T10:00:00Z")
    assert parsed is not None and parsed.hour == 10
    assert parse_timestamp("not a date") is None
