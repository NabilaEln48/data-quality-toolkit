import json

from app.cli import main

CSV = "id,email,amount\n1,a@example.com,10\n2,,20\n3,c@example.com,30\n"


def _write(tmp_path, name, content):
    path = tmp_path / name
    path.write_text(content, encoding="utf-8")
    return str(path)


def test_cli_profile(tmp_path, capsys):
    csv_file = _write(tmp_path, "data.csv", CSV)
    assert main(["profile", csv_file]) == 0
    profile = json.loads(capsys.readouterr().out)
    assert profile["row_count"] == 3
    email = next(c for c in profile["columns"] if c["column"] == "email")
    assert email["null_count"] == 1


def test_cli_check_failing_returns_1(tmp_path, capsys):
    csv_file = _write(tmp_path, "data.csv", CSV)
    rules = _write(tmp_path, "rules.json",
                   json.dumps([{"type": "not_null", "column": "email"}]))
    assert main(["check", csv_file, "--rules", rules]) == 1
    outcome = json.loads(capsys.readouterr().out)
    assert outcome["failed_rules"] == 1 and outcome["score"] == 0.0


def test_cli_check_passing_returns_0(tmp_path, capsys):
    csv_file = _write(tmp_path, "data.csv", CSV)
    rules = _write(tmp_path, "rules.json",
                   json.dumps({"rules": [{"type": "row_count", "min": 1}]}))
    assert main(["check", csv_file, "--rules", rules]) == 0
    assert json.loads(capsys.readouterr().out)["score"] == 100.0


def test_cli_anomalies(tmp_path, capsys):
    lines = ["amount"] + [str(v) for v in [10, 11, 9, 10, 12, 10, 11, 9, 10, 500]]
    csv_file = _write(tmp_path, "data.csv", "\n".join(lines) + "\n")
    assert main(["anomalies", csv_file, "--method", "iqr"]) == 0
    result = json.loads(capsys.readouterr().out)
    assert result["anomaly_count"] == 1
