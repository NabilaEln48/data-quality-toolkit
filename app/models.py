from typing import Any

from pydantic import BaseModel, Field


class DatasetCreate(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    description: str = ""


class IngestRequest(BaseModel):
    rows: list[dict[str, Any]] | None = None
    csv_text: str | None = None
    replace: bool = False


class SuiteCreate(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    rules: list[dict[str, Any]] = Field(min_length=1)


class DriftRequest(BaseModel):
    rows: list[dict[str, Any]] | None = None
    csv_text: str | None = None
    null_rate_threshold_pct: float = 10.0
