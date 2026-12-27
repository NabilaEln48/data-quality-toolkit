"""CLI: profile or check a CSV file without starting the API.

Examples:
    python -m app.cli profile data/sample_orders.csv
    python -m app.cli check data/sample_orders.csv --rules data/sample_rules.json
    python -m app.cli anomalies data/sample_orders.csv --method iqr
"""
import argparse
import json
import sys

from .anomalies import detect_anomalies
from .inference import parse_csv_text
from .profiling import profile_dataset
from .rules import run_suite


def _load_csv(path: str) -> list[dict]:
    with open(path, encoding="utf-8") as handle:
        return parse_csv_text(handle.read())


def _load_rules(path: str) -> list[dict]:
    with open(path, encoding="utf-8") as handle:
        payload = json.load(handle)
    if isinstance(payload, dict):
        return payload.get("rules", [])
    return payload


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="dq", description="Data Quality Toolkit CLI")
    sub = parser.add_subparsers(dest="command", required=True)

    profile = sub.add_parser("profile", help="profile a CSV file")
    profile.add_argument("csv_file")

    check = sub.add_parser("check", help="run a rule suite (JSON) against a CSV file")
    check.add_argument("csv_file")
    check.add_argument("--rules", required=True, help="JSON file: list of rules or {\"rules\": [...]}")

    anomalies = sub.add_parser("anomalies", help="detect numeric anomalies in a CSV file")
    anomalies.add_argument("csv_file")
    anomalies.add_argument("--method", choices=["zscore", "iqr"], default="zscore")
    anomalies.add_argument("--threshold", type=float, default=3.0)
    anomalies.add_argument("--column", default=None)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    rows = _load_csv(args.csv_file)
    if args.command == "profile":
        print(json.dumps(profile_dataset(rows), indent=2))
        return 0
    if args.command == "anomalies":
        print(json.dumps(
            detect_anomalies(rows, method=args.method,
                             threshold=args.threshold, column=args.column), indent=2))
        return 0
    outcome = run_suite(rows, _load_rules(args.rules))
    print(json.dumps(outcome, indent=2))
    return 0 if outcome["failed_rules"] == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
