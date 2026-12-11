













from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Any


@dataclass(frozen=True)
class DriftRecord:


    job_id: Any
    worker_id: Any
    timestamp: float
    original_duration: float
    transformed_duration: float
    multiplier: float
    drift_active: bool


class TimingDriftInjector:



















    def __init__(self, drift_fraction: float = 0.0) -> None:
        if drift_fraction <= -1.0:
            raise ValueError(
                "drift_fraction must be greater than -1.0. "
                "A multiplier of zero or less is invalid."
            )

        self.drift_fraction = float(drift_fraction)
        self.multiplier = 1.0 + self.drift_fraction

        self.active = False
        self.activation_timestamp: float | None = None

        self.records: list[DriftRecord] = []

        self.first_affected_job_id: Any | None = None
        self.first_affected_worker_id: Any | None = None
        self.first_affected_timestamp: float | None = None

    def activate(self, timestamp: float | None = None) -> None:






        if self.active:
            raise RuntimeError("Timing drift injector is already active.")

        self.active = True
        self.activation_timestamp = (
            None if timestamp is None else float(timestamp)
        )

    def deactivate(self) -> None:

        self.active = False

    def __call__(
        self,
        duration: float,
        job_id: Any = None,
        worker_id: Any = None,
        timestamp: float = 0.0,
    ) -> float:






        original_duration = float(duration)
        event_timestamp = float(timestamp)

        if original_duration <= 0.0:
            raise ValueError(
                f"Processing duration must be positive; got {duration!r}."
            )

        if self.active:
            transformed_duration = original_duration * self.multiplier
        else:
            transformed_duration = original_duration

        if transformed_duration <= 0.0:
            raise ValueError(
                "Transformed processing duration must be positive."
            )

        record = DriftRecord(
            job_id=job_id,
            worker_id=worker_id,
            timestamp=event_timestamp,
            original_duration=original_duration,
            transformed_duration=transformed_duration,
            multiplier=self.multiplier if self.active else 1.0,
            drift_active=self.active,
        )

        self.records.append(record)

        if self.active and self.first_affected_job_id is None:
            self.first_affected_job_id = job_id
            self.first_affected_worker_id = worker_id
            self.first_affected_timestamp = event_timestamp

        return transformed_duration

    def get_records(self) -> list[dict[str, Any]]:

        return [asdict(record) for record in self.records]

    def get_affected_records(self) -> list[dict[str, Any]]:

        return [
            asdict(record)
            for record in self.records
            if record.drift_active
        ]

    def get_status(self) -> dict[str, Any]:

        return {
            "drift_fraction": self.drift_fraction,
            "multiplier": self.multiplier,
            "active": self.active,
            "activation_timestamp": self.activation_timestamp,
            "total_processing_durations": len(self.records),
            "affected_processing_durations": sum(
                record.drift_active for record in self.records
            ),
            "first_affected_job_id": self.first_affected_job_id,
            "first_affected_worker_id": self.first_affected_worker_id,
            "first_affected_timestamp": self.first_affected_timestamp,
        }
