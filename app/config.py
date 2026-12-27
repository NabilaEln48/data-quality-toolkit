import os
from dataclasses import dataclass


@dataclass(frozen=True)
class Settings:
    db_path: str = os.environ.get("DQ_DB_PATH", "data_quality.db")
    app_name: str = "Data Quality Toolkit"
    version: str = "1.0.0"
    max_failing_samples: int = 5


def get_settings() -> Settings:
    return Settings(db_path=os.environ.get("DQ_DB_PATH", "data_quality.db"))
