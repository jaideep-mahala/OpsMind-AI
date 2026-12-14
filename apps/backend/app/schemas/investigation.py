import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator


class AlertIn(BaseModel):
    title: str = Field(min_length=5, max_length=300)
    description: str = Field("", max_length=2000)
    service: str | None = Field(None, max_length=100)
    severity: str | None = Field(None, max_length=20)
    time_from: datetime | None = None
    time_to: datetime | None = None

    @model_validator(mode="after")
    def check_window(self):
        if self.time_from and self.time_to and self.time_from > self.time_to:
            raise ValueError("time_from must be before time_to")
        return self


class DecisionIn(BaseModel):
    decision: Literal["approved", "rejected"]
    note: str | None = Field(None, max_length=1000)


class DecisionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    action_index: int
    decision: str
    decided_by: str
    note: str | None
    created_at: datetime


class InvestigationOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    status: str
    alert: dict
    hypotheses: list
    trace: list
    report: dict | None
    metrics: dict
    error: str | None
    model: str | None
    prompt_version: str | None
    created_at: datetime
    started_at: datetime | None
    completed_at: datetime | None
    decisions: list[DecisionOut] = []
