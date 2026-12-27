"""Labelled sample data: a small orders dataset with a demo rule suite.

The sample deliberately contains a few quality problems (a null email, a
duplicate order id, an out-of-range amount, an unknown status) so the demo
run shows both passing and failing checks.
"""

SAMPLE_DATASET_NAME = "sample_orders"
SAMPLE_DESCRIPTION = "Seed/demo dataset with a few intentional quality issues"

SAMPLE_ROWS = [
    {"order_id": 1, "customer_id": 101, "email": "amina@example.com",
     "status": "paid", "amount": 49.99, "ordered_at": "2026-12-20T09:15:00"},
    {"order_id": 2, "customer_id": 102, "email": "ben@example.com",
     "status": "shipped", "amount": 120.00, "ordered_at": "2026-12-21T11:02:00"},
    {"order_id": 3, "customer_id": 103, "email": None,
     "status": "paid", "amount": 15.50, "ordered_at": "2026-12-22T08:40:00"},
    {"order_id": 3, "customer_id": 103, "email": "cleo@example.com",
     "status": "paid", "amount": 15.50, "ordered_at": "2026-12-22T08:41:00"},
    {"order_id": 4, "customer_id": 104, "email": "dan@example.com",
     "status": "refunded", "amount": -5.00, "ordered_at": "2026-12-23T14:20:00"},
    {"order_id": 5, "customer_id": 105, "email": "ema@example.com",
     "status": "mystery", "amount": 89.00, "ordered_at": "2026-12-24T10:05:00"},
    {"order_id": 6, "customer_id": 106, "email": "fay@example.com",
     "status": "paid", "amount": 210.75, "ordered_at": "2026-12-25T16:30:00"},
    {"order_id": 7, "customer_id": 107, "email": "gus@example.com",
     "status": "shipped", "amount": 64.20, "ordered_at": "2026-12-26T12:00:00"},
]

SAMPLE_SUITE_NAME = "sample_orders_checks"
SAMPLE_RULES = [
    {"type": "not_null", "column": "email", "weight": 2},
    {"type": "unique", "column": "order_id", "weight": 2},
    {"type": "value_range", "column": "amount", "min": 0, "max": 10000},
    {"type": "regex", "column": "email", "pattern": r"^[^@\s]+@[^@\s]+\.[^@\s]+$"},
    {"type": "allowed_values", "column": "status",
     "values": ["paid", "shipped", "refunded", "cancelled"]},
    {"type": "row_count", "min": 1},
    {"type": "mean_bounds", "column": "amount", "min": 0, "max": 500},
]


def seed(store) -> dict:
    """Create (or return) the sample dataset, its rows, baseline and suite."""
    existing = store.get_dataset_by_name(SAMPLE_DATASET_NAME)
    if existing:
        return {"dataset": existing, "created": False}
    dataset = store.create_dataset(SAMPLE_DATASET_NAME, SAMPLE_DESCRIPTION)
    store.add_rows(dataset["id"], SAMPLE_ROWS)
    from .drift import make_baseline
    store.set_baseline(dataset["id"], make_baseline(SAMPLE_ROWS))
    suite = store.create_suite(dataset["id"], SAMPLE_SUITE_NAME, SAMPLE_RULES)
    return {"dataset": store.get_dataset(dataset["id"]), "suite": suite, "created": True}
